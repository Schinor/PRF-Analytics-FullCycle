"""
Padronização das colunas categóricas entre os dois "esquemas" dos dados da PRF
(arquivos <= 2016 e >= 2017).

Princípio: só se unifica o que é a MESMA categoria (mesma coisa escrita de outro
jeito) ou o que é refinamento de uma categoria mais ampla.

  1. Normalização de grafia (sem perda de informação) nas colunas originais:
     caixa, acentos e sinônimos exatos. Ex.: "Ceu Claro" / "Céu Claro".
  2. Colunas `*_grupo` (comparáveis entre todos os anos): agrupam no nível mais
     grosso que existe nos dois períodos. A coluna original continua com o
     detalhe (ex.: as ~90 causas pós-2017).

  3. `is_urbano` (booleano): harmoniza `uso_solo`, que é "Urbano/Rural" (<= 2016)
     e "Sim/Não" (>= 2017). O mapeamento Sim = Urbano, Não = Rural é oficial
     (dicionário da PRF, ver docs/DICIONARIO_DE_DADOS.md). A proporção de urbanos
     mudou entre os sistemas (Guarulhos: 99% urbano -> 81% "Sim"): comparar
     % urbano entre os dois períodos exige cautela.
"""
import unicodedata

import pandas as pd

# ------------------------------------------------------------------------------
# Utilitários
# ------------------------------------------------------------------------------


def chave(valor: str) -> str:
    """Chave de comparação: sem acento, minúscula, espaços colapsados."""
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFKD", valor) if not unicodedata.combining(c)
    )
    return " ".join(sem_acento.lower().split())


def _sentenca(valor):
    """'Ceu Claro ' -> 'Ceu claro'. Nulos passam direto."""
    if pd.isna(valor):
        return pd.NA
    texto = " ".join(str(valor).split()).lower()
    return texto[:1].upper() + texto[1:] if texto else pd.NA


def _dicionario(mapa: dict) -> dict:
    """Indexa o mapa pela chave normalizada, para não depender de caixa/acento."""
    return {chave(k): v for k, v in mapa.items()}


def _aplicar(serie: pd.Series, mapa: dict, padrao=None) -> pd.Series:
    """Mapeia pela chave normalizada. Sem entrada no mapa: `padrao` (ou o próprio valor)."""
    def converter(v):
        if pd.isna(v):
            return pd.NA
        k = chave(str(v))
        if k in mapa:
            return mapa[k]
        return v if padrao is None else padrao
    return serie.map(converter).astype("string")


# ------------------------------------------------------------------------------
# 1. Normalização de grafia (colunas originais)
# ------------------------------------------------------------------------------
DIA_SEMANA = _dicionario({
    "segunda": "segunda-feira", "segunda-feira": "segunda-feira",
    "terça": "terça-feira", "terça-feira": "terça-feira",
    "quarta": "quarta-feira", "quarta-feira": "quarta-feira",
    "quinta": "quinta-feira", "quinta-feira": "quinta-feira",
    "sexta": "sexta-feira", "sexta-feira": "sexta-feira",
    "sábado": "sábado", "domingo": "domingo",
})

# Aplicado depois de `_sentenca` (ex.: "Ceu Claro" -> "Ceu claro")
CONDICAO_METEREOLOGICA = _dicionario({
    "Ceu claro": "Céu claro",
    "Ignorada": "Ignorado",
})

# uso_solo -> is_urbano. BR-Brasil: Urbano/Rural; BAT: Sim (urbano) / Não (rural)
USO_SOLO_URBANO = _dicionario({
    "Urbano": True, "Sim": True,
    "Rural": False, "Não": False,
})

COLUNAS_SENTENCA =["causa_acidente", "tipo_acidente", "fase_dia", "condicao_metereologica"]

# ------------------------------------------------------------------------------
# 2. Grupos comparáveis entre períodos
# ------------------------------------------------------------------------------

# causa_acidente: as 11 categorias <= 2016 são o denominador comum. Do período
# >= 2017 só entram as causas que são sucessoras diretas de uma categoria antiga.
# O resto vai para "Outras" — note que "Outras" <= 2016 era "não especificado"
# (29% dos registros) e >= 2017 passa a significar "causa específica sem
# equivalente antigo": a proporção dessa categoria NÃO é comparável entre os períodos.
CAUSA_GRUPO_PADRAO = "Outras"
CAUSA_GRUPO = _dicionario({
    # --- Animais na pista
    "Animais na Pista": "Animais na pista",
    # --- Defeito mecânico em veículo
    "Defeito mecânico em veículo": "Defeito mecânico em veículo",
    "Defeito Mecânico no Veículo": "Defeito mecânico em veículo",
    "Demais falhas mecânicas ou elétricas": "Defeito mecânico em veículo",
    "Problema com o freio": "Defeito mecânico em veículo",
    "Problema na suspensão": "Defeito mecânico em veículo",
    "Avarias e/ou desgaste excessivo no pneu": "Defeito mecânico em veículo",
    # --- Defeito na via
    "Defeito na via": "Defeito na via",
    "Demais falhas na via": "Defeito na via",
    "Pista esburacada": "Defeito na via",
    "Acostamento em desnível": "Defeito na via",
    "Afundamento ou ondulação no pavimento": "Defeito na via",
    "Pista em desnível": "Defeito na via",
    # --- Desobediência à sinalização
    "Desobediência à sinalização": "Desobediência à sinalização",
    "Desobediência às normas de trânsito pelo condutor": "Desobediência à sinalização",
    "Condutor desrespeitou a iluminação vermelha do semáforo": "Desobediência à sinalização",
    "Conversão proibida": "Desobediência à sinalização",
    "Retorno proibido": "Desobediência à sinalização",
    # --- Dormindo
    "Dormindo": "Dormindo",
    "Condutor Dormindo": "Dormindo",
    # --- Falta de atenção
    "Falta de atenção": "Falta de atenção",
    "Falta de Atenção à Condução": "Falta de atenção",
    "Condutor usando celular": "Falta de atenção",
    # --- Ingestão de álcool
    "Ingestão de álcool": "Ingestão de álcool",
    "Ingestão de álcool pelo condutor": "Ingestão de álcool",
    # --- Não guardar distância de segurança
    "Não guardar distância de segurança": "Não guardar distância de segurança",
    "Condutor deixou de manter distância do veículo da frente": "Não guardar distância de segurança",
    # --- Ultrapassagem indevida
    "Ultrapassagem indevida": "Ultrapassagem indevida",
    # --- Velocidade incompatível
    "Velocidade incompatível": "Velocidade incompatível",
})
# Deixadas em "Outras" de propósito por serem ambíguas (decidir com o dicionário
# de dados da PRF): "Reação tardia ou ineficiente do condutor", "Ausência de reação
# do condutor", "Acessar a via sem observar a presença dos outros veículos",
# "Manobra de mudança de faixa", "Pista escorregadia", "Acumulo de água/óleo/areia
# sobre o pavimento", "Sinalização ... insuficiente/mal posicionada", "Curva acentuada".

# tipo_acidente: nível mais grosso comum aos dois períodos.
TIPO_ACIDENTE_GRUPO = _dicionario({
    "Atropelamento de animal": "Atropelamento de animal",
    "Atropelamento de pessoa": "Atropelamento de pedestre",
    "Atropelamento de pedestre": "Atropelamento de pedestre",
    "Capotamento": "Capotamento",
    "Colisão frontal": "Colisão frontal",
    "Colisão traseira": "Colisão traseira",
    "Colisão transversal": "Colisão transversal",
    # >= 2017 subdivide a lateral por sentido; <= 2016 tem uma só
    "Colisão lateral": "Colisão lateral",
    "Colisão lateral mesmo sentido": "Colisão lateral",
    "Colisão lateral sentido oposto": "Colisão lateral",
    # objeto fixo/estático/móvel/genérico: distinção não é consistente entre períodos
    "Colisão com objeto": "Colisão com objeto",
    "Colisão com objeto fixo": "Colisão com objeto",
    "Colisão com objeto estático": "Colisão com objeto",
    "Colisão com objeto móvel": "Colisão com objeto",
    "Colisão com objeto em movimento": "Colisão com objeto",
    "Saída de pista": "Saída de pista",
    "Saída de leito carroçável": "Saída de pista",
    "Tombamento": "Tombamento",
    "Incêndio": "Incêndio",
    "Danos eventuais": "Danos eventuais",
    "Derramamento de carga": "Derramamento de carga",
})
# Sem equivalente no outro período, mantidos como estão (grupo = valor normalizado):
# "Colisão com bicicleta", "Queda de motocicleta / bicicleta / veículo" (<= 2016);
# "Queda de ocupante de veículo", "Engavetamento", "Eventos atípicos",
# "Sinistro pessoal de trânsito" (>= 2017).

# tracado_via: <= 2016 é valor único (Reta/Curva/Cruzamento); >= 2017 é lista
# separada por ";" ("Reta;Declive"). Precedência para reduzir a lista a um valor.
TRACADO_CRUZAMENTO = {"cruzamento", "intersecao de vias", "rotatoria"}
TRACADO_GRUPO_OUTROS = "Outros"


def _tokens_tracado(valor) -> list:
    if pd.isna(valor):
        return []
    return sorted({_sentenca(t) for t in str(valor).split(";") if t.strip()})


def _grupo_tracado(valor):
    tokens = _tokens_tracado(valor)
    if not tokens:
        return pd.NA
    chaves = {chave(t) for t in tokens}
    if chaves & TRACADO_CRUZAMENTO:
        return "Cruzamento"
    if "curva" in chaves:
        return "Curva"
    if "reta" in chaves:
        return "Reta"
    return TRACADO_GRUPO_OUTROS  # ex.: só "Ponte", "Viaduto", "Em obras"


# ------------------------------------------------------------------------------
# Função principal
# ------------------------------------------------------------------------------
def padronizar(df: pd.DataFrame) -> pd.DataFrame:
    """Normaliza a grafia das colunas originais e cria as colunas `*_grupo` e `is_urbano`."""
    df = df.copy()

    if "dia_semana" in df.columns:
        df["dia_semana"] = _aplicar(df["dia_semana"].astype("string"), DIA_SEMANA)

    for col in COLUNAS_SENTENCA:
        if col in df.columns:
            df[col] = df[col].map(_sentenca).astype("string")

    if "condicao_metereologica" in df.columns:
        df["condicao_metereologica"] = _aplicar(df["condicao_metereologica"], CONDICAO_METEREOLOGICA)

    if "uso_solo" in df.columns:
        # Valor fora do mapa vira nulo (não há como saber se é urbano)
        df["is_urbano"] = df["uso_solo"].map(
            lambda v: pd.NA if pd.isna(v) else USO_SOLO_URBANO.get(chave(str(v)), pd.NA)
        ).astype("boolean")

    if "tracado_via" in df.columns:
        df["tracado_via_grupo"] = df["tracado_via"].map(_grupo_tracado).astype("string")
        df["tracado_via"] = df["tracado_via"].map(
            lambda v: ";".join(_tokens_tracado(v)) if pd.notna(v) else pd.NA
        ).astype("string")

    if "causa_acidente" in df.columns:
        df["causa_acidente_grupo"] = _aplicar(
            df["causa_acidente"], CAUSA_GRUPO, padrao=CAUSA_GRUPO_PADRAO
        )
    if "tipo_acidente" in df.columns:
        df["tipo_acidente_grupo"] = _aplicar(df["tipo_acidente"], TIPO_ACIDENTE_GRUPO)

    return df
