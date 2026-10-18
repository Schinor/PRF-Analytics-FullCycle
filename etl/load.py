import hashlib
import pandas as pd
from sqlalchemy import text
import os
from api.database import engine
from etl.config import PROCESSED_DATA_PATH as PROCESSED_PATH

# Tabelas de apoio (lookup): nome da tabela -> (coluna UNIQUE no banco, coluna correspondente no CSV)
LOOKUP_TABLES = {
    "UF": ("sigla", "uf"),
    "BR": ("numero", "br"),
    "Regional": ("sigla", "regional"),
    "Delegacia": ("sigla", "delegacia"),
    "UOP": ("sigla", "uop"),
}

# Colunas finais da tabela fato, na ordem/nomes exatos do banco (sem "id": é gerado pelo Postgres)
FACT_COLUMNS = [
    "id_prf", "sistema_origem", "data_inversa", "dia_semana", "horario", "uf_id", "br_id", "km",
    "municipio", "latitude", "longitude", "causa_acidente", "tipo_acidente",
    "classificacao_acidente", "fase_dia", "sentido_via", "condicao_metereologica",
    "tipo_pista", "tracado_via", "uso_solo", "is_urbano", "pessoas", "mortos", "feridos_leves",
    "feridos_graves", "ilesos", "ignorados", "feridos", "veiculos",
    "regional_id", "delegacia_id", "uop_id", "is_fimdesemana",
    "causa_acidente_grupo", "tipo_acidente_grupo", "tracado_via_grupo",
]

EXTENSOES_VALIDAS = (".csv", ".xlsx", ".xls")

# Colunas NOT NULL na tabela fato: se vierem vazias, a linha precisa ser descartada
COLUNAS_OBRIGATORIAS = ["id_prf", "sistema_origem", "uf_id", "br_id", "is_fimdesemana"]


def listar_arquivos():
    """
    Retorna, em ordem alfabética (= cronológica, pelo ano no nome), os caminhos dos
    CSV/Excel da pasta de dados processados. Ignora qualquer outro tipo de arquivo.
    """
    nomes = sorted(n for n in os.listdir(PROCESSED_PATH) if n.lower().endswith(EXTENSOES_VALIDAS))
    return [os.path.join(PROCESSED_PATH, nome) for nome in nomes]


def ler_arquivo(caminho):
    """Lê um CSV ou Excel processado. Detecta o tipo pela extensão."""
    if caminho.lower().endswith((".xlsx", ".xls")):
        return pd.read_excel(caminho)
    # Colunas das tabelas de apoio lidas como texto: evita "381" virar 381.0 quando há nulos
    tipos = {coluna_df: str for _, coluna_df in LOOKUP_TABLES.values()}
    tipos["id_prf"] = "Int64"
    return pd.read_csv(caminho, sep=";", encoding="utf-8-sig", dtype=tipos)


def normalizar_texto(serie):
    """
    Converte uma coluna para texto de forma estável, resolvendo o problema de
    valores numéricos que às vezes chegam como float (381.0) e às vezes como
    int/str (381) dependendo do arquivo/ano. Sem isso, "381.0" e "381" virariam
    dois registros diferentes nas tabelas de apoio.
    """
    def limpar(v):
        if pd.isna(v):
            return None
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        texto = str(v).strip()
        return texto if texto else None
    return serie.map(limpar)


def calcular_hash(caminho):
    """SHA-256 do conteúdo do arquivo (lido em blocos para não carregar tudo na memória)."""
    sha = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1024 * 1024), b""):
            sha.update(bloco)
    return sha.hexdigest()


def buscar_carga(nome_arquivo, conexao):
    """Devolve (id, hash_arquivo) da carga anterior deste arquivo, ou None se nunca foi carregado."""
    return conexao.execute(
        text('SELECT id, hash_arquivo FROM "Arquivo_Carregado" WHERE nome_arquivo = :nome'),
        {"nome": nome_arquivo},
    ).fetchone()


def remover_carga(arquivo_id, conexao):
    """Apaga a carga anterior; as linhas de Acidentes_Registrados saem junto (ON DELETE CASCADE)."""
    conexao.execute(text('DELETE FROM "Arquivo_Carregado" WHERE id = :id'), {"id": arquivo_id})


def registrar_carga(nome_arquivo, hash_arquivo, conexao):
    """Registra o arquivo como carregado e devolve o id, usado para ligar as linhas de fato."""
    return conexao.execute(
        text('INSERT INTO "Arquivo_Carregado" (nome_arquivo, hash_arquivo) '
             'VALUES (:nome, :hash) RETURNING id'),
        {"nome": nome_arquivo, "hash": hash_arquivo},
    ).scalar_one()


def upsert_lookup(df, tabela, coluna_unica, coluna_df, conexao):
    """
    Garante que todo valor distinto e normalizado de `coluna_df` exista na
    tabela de apoio `tabela` e devolve um dicionário {valor_texto: id}.
    """
    if coluna_df not in df.columns:
        return {}

    valores = normalizar_texto(df[coluna_df]).dropna().unique().tolist()
    if not valores:
        return {}

    conexao.execute(
        text(f'INSERT INTO "{tabela}" ({coluna_unica}) VALUES (:valor) '
             f'ON CONFLICT ({coluna_unica}) DO NOTHING'),
        [{"valor": v} for v in valores],
    )
    resultado = conexao.execute(
        text(f'SELECT id, {coluna_unica} FROM "{tabela}" WHERE {coluna_unica} = ANY(:valores)'),
        {"valores": valores},
    )
    return {linha[1]: linha[0] for linha in resultado}


def montar_tabela_fato(df, mapas):
    """
    Troca as colunas de texto (uf, br, regional, delegacia, uop) pelos ids
    correspondentes, ajusta tipos e seleciona só as colunas da tabela fato.
    """
    df = df.copy()

    df["uf_id"] = normalizar_texto(df["uf"]).map(mapas.get("UF", {}))
    df["br_id"] = normalizar_texto(df["br"]).map(mapas.get("BR", {}))
    df["regional_id"] = normalizar_texto(df["regional"]).map(mapas.get("Regional", {})) \
        if "regional" in df.columns else None
    df["delegacia_id"] = normalizar_texto(df["delegacia"]).map(mapas.get("Delegacia", {})) \
        if "delegacia" in df.columns else None
    df["uop_id"] = normalizar_texto(df["uop"]).map(mapas.get("UOP", {})) \
        if "uop" in df.columns else None

    if "fim_de_semana" in df.columns:
        df = df.rename(columns={"fim_de_semana": "is_fimdesemana"})
    # fim_de_semana chega como 0/1; a coluna no banco é BOOLEAN e o Postgres não
    # converte integer -> boolean implicitamente. Nulo continua nulo (astype(bool)
    # transformaria NaN em True); a linha é descartada logo abaixo.
    df["is_fimdesemana"] = pd.to_numeric(df["is_fimdesemana"], errors="coerce").map({0: False, 1: True})

    faltando = df[COLUNAS_OBRIGATORIAS].isna().any(axis=1)
    if faltando.any():
        print(f"  Aviso: {faltando.sum()} linha(s) descartada(s) por uf/br/fim_de_semana ausentes")
        df = df[~faltando].copy()
    df["is_fimdesemana"] = df["is_fimdesemana"].astype(bool)

    # is_urbano chega como "True"/"False"/vazio; nulo continua nulo (coluna opcional)
    if "is_urbano" in df.columns:
        df["is_urbano"] = df["is_urbano"].map(
            {True: True, False: False, "True": True, "False": False}
        ).astype("boolean")

    # Coluna ausente é erro, não algo a ignorar: um CSV com schema diferente
    # entraria no banco com colunas vazias sem ninguém perceber.
    ausentes = [c for c in FACT_COLUMNS if c not in df.columns]
    if ausentes:
        raise ValueError(f"Colunas ausentes no arquivo processado: {ausentes}")
    return df[FACT_COLUMNS]


def processar_arquivo(caminho, engine):
    nome_arquivo = os.path.basename(caminho)

    hash_arquivo = calcular_hash(caminho)

    with engine.begin() as conexao:
        anterior = buscar_carga(nome_arquivo, conexao)
        if anterior is not None:
            arquivo_id_anterior, hash_anterior = anterior
            if hash_anterior is None or hash_anterior == hash_arquivo:
                print(f"  {nome_arquivo} já foi carregado antes (sem mudanças), pulando.")
                return
            print(f"  {nome_arquivo} mudou desde a última carga: substituindo os registros antigos.")
            remover_carga(arquivo_id_anterior, conexao)

        df = ler_arquivo(caminho)

        mapas = {
            tabela: upsert_lookup(df, tabela, coluna_unica, coluna_df, conexao)
            for tabela, (coluna_unica, coluna_df) in LOOKUP_TABLES.items()
        }

        df_fato = montar_tabela_fato(df, mapas)
        arquivo_id = registrar_carga(nome_arquivo, hash_arquivo, conexao)
        if not df_fato.empty:
            df_fato = df_fato.assign(arquivo_id=arquivo_id)
            df_fato.to_sql("Acidentes_Registrados", con=conexao, if_exists="append", index=False)

        # tudo dentro do "with engine.begin()": se algo falhar aqui, TUDO é
        # desfeito (nem lookups, nem fato, nem o marcador de "carregado" ficam salvos)
        print(f"  {len(df_fato)} registros inseridos de {nome_arquivo}")


def main(engine):
    for caminho in listar_arquivos():
        print(f"Processando {caminho}...")
        processar_arquivo(caminho, engine)
    print("Carga finalizada.")


if __name__ == "__main__":
    main(engine)