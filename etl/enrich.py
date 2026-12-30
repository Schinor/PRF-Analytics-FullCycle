"""
Etapa 4 do ETL: imputação de coordenadas e da estrutura administrativa da PRF.

Roda DEPOIS da carga completa, porque os acidentes de 2007 a 2016 (sem coordenadas
na origem) dependem dos pontos de 2017 em diante.

    python -m etl.enrich validar              # mede o erro em dados conhecidos; não grava no banco
    python -m etl.enrich simular              # mostra o que seria imputado; não grava no banco
    python -m etl.enrich aplicar --confirmar  # grava, em uma única transação
    python -m etl.enrich reverter --confirmar # desfaz tudo o que foi imputado

Métodos de coordenada (coluna metodo_coordenada), nesta ordem:
    interp_uf_br_km          interpolação linear entre os pontos vizinhos da mesma UF + BR,
                             com posição coerente com o município registrado
    mediana_uf_br_municipio  mediana dos pontos conhecidos do município naquela BR
    NULL                     sem estimativa confiável: a coordenada permanece nula

Se o município não existe na referência, a interpolação não pode ser conferida e é
descartada: na validação de dez/2026, o P95 do erro nesses casos passou de 400 km.

Só coordenadas originais servem de referência; valores originais nunca são alterados.
"""
import argparse
import io
import json
import os
from datetime import datetime

import numpy as np
import pandas as pd
from sqlalchemy import text

from api.database import engine
from etl.config import BASE_PATH
from etl.padronizacao import chave

# ---------------------------------------------------------------------------
# PARÂMETROS: defina-os a partir da validação e ANTES de aplicar
# ---------------------------------------------------------------------------
PARAMETROS = {
    "ano_ref_inicio": 2017,
    "ano_ref_fim": 2025,         # referência congelada: o ano corrente ainda muda
    "vao_max_km": 20.0,          # distância máxima (em km de rodovia) entre os dois vizinhos
    "tolerancia_borda_km": 1.0,  # km fora do intervalo conhecido: usa o ponto da ponta
    "folga_municipio_km": 10.0,  # folga na conferência com o município
    "min_pontos_municipio": 5,
    "raio_max_municipio_km": 15.0,  # p90 da dispersão para aceitar a mediana
    "anos_ref_prf": 3,           # circunscrição: usa só os anos mais recentes da referência
    "dist_max_prf_km": 5.0,      # distância máxima até o trecho com delegacia conhecida
    "semente": 42,
}
PASTA_RELATORIOS = os.path.join(BASE_PATH, "data", "reports")
CHAVES = ["uf_id", "br_id"]
CHAVES_MUN = ["uf_id", "br_id", "mun"]
PRF = ["regional_id", "delegacia_id", "uop_id"]


def haversine(lat1, lon1, lat2, lon2):
    """Distância em km entre pares de pontos."""
    lat1, lon1, lat2, lon2 = (np.radians(np.asarray(v, dtype=float)) for v in (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371.0088 * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


# ---------------------------------------------------------------------------
# LEITURA
# ---------------------------------------------------------------------------
def _preparar(df):
    for col in ("km", "latitude", "longitude"):
        df[col] = pd.to_numeric(df[col], errors="coerce").astype(float)
    df.loc[df["km"] < 0, "km"] = np.nan  # km negativo não existe: tratado como ausente
    nomes = {m: chave(m) for m in df["municipio"].dropna().unique()}
    df["mun"] = df["municipio"].map(nomes)
    return df.drop(columns="municipio")


COLUNAS_SQL = """id, EXTRACT(YEAR FROM data_inversa)::int AS ano, uf_id, br_id, km, municipio,
                 latitude, longitude, regional_id, delegacia_id, uop_id"""


def ler_referencia(con, p):
    # br = 0 é "rodovia não informada": juntaria pontos de estradas diferentes. Fora da
    # referência, os alvos com br = 0 também ficam sem estimativa (continuam nulos).
    return _preparar(pd.read_sql(text(f"""
        SELECT {COLUNAS_SQL} FROM "Acidentes_Registrados"
        WHERE latitude IS NOT NULL AND longitude IS NOT NULL AND metodo_coordenada IS NULL
          AND data_inversa >= make_date(:ini, 1, 1) AND data_inversa < make_date(:fim + 1, 1, 1)
          AND br_id NOT IN (SELECT id FROM "BR" WHERE numero = '0')
        ORDER BY id"""), con, params={"ini": p["ano_ref_inicio"], "fim": p["ano_ref_fim"]}))


def ler_alvos(con):
    """Linhas sem coordenada, ou com os três campos administrativos vazios."""
    return _preparar(pd.read_sql(text(f"""
        SELECT {COLUNAS_SQL}, metodo_coordenada FROM "Acidentes_Registrados"
        WHERE (latitude IS NULL AND longitude IS NULL)
           OR num_nonnulls(regional_id, delegacia_id, uop_id) = 0
        ORDER BY id"""), con))


# ---------------------------------------------------------------------------
# REFERÊNCIA
# ---------------------------------------------------------------------------
def montar_ancoras(ref):
    """
    Um ponto por UF + BR + km inteiro (mediana), sem os pontos fisicamente impossíveis:
    a distância em linha reta não pode superar a distância pela rodovia (com folga).
    """
    base = ref.dropna(subset=["km"])
    anc = (base.assign(bin=np.floor(base["km"]))
           .groupby(CHAVES + ["bin"], as_index=False)
           .agg(km=("km", "median"), latitude=("latitude", "median"), longitude=("longitude", "median")))
    removidas = 0
    for _ in range(5):
        g = anc.groupby(CHAVES)
        ant, prox = g[["km", "latitude", "longitude"]].shift(1), g[["km", "latitude", "longitude"]].shift(-1)

        def impossivel(a, b):
            d = haversine(a["latitude"], a["longitude"], b["latitude"], b["longitude"])
            return d > (a["km"] - b["km"]).abs() * 1.1 + 2  # NaN (sem vizinho) -> False

        ruins = impossivel(anc, ant) & impossivel(anc, prox) & ~impossivel(ant, prox)
        if not ruins.any():
            break
        removidas += int(ruins.sum())
        anc = anc[~ruins].reset_index(drop=True)
    return anc, removidas


def montar_municipios(ref, p):
    """Centro (mediana) e dispersão por UF + BR + município, e por UF + município."""
    def resumir(chaves):
        base = ref.dropna(subset=["mun"])
        r = base.groupby(chaves).agg(lat_m=("latitude", "median"), lon_m=("longitude", "median"),
                                     n=("latitude", "size")).reset_index()
        j = base.merge(r, on=chaves)
        j["d"] = haversine(j["latitude"], j["longitude"], j["lat_m"], j["lon_m"])
        q = j.groupby(chaves)["d"].quantile([0.9, 0.95]).unstack()
        q.columns = ["p90", "p95"]
        r = r.merge(q.reset_index(), on=chaves)
        return r[r["n"] >= p["min_pontos_municipio"]]
    return resumir(CHAVES_MUN), resumir(["uf_id", "mun"])


# ---------------------------------------------------------------------------
# ESTIMATIVAS (todas devolvem DataFrame no índice de `alvos`)
# ---------------------------------------------------------------------------
def interpolar(alvos, anc, p):
    lat, lon = np.full(len(alvos), np.nan), np.full(len(alvos), np.nan)
    grupos = {k: g for k, g in anc.groupby(CHAVES)}
    posicoes = alvos.reset_index(drop=True).dropna(subset=["km"]).groupby(CHAVES).indices
    km_alvo = alvos.reset_index(drop=True).dropna(subset=["km"])
    for grupo, idx in posicoes.items():
        g = grupos.get(grupo)
        if g is None:
            continue
        linhas = km_alvo.index.to_numpy()[idx]
        km = km_alvo["km"].to_numpy()[idx]
        k, la, lo = g["km"].to_numpy(), g["latitude"].to_numpy(), g["longitude"].to_numpy()
        dentro = (km >= k[0]) & (km <= k[-1])
        borda = ~dentro & (km >= k[0] - p["tolerancia_borda_km"]) & (km <= k[-1] + p["tolerancia_borda_km"])
        ok = borda.copy()
        if len(k) > 1:
            j = np.clip(np.searchsorted(k, km, side="left"), 1, len(k) - 1)
            vao = k[j] - k[j - 1]
            reta = haversine(la[j - 1], lo[j - 1], la[j], lo[j])
            ok |= dentro & (vao <= p["vao_max_km"]) & (reta <= vao * 1.1 + 2)
        else:
            ok |= dentro
        lat[linhas[ok]] = np.interp(km[ok], k, la)
        lon[linhas[ok]] = np.interp(km[ok], k, lo)
    return pd.DataFrame({"lat": lat, "lon": lon}, index=alvos.index)


def mediana_municipio(alvos, mun_br, p):
    ok = mun_br[mun_br["p90"] <= p["raio_max_municipio_km"]]
    j = alvos[CHAVES_MUN].merge(ok, on=CHAVES_MUN, how="left")
    return pd.DataFrame({"lat": j["lat_m"].to_numpy(), "lon": j["lon_m"].to_numpy()}, index=alvos.index)


def knn_km(alvos, ref, k=5):
    """Comparação: mediana dos k registros mais próximos em km na mesma UF + BR."""
    lat, lon = np.full(len(alvos), np.nan), np.full(len(alvos), np.nan)
    base = ref.dropna(subset=["km"]).sort_values(CHAVES + ["km"], kind="stable")
    grupos = {g: d for g, d in base.groupby(CHAVES)}
    a = alvos.reset_index(drop=True).dropna(subset=["km"])
    for grupo, idx in a.groupby(CHAVES).indices.items():
        g = grupos.get(grupo)
        if g is None or len(g) < k:
            continue
        kk, km = g["km"].to_numpy(), a["km"].to_numpy()[idx]
        pos = np.searchsorted(kk, km)[:, None] + np.arange(-k, k)
        fora = (pos < 0) | (pos >= len(kk))
        dist = np.where(fora, np.inf, np.abs(kk[np.clip(pos, 0, len(kk) - 1)] - km[:, None]))
        viz = np.take_along_axis(pos, np.argsort(dist, axis=1, kind="stable")[:, :k], axis=1)
        linhas = a.index.to_numpy()[idx]
        lat[linhas] = np.median(g["latitude"].to_numpy()[viz], axis=1)
        lon[linhas] = np.median(g["longitude"].to_numpy()[viz], axis=1)
    return pd.DataFrame({"lat": lat, "lon": lon}, index=alvos.index)


def estimar_coordenadas(alvos, ref, p):
    """Cascata final: interpolação conferida pelo município e, se falhar, mediana do município."""
    anc, removidas = montar_ancoras(ref)
    mun_br, mun_uf = montar_municipios(ref, p)
    interp, mediana = interpolar(alvos, anc, p), mediana_municipio(alvos, mun_br, p)

    # Confere com o município na mesma BR; sem pontos nela, com o município na UF.
    # p95 (e não o máximo) para que coordenadas erradas da fonte não alarguem o limite.
    cols = ["lat_m", "lon_m", "p95"]
    m = alvos[CHAVES_MUN].merge(mun_br[CHAVES_MUN + cols], on=CHAVES_MUN, how="left")
    na_uf = alvos[["uf_id", "mun"]].merge(mun_uf, on=["uf_id", "mun"], how="left")
    m[cols] = m[cols].where(m["lat_m"].notna(), na_uf[cols])
    dist = haversine(interp["lat"], interp["lon"], m["lat_m"], m["lon_m"])
    tem, sem_ref = interp["lat"].notna().to_numpy(), m["lat_m"].isna().to_numpy()
    coerente = dist <= m["p95"].to_numpy() + p["folga_municipio_km"]

    metodo = np.select(
        [tem & ~sem_ref & coerente, mediana["lat"].notna().to_numpy()],
        ["interp_uf_br_km", "mediana_uf_br_municipio"], default="")
    usa_interp = np.char.startswith(metodo.astype(str), "interp")
    usa_med = metodo == "mediana_uf_br_municipio"
    saida = pd.DataFrame(index=alvos.index)
    for c in ("lat", "lon"):
        saida[c] = np.where(usa_interp, interp[c], np.where(usa_med, mediana[c], np.nan))
    saida["metodo"] = pd.Series(metodo, index=alvos.index, dtype=object).replace("", None)
    info = {"ancoras": len(anc), "ancoras_removidas": removidas,
            "interp_rejeitada_pelo_municipio": int((tem & ~sem_ref & ~coerente).sum()),
            "interp_sem_conferencia_descartada": int((tem & sem_ref).sum())}
    return saida, interp, mediana, info


def estimar_prf(alvos, ref, p):
    """Trinca regional/delegacia/UOP mais frequente no trecho de 1 km mais próximo (UF + BR)."""
    base = ref[ref["ano"] > ref["ano"].max() - p["anos_ref_prf"]].dropna(subset=["km"] + PRF)
    saida = pd.DataFrame(np.nan, index=alvos.index, columns=PRF)
    if base.empty:
        return saida
    trechos = (base.assign(bin=np.floor(base["km"])).groupby(CHAVES + ["bin"] + PRF)
               .agg(n=("km", "size")).reset_index()
               .sort_values(CHAVES + ["bin", "n"] + PRF, ascending=[True] * 3 + [False] + [True] * 3)
               .drop_duplicates(CHAVES + ["bin"]))
    trechos["centro"] = trechos["bin"] + 0.5
    a = alvos[CHAVES + ["km"]].reset_index(drop=True).rename_axis("pos").reset_index()
    a = a.dropna(subset=["km"]).sort_values("km")
    if a.empty:
        return saida
    j = pd.merge_asof(a, trechos.sort_values("centro")[CHAVES + ["centro"] + PRF],
                      left_on="km", right_on="centro", by=CHAVES, direction="nearest",
                      tolerance=p["dist_max_prf_km"])
    saida.iloc[j["pos"].to_numpy()] = j[PRF].to_numpy(dtype=float)
    return saida


# ---------------------------------------------------------------------------
# VALIDAÇÃO
# ---------------------------------------------------------------------------
def medir(est, real, mascara=None):
    erro = pd.Series(haversine(est["lat"], est["lon"], real["latitude"], real["longitude"]), index=real.index)
    if mascara is not None:
        erro = erro[mascara]
    e = erro.dropna()
    linha = {"n": len(e), "cobertura_%": 100 * len(e) / max(len(erro), 1)}
    if len(e):
        linha |= {"mediana_km": e.median(), "p90_km": e.quantile(.9), "p95_km": e.quantile(.95),
                  "ate_1km_%": 100 * (e <= 1).mean(), "ate_5km_%": 100 * (e <= 5).mean()}
    return linha


def validar_cenario(nome, treino, teste, p):
    final, interp, mediana, _ = estimar_coordenadas(teste, treino, p)
    metodos = {"cascata final": final, "interpolação UF+BR+km": interp,
               "mediana do município": mediana, "KNN (k=5) por km": knn_km(teste, treino)}
    comum = pd.concat([m["lat"].notna() for m in metodos.values()], axis=1).all(axis=1)
    linhas = []
    for metodo, est in metodos.items():
        linhas.append({"cenario": nome, "recorte": "todos", "metodo": metodo, **medir(est, teste)})
        # Métodos com coberturas diferentes só são comparáveis nas mesmas linhas
        linhas.append({"cenario": nome, "recorte": "linhas em comum", "metodo": metodo,
                       **medir(est, teste, comum)})
    for metodo in sorted(final["metodo"].dropna().unique()):
        linhas.append({"cenario": nome, "recorte": "por método gravado", "metodo": metodo,
                       **medir(final, teste, final["metodo"] == metodo)})
    return linhas


def validar(con, p):
    ref = ler_referencia(con, p)
    if ref.empty:
        raise SystemExit("Nenhuma coordenada original no período de referência.")
    print(f"Referência: {len(ref):,} registros ({ref['ano'].min()}–{ref['ano'].max()})")
    comkm = ref.dropna(subset=["km"])

    # Cenário 1: oculta trechos inteiros de 5 km (sorteio simples vazaria pontos vizinhos)
    trecho = comkm.assign(t=np.floor(comkm["km"] / 5)).groupby(CHAVES + ["t"]).ngroup()
    rng = np.random.default_rng(p["semente"])
    ocultos = rng.random(trecho.max() + 1) < 0.15
    oculto = ocultos[trecho.to_numpy()]
    treino, teste = comkm[~oculto], comkm[oculto]
    linhas = validar_cenario("trechos ocultos (15%)", treino, teste, p)

    # Cenário 2: anos recentes estimando os antigos, como no caso real de 2007 a 2016
    corte = 2021
    if (comkm["ano"] < corte).any() and (comkm["ano"] >= corte).any():
        linhas += validar_cenario(f"{corte}+ estima os anos anteriores",
                                  comkm[comkm["ano"] >= corte], comkm[comkm["ano"] < corte], p)

    prf = estimar_prf(teste, treino, p)
    acerto = []
    for c in PRF:
        ok = teste[c].notna() & prf[c].notna()
        acerto.append({"campo": c.removesuffix("_id"), "n": int(ok.sum()),
                       "acerto_%": 100 * (teste.loc[ok, c] == prf.loc[ok, c]).mean() if ok.any() else np.nan})
    coord, prf = pd.DataFrame(linhas), pd.DataFrame(acerto)
    print("\nERRO DAS COORDENADAS\n" + coord.round(2).to_string(index=False))
    print("\nACERTO DE REGIONAL/DELEGACIA/UOP (trechos ocultos)\n" + prf.round(2).to_string(index=False))
    salvar("validacao", {"parametros": p, "coordenadas": coord.to_dict("records"), "prf": prf.to_dict("records")})


# ---------------------------------------------------------------------------
# SIMULAÇÃO E GRAVAÇÃO
# ---------------------------------------------------------------------------
def calcular(con, p):
    ref, alvos = ler_referencia(con, p), ler_alvos(con)
    if ref.empty:
        raise SystemExit("Nenhuma coordenada original no período de referência.")
    sem_coord = alvos["latitude"].isna() & alvos["longitude"].isna()
    est, _, _, info = estimar_coordenadas(alvos[sem_coord], ref, p)

    r = alvos[["id", "ano"]].copy()
    r["lat"], r["lon"] = est["lat"], est["lon"]
    r["metodo_coordenada"] = est["metodo"]

    # O trecho depende do km: só vale se a coordenada é original ou se o km foi confirmado
    metodo_atual = alvos["metodo_coordenada"].where(~sem_coord, r["metodo_coordenada"])
    km_confiavel = (~sem_coord & metodo_atual.isna()) | metodo_atual.fillna("").str.startswith("interp")
    vazio = alvos[PRF].isna().all(axis=1)
    elegiveis = alvos[vazio & km_confiavel]
    r[PRF] = estimar_prf(elegiveis, ref, p)
    r["metodo_dados_prf"] = np.where(r[PRF].notna().all(axis=1), "trecho_uf_br_km", None)

    resumo = r[sem_coord].assign(m=r["metodo_coordenada"].fillna("(continua nula)"))
    tabela = resumo.groupby(["ano", "m"]).size().unstack(fill_value=0)
    tabela.loc["total"] = tabela.sum()
    print(f"Referência: {len(ref):,} | sem coordenada: {int(sem_coord.sum()):,} | "
          f"regional, delegacia e UOP vazias: {int(vazio.sum()):,}")
    print(f"Pontos de apoio: {info['ancoras']:,} ({info['ancoras_removidas']} removidos por incoerência); "
          f"interpolações rejeitadas pelo município: {info['interp_rejeitada_pelo_municipio']:,}; "
          f"descartadas por falta de conferência: {info['interp_sem_conferencia_descartada']:,}")
    print("\n" + tabela.to_string())
    print(f"\nRegional, delegacia e UOP a preencher: {int(r['metodo_dados_prf'].notna().sum()):,}")
    relatorio = {"parametros": p, "referencia": len(ref), "referencia_id_max": int(ref["id"].max()), **info,
                 "coordenadas": resumo["m"].value_counts().to_dict(),
                 "dados_prf": int(r["metodo_dados_prf"].notna().sum())}
    return r[r["metodo_coordenada"].notna() | r["metodo_dados_prf"].notna()], relatorio


ASSINATURA_SQL = text("""
    SELECT COUNT(*) FILTER (WHERE latitude IS NOT NULL AND metodo_coordenada IS NULL),
           SUM(latitude) FILTER (WHERE metodo_coordenada IS NULL),
           SUM(longitude) FILTER (WHERE metodo_coordenada IS NULL),
           COUNT(uop_id) FILTER (WHERE metodo_dados_prf IS NULL),
           SUM(uop_id) FILTER (WHERE metodo_dados_prf IS NULL),
           SUM(delegacia_id) FILTER (WHERE metodo_dados_prf IS NULL),
           SUM(regional_id) FILTER (WHERE metodo_dados_prf IS NULL)
    FROM "Acidentes_Registrados" """)


def aplicar(con, p):
    # Impede que uma carga simultânea altere a tabela entre a leitura e a gravação
    con.execute(text('LOCK TABLE "Acidentes_Registrados" IN SHARE ROW EXCLUSIVE MODE'))
    r, relatorio = calcular(con, p)
    if r.empty:
        print("Nada a imputar.")
        return
    antes = tuple(con.execute(ASSINATURA_SQL).one())
    con.execute(text("""CREATE TEMP TABLE tmp_imputacao (
        id integer PRIMARY KEY, lat numeric(10,6), lon numeric(10,6), metodo_coordenada varchar(30),
        regional_id integer, delegacia_id integer, uop_id integer, metodo_dados_prf varchar(30)
    ) ON COMMIT DROP"""))
    colunas = ["id", "lat", "lon", "metodo_coordenada", *PRF, "metodo_dados_prf"]
    dados = r[colunas].astype({c: "Int64" for c in PRF})
    buffer = io.StringIO()
    dados.to_csv(buffer, index=False, header=False, float_format="%.6f")
    buffer.seek(0)
    with con.connection.cursor() as cur:
        cur.copy_expert(f"COPY tmp_imputacao ({', '.join(colunas)}) FROM STDIN WITH (FORMAT csv)", buffer)

    # Um único UPDATE por linha; cada grupo só é tocado se continuar vazio
    n = con.execute(text("""
        UPDATE "Acidentes_Registrados" a SET
            latitude          = COALESCE(a.latitude, t.lat),
            longitude         = COALESCE(a.longitude, t.lon),
            metodo_coordenada = COALESCE(a.metodo_coordenada, t.metodo_coordenada),
            regional_id       = COALESCE(a.regional_id, t.regional_id),
            delegacia_id      = COALESCE(a.delegacia_id, t.delegacia_id),
            uop_id            = COALESCE(a.uop_id, t.uop_id),
            metodo_dados_prf  = COALESCE(a.metodo_dados_prf, t.metodo_dados_prf)
        FROM tmp_imputacao t WHERE a.id = t.id""")).rowcount
    depois = tuple(con.execute(ASSINATURA_SQL).one())
    if n != len(r) or antes != depois:
        raise RuntimeError(f"Conferência falhou (linhas {n}/{len(r)}; originais {antes} -> {depois}). "
                           "Nada foi gravado.")
    print(f"\n{n:,} linhas atualizadas; valores originais conferidos e inalterados.")
    salvar("imputacao", relatorio)


def reverter(con):
    n1 = con.execute(text("""UPDATE "Acidentes_Registrados"
        SET latitude = NULL, longitude = NULL, metodo_coordenada = NULL
        WHERE metodo_coordenada IS NOT NULL""")).rowcount
    n2 = con.execute(text("""UPDATE "Acidentes_Registrados"
        SET regional_id = NULL, delegacia_id = NULL, uop_id = NULL, metodo_dados_prf = NULL
        WHERE metodo_dados_prf IS NOT NULL""")).rowcount
    print(f"Revertido: {n1:,} coordenadas e {n2:,} conjuntos regional/delegacia/UOP.")


def salvar(nome, conteudo):
    os.makedirs(PASTA_RELATORIOS, exist_ok=True)
    caminho = os.path.join(PASTA_RELATORIOS, f"{nome}_{datetime.now():%Y%m%d_%H%M%S}.json")
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(conteudo, f, ensure_ascii=False, indent=2, default=float)
    print(f"Relatório: {caminho}")


def main():
    ap = argparse.ArgumentParser(description="Imputação de coordenadas e dados administrativos da PRF")
    ap.add_argument("comando", choices=["validar", "simular", "aplicar", "reverter"])
    ap.add_argument("--confirmar", action="store_true", help="exigido por aplicar e reverter")
    args = ap.parse_args()
    if args.comando in ("aplicar", "reverter") and not args.confirmar:
        ap.error(f"'{args.comando}' altera o banco: repita com --confirmar")
    with engine.begin() as con:
        if args.comando == "validar":
            validar(con, PARAMETROS)
        elif args.comando == "simular":
            calcular(con, PARAMETROS)
        elif args.comando == "aplicar":
            aplicar(con, PARAMETROS)
        else:
            reverter(con)


if __name__ == "__main__":
    main()
