# ==============================================================================
# PRF Analytics — Etapa de Pré-processamento
# Autor: Schinor | Versão corrigida
# ==============================================================================

import pandas as pd
import numpy as np
import chardet
import os
import re

from etl.config import PROCESSED_DATA_PATH, RAW_DATA_PATH
from etl.padronizacao import chave, padronizar

# Fração máxima tolerada de datas não parseadas antes de abortar o arquivo
LIMITE_FALHA_DATA = 0.01


# ------------------------------------------------------------------------------
# UTILITÁRIO: Detecta o encoding real do arquivo via chardet
# Por que: lógica manual de Mojibake é frágil e cobre apenas um cenário.
# O chardet lê os bytes brutos e retorna o encoding com um score de confiança.
# ------------------------------------------------------------------------------
def detect_encoding(filepath: str) -> str:
    with open(filepath, "rb") as f:
        # Lê até 100KB — suficiente para uma detecção confiável sem carregar tudo
        raw = f.read(100_000)
    result = chardet.detect(raw)
    encoding = result.get("encoding") or "utf-8"
    confidence = result.get("confidence", 0)
    print(f"   Encoding detectado: {encoding} (confiança: {confidence:.0%})")
    # Normaliza aliases comuns que o pandas não aceita diretamente
    if encoding.upper() in ("ISO-8859-1", "WINDOWS-1252", "CP1252"):
        return "latin1"
    return encoding


# ------------------------------------------------------------------------------
# UTILITÁRIO: Parse de data com múltiplos formatos e log de falhas
# Por que: arquivos de anos diferentes usam formatos distintos.
# O errors='coerce' silencia falhas — precisamos saber quantas datas quebraram.
# ------------------------------------------------------------------------------
def parse_data_inversa(series: pd.Series, ano_arquivo: int) -> pd.Series:
    # Formatos mais comuns nos dados da PRF, em ordem de prioridade.
    # "%d/%m/%y" (ano com 2 dígitos) é o formato do arquivo de 2016.
    formatos = ["%d/%m/%Y", "%Y-%m-%d", "%Y/%m/%d", "%d-%m-%Y", "%d/%m/%y"]
    
    resultado = pd.Series(pd.NaT, index=series.index)
    restante = series.copy()

    for fmt in formatos:
        parsed = pd.to_datetime(restante, format=fmt, errors="coerce")
        acertou = parsed.notna()
        # `restante` encolhe a cada formato: atribui pelo índice, não por máscara
        resultado.loc[acertou[acertou].index] = parsed[acertou]
        restante = restante[~acertou & restante.notna()]
        if restante.empty:
            break

    # Falha = tinha valor no CSV mas nenhum formato conseguiu interpretar
    falhas = (resultado.isna() & series.notna()).sum()
    total = series.notna().sum()
    if falhas > 0:
        print(f"   ⚠ data_inversa: {falhas}/{total} datas não parseadas (ano {ano_arquivo})")
        print(f"     Exemplos de falha: {series[resultado.isna()].dropna().head(3).tolist()}")
    else:
        print(f"   ✓ data_inversa: todas as {total} datas parseadas com sucesso")

    # Falha em massa indica um formato de data novo/desconhecido: interrompe em
    # vez de gerar um CSV processado com a coluna inteira nula.
    if total > 0 and falhas / total > LIMITE_FALHA_DATA:
        raise ValueError(
            f"data_inversa: {falhas}/{total} datas não parseadas no arquivo de {ano_arquivo} "
            f"(limite {LIMITE_FALHA_DATA:.0%}). Adicione o formato em `formatos`."
        )

    return resultado


# ------------------------------------------------------------------------------
# UTILITÁRIO: fim_de_semana (0/1) a partir da data, com o texto como reserva
# ------------------------------------------------------------------------------
DIAS_FIM_DE_SEMANA = {"sabado", "domingo"}


def derivar_fim_de_semana(data: pd.DataFrame) -> pd.Series:
    """Int64 0/1; <NA> quando não há data nem dia_semana utilizável."""
    resultado = pd.Series(pd.NA, index=data.index, dtype="Int64")

    if "dia_semana" in data.columns:
        # Compara pela chave sem acento/caixa: cobre "Sábado", "sábado", "SABADO"...
        dia = data["dia_semana"].astype("string").map(
            lambda v: pd.NA if pd.isna(v) else chave(v).split("-")[0]
        )
        validos = dia.notna()
        resultado[validos] = dia[validos].isin(DIAS_FIM_DE_SEMANA).astype(int)

    if "data_inversa" in data.columns:
        validos = data["data_inversa"].notna()
        resultado[validos] = (data.loc[validos, "data_inversa"].dt.dayofweek >= 5).astype(int)

    return resultado


# ------------------------------------------------------------------------------
# VALIDAÇÃO: só avisa (não altera dados) sobre inconsistências conhecidas da fonte
# ------------------------------------------------------------------------------
KM_MAXIMO_PLAUSIVEL = 5000  # a maior BR (BR-116) tem ~4.660 km


def validar_consistencia(data: pd.DataFrame) -> None:
    cols_pessoas = ["mortos", "feridos_leves", "feridos_graves", "ilesos", "ignorados"]
    if {"pessoas", *cols_pessoas} <= set(data.columns):
        soma = data[cols_pessoas].sum(axis=1)
        diverge = (soma != data["pessoas"]) & data["pessoas"].notna()
        if diverge.any():
            print(f"   ⚠ {diverge.sum()} linha(s) ({diverge.mean():.1%}) com "
                  f"mortos+feridos+ilesos+ignorados != pessoas")

    if "km" in data.columns:
        km_alto = (data["km"] > KM_MAXIMO_PLAUSIVEL).sum()
        if km_alto:
            print(f"   ⚠ {km_alto} linha(s) com km > {KM_MAXIMO_PLAUSIVEL} (implausível)")

    if "br" in data.columns:
        br_zero = (data["br"] == "0").sum()
        if br_zero:
            print(f"   ⚠ {br_zero} linha(s) com br = 0")

    if "fim_de_semana" in data.columns and data["fim_de_semana"].isna().any():
        print(f"   ⚠ {data['fim_de_semana'].isna().sum()} linha(s) sem data nem dia_semana "
              f"(fim_de_semana nulo)")


# ------------------------------------------------------------------------------
# COLETA: Lista arquivos CSV no diretório raw
# ------------------------------------------------------------------------------
def get_data() -> list[str]:
    if not os.path.exists(RAW_DATA_PATH):
        print(f"[ERRO] Diretório não encontrado: {RAW_DATA_PATH}")
        return []
    arquivos = [f for f in os.listdir(RAW_DATA_PATH) if f.endswith(".csv")]
    print(f"[INFO] {len(arquivos)} arquivo(s) encontrado(s) para processamento.")
    return arquivos


# ------------------------------------------------------------------------------
# PRÉ-PROCESSAMENTO PRINCIPAL
# ------------------------------------------------------------------------------
def pre_process(arquivos: list[str]):
    if not arquivos:
        print("Nenhum arquivo encontrado.")
        return

    for arquivo in arquivos:
        print(f"\n{'='*60}")
        print(f" Processando: {arquivo}")
        print(f"{'='*60}")
        caminho_completo = os.path.join(RAW_DATA_PATH, arquivo)

        try:
            # Extrai o ano do nome do arquivo
            match = re.search(r"(\d{4})", arquivo)
            ano_arquivo = int(match.group(1)) if match else 2000
            print(f"   Ano inferido: {ano_arquivo}")

            # ------------------------------------------------------------------
            # ETAPA 1 — Leitura com encoding detectado automaticamente
            # Correção do problema principal: ao invés de adivinhar com try/except,
            # detectamos o encoding real dos bytes antes de qualquer leitura.
            # O dtype=str para todas as colunas na leitura garante que nenhuma
            # conversão automática do pandas corrumpa os dados antes do nosso
            # tratamento explícito abaixo.
            # ------------------------------------------------------------------
            encoding_detectado = detect_encoding(caminho_completo)

            data = pd.read_csv(
                caminho_completo,
                header=0,
                sep=";",
                encoding=encoding_detectado,
                dtype=str,          # Lê tudo como string — convertemos nós mesmos
                low_memory=False,   # Evita o DtypeWarning de inferência de tipo misto
                keep_default_na=False  # Não converte "N/A", "(null)" automaticamente ainda
            )
            print(f"   Linhas lidas: {len(data):,} | Colunas: {len(data.columns)}")

            # ------------------------------------------------------------------
            # ETAPA 2 — Limpeza geral
            # ------------------------------------------------------------------

            # id da PRF -> id_prf: chave de junção com os conjuntos por pessoa.
            # Alguns anos trazem o id como "99973.0", por isso o to_numeric.
            if "id" not in data.columns:
                raise ValueError("coluna 'id' ausente: sem ela não há chave natural do acidente")
            data["id"] = pd.to_numeric(data["id"].str.strip(), errors="coerce").astype("Int64")
            sem_id = data["id"].isna().sum()
            if sem_id:
                raise ValueError(f"{sem_id} linha(s) com id não numérico")

            # No BR-Brasil há ids repetidos no mesmo arquivo: é o mesmo acidente com
            # algum atributo de condição divergente (meteorologia, pista, uso do solo).
            # Manter os dois contaria as vítimas em dobro: fica o primeiro.
            repetidos = data["id"].duplicated()
            if repetidos.any():
                print(f"   ⚠ {repetidos.sum()} linha(s) com id repetido descartada(s) (mantida a primeira)")
                data = data[~repetidos]

            # Linhas iguais em tudo menos no id são registros distintos na PRF: mantidas
            idênticas = data.drop(columns=["id"]).duplicated().sum()
            if idênticas:
                print(f"   ℹ {idênticas} linha(s) idênticas exceto pelo id (mantidas)")
            data = data.rename(columns={"id": "id_prf"})

            # Normaliza todos os marcadores de nulo para NaN real do pandas
            # Feito ANTES de qualquer conversão de tipo
            nulos_textuais = ["(null)", "N/A", "NA", "", " ", "nan", "NaN"]
            data.replace(nulos_textuais, np.nan, inplace=True)

            # ------------------------------------------------------------------
            # ETAPA 3 — Conversões explícitas por coluna
            # Cada conversão tem um motivo claro.
            # ------------------------------------------------------------------

            # Colunas categóricas: string do pandas (nullable) é mais eficiente
            # que object para colunas com cardinalidade baixa
            colunas_string = [
                "uf", "municipio", "causa_acidente", "tipo_acidente",
                "classificacao_acidente", "fase_dia", "sentido_via",
                "condicao_metereologica", "tipo_pista", "tracado_via", "uso_solo"
            ]
            for col in colunas_string:
                if col in data.columns:
                    # strip() remove espaços extras que aparecem em alguns arquivos
                    data[col] = data[col].str.strip().astype("string")

            # br: pode ser número ou "S/N" em alguns anos — mantemos como string
            if "br" in data.columns:
                data["br"] = data["br"].str.strip().astype("string")

            # km: vírgula decimal é padrão brasileiro no CSV da PRF
            if "km" in data.columns:
                data["km"] = pd.to_numeric(
                    data["km"].str.replace(",", ".", regex=False),
                    errors="coerce"
                )

            # data_inversa: usa nossa função robusta com múltiplos formatos
            if "data_inversa" in data.columns:
                data["data_inversa"] = parse_data_inversa(data["data_inversa"], ano_arquivo)

            # horario: extrai apenas o time, descartando a parte de data
            if "horario" in data.columns:
                data["horario"] = pd.to_datetime(
                    data["horario"], format="%H:%M:%S", errors="coerce"
                ).dt.time

            # fim_de_semana (0/1): deriva da data (mais confiável); o texto de
            # dia_semana é só reserva quando a data falta. Sem nenhum dos dois
            # fica nulo (o load descarta a linha com aviso) em vez de virar "dia útil".
            data["fim_de_semana"] = derivar_fim_de_semana(data)

            # Colunas numéricas inteiras (contagens)
            colunas_int = ["pessoas", "mortos", "feridos_leves", "feridos_graves",
                           "ilesos", "ignorados", "feridos", "veiculos"]
            for col in colunas_int:
                if col in data.columns:
                    data[col] = pd.to_numeric(data[col], errors="coerce").astype("Int64")

            # ------------------------------------------------------------------
            # ETAPA 3.1 — Padronização entre esquemas (<= 2016 vs >= 2017)
            # Unifica grafia das colunas originais e cria as colunas *_grupo
            # comparáveis entre todos os anos (ver etl/padronizacao.py).
            # ------------------------------------------------------------------
            data = padronizar(data)

            # ------------------------------------------------------------------
            # ETAPA 4 — Tratamento condicional pela estrutura do arquivo
            # Arquivos com latitude/longitude (>= 2017) têm também as colunas
            # operacionais. A decisão é pelas colunas presentes, não pelo ano
            # do nome do arquivo: se a PRF mudar o layout num ano diferente, funciona.
            # ------------------------------------------------------------------
            # "ano" só existia até 2015 e é derivável de data_inversa
            data = data.drop(columns=["ano"], errors="ignore")

            if "latitude" in data.columns and "longitude" in data.columns:
                print(f"   Schema com coordenadas: processando lat/lon e colunas operacionais")
                # Coordenadas e estrutura administrativa só existem no BAT (2017+)
                data["sistema_origem"] = "BAT"

                for col in ["delegacia", "uop", "regional"]:
                    if col in data.columns:
                        data[col] = data[col].replace(nulos_textuais, np.nan)
                        data[col] = data[col].astype("string")

                # TODO(coordenadas): descartar a linha por coordenada inválida é provisório;
                # será substituído pela lógica padronizada de interpolação.
                data["latitude"] = pd.to_numeric(
                    data["latitude"].str.replace(",", ".", regex=False), errors="coerce"
                )
                data["longitude"] = pd.to_numeric(
                    data["longitude"].str.replace(",", ".", regex=False), errors="coerce"
                )

                antes = len(data)
                # Remove registros com coordenadas ausentes ou fora dos limites do Brasil
                # Bbox aproximado: lat [-34, 6], lon [-74, -28]
                data = data.dropna(subset=["latitude", "longitude"])
                data = data[
                    (data["latitude"].between(-34, 6)) &
                    (data["longitude"].between(-74, -28))
                ]
                removidos = antes - len(data)
                if removidos > 0:
                    print(f"   ⚠ {removidos} registros removidos por coordenadas inválidas")

            else:
                print(f"   Schema sem coordenadas: preenchendo colunas ausentes com NA")
                data["sistema_origem"] = "BR-Brasil"
                for col in ["latitude", "longitude", "regional", "delegacia", "uop"]:
                    if col not in data.columns:
                        data[col] = pd.NA

            # ------------------------------------------------------------------
            # ETAPA 5 — Salvamento
            # Encoding UTF-8 com BOM (utf-8-sig) para compatibilidade com Excel,
            # que ignora BOM mas lê os acentos corretamente.
            # ------------------------------------------------------------------
            validar_consistencia(data)

            arquivo_saida = f"processed_{arquivo}"
            caminho_saida = os.path.join(PROCESSED_DATA_PATH, arquivo_saida)
            os.makedirs(PROCESSED_DATA_PATH, exist_ok=True)

            data.to_csv(
                caminho_saida,
                index=False,
                sep=";",
                encoding="utf-8-sig"   # UTF-8 com BOM — acentos preservados em qualquer leitor
            )

            print(f"\n   [OK] Salvo em: {caminho_saida}")
            print(f"   Linhas finais: {len(data):,}")

        except Exception as e:
            print(f"\n   [ERRO] Falha ao processar {arquivo}: {e}\n")
            raise  # Re-raise para não engolir erros silenciosamente em dev


# ------------------------------------------------------------------------------
# EXECUÇÃO
# ------------------------------------------------------------------------------
if __name__ == "__main__":
    arquivos = get_data()
    pre_process(arquivos)