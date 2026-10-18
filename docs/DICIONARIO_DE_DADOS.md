# Dicionário de Dados — Acidentes de Trânsito PRF

> Síntese consolidada dos cinco dicionários oficiais publicados pela Polícia Rodoviária Federal (PRF) para os dados abertos de acidentes em rodovias federais (versões de setembro/2016 e setembro/2017).
> Projeto: **PRF Analytics Full Cycle** — etapa de Engenharia de Dados.

---

## Sumário

1. [Contexto: os dois sistemas de registro](#1-contexto-os-dois-sistemas-de-registro)
2. [Os conjuntos de dados (granularidades)](#2-os-conjuntos-de-dados-granularidades)
3. [Matriz de presença das variáveis](#3-matriz-de-presença-das-variáveis)
4. [Dicionário consolidado](#4-dicionário-consolidado)
   - 4.1 [Identificadores](#41-identificadores)
   - 4.2 [Tempo](#42-tempo)
   - 4.3 [Localização](#43-localização)
   - 4.4 [Dinâmica do acidente](#44-dinâmica-do-acidente)
   - 4.5 [Condições do ambiente e da via](#45-condições-do-ambiente-e-da-via)
   - 4.6 [Contagens por ocorrência](#46-contagens-por-ocorrência)
   - 4.7 [Veículo](#47-veículo)
   - 4.8 [Pessoa envolvida](#48-pessoa-envolvida)
   - 4.9 [Estrutura administrativa da PRF](#49-estrutura-administrativa-da-prf)
5. [Como os conjuntos se relacionam](#5-como-os-conjuntos-se-relacionam)
6. [Diferenças BR-Brasil × BAT](#6-diferenças-br-brasil--bat)
7. [Armadilhas e regras de tratamento (ETL)](#7-armadilhas-e-regras-de-tratamento-etl)
8. [Valores sentinela e faltantes](#8-valores-sentinela-e-faltantes)

---

## 1. Contexto: os dois sistemas de registro

A PRF atende cerca de **70.000 km de rodovias federais**. O policial que atende a ocorrência registra dados sobre os envolvidos, o local, os veículos e a dinâmica do acidente. Esse registro passou por dois sistemas:

| Sistema | Período | Observação |
|---|---|---|
| **BR-Brasil** | 2007 – 2016 | Em produção nacional desde 2007 — por isso 2007 é o ano mínimo disponível. |
| **BAT** (Boletim de Acidente de Trânsito) | jan/2017 em diante | Substituiu o BR-Brasil. Mantém as informações principais e acrescenta variáveis novas (coordenadas, estrutura administrativa, causa principal, ordem dos eventos, flags de estado físico). |

Segundo a própria PRF, os dois sistemas trazem **as mesmas informações principais**, mas o BAT incorpora novas variáveis — por isso os dicionários descrevem cada sistema separadamente.

---

## 2. Os conjuntos de dados (granularidades)

A PRF publica os dados em três granularidades. Entender o **grão** (o que uma linha representa) é a primeira decisão de modelagem.

| Conjunto | Uma linha representa | Sistemas | Filtros aplicados pela PRF |
|---|---|---|---|
| **A. Por ocorrência** (`datatran`) | Um acidente | BR-Brasil e BAT | **BAT:** só a causa marcada como principal; só o tipo de acidente de ordem 1. |
| **B. Por pessoa** (`acidentes`) | Uma pessoa envolvida em um acidente | BR-Brasil e BAT | **BAT:** só a causa principal; só o tipo de ordem 1. |
| **C. Por pessoa – todas as causas e tipos** (`acidentes_completo`) | Uma pessoa × uma causa × um tipo de acidente | Somente BAT | **Nenhum** — traz todas as causas (com flag `causa_principal`) e toda a sequência de eventos (`ordem_tipo_acidente`). |

> Os nomes entre parênteses são os nomes usuais dos arquivos no portal de dados abertos da PRF; confira contra os arquivos efetivamente baixados.

**Consequência prática:** no conjunto C, a mesma pessoa aparece em várias linhas (uma por combinação causa/tipo). Contagens de pessoas ou acidentes nele exigem `DISTINCT` em `pesid` / `id`.

---

## 3. Matriz de presença das variáveis

Legenda: ✅ presente · — ausente

| Variável | Ocorrência BR-Brasil | Ocorrência BAT | Pessoa BR-Brasil | Pessoa BAT | Pessoa BAT completo |
|---|:---:|:---:|:---:|:---:|:---:|
| `id` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `pesid` | — | — | ✅ | ✅ | ✅ |
| `data_inversa` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `dia_semana` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `horario` | ✅ | ✅ ¹ | ✅ | ✅ | ✅ |
| `uf` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `br` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `km` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `municipio` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `causa_principal` | — | — | — | — | ✅ |
| `causa_acidente` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `ordem_tipo_acidente` | — | — | — | — | ✅ |
| `tipo_acidente` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `classificacao_acidente` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `fase_dia` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `sentido_via` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `condicao_metereologica` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `tipo_pista` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `tracado_via` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `uso_solo` | ✅ | ✅ | ✅ | ✅ | ✅ |
| `pessoas` | ✅ | ✅ | — | — | — |
| `mortos` | ✅ (contagem) | ✅ (contagem) | — | ✅ (binário) | ✅ (binário) |
| `feridos_leves` | ✅ (contagem) | ✅ (contagem) | — | ✅ (binário) | ✅ (binário) |
| `feridos_graves` | ✅ (contagem) | ✅ (contagem) | — | ✅ (binário) | ✅ (binário) |
| `ilesos` | ✅ (contagem) | ✅ (contagem) | — | ✅ (binário) | ✅ (binário) |
| `ignorados` | ✅ | ✅ | — | — | — |
| `feridos` | ✅ | ✅ | — | — | — |
| `veiculos` | ✅ | ✅ | — | — | — |
| `id_veiculo` | — | — | ✅ | ✅ | ✅ |
| `tipo_veiculo` | — | — | ✅ | ✅ | ✅ |
| `marca` | — | — | ✅ ² | ✅ | ✅ |
| `ano_fabricacao_veiculo` | — | — | ✅ | ✅ | ✅ |
| `tipo_envolvido` | — | — | ✅ | ✅ | ✅ |
| `estado_fisico` | — | — | ✅ | ✅ | ✅ |
| `idade` | — | — | ✅ | ✅ | ✅ |
| `sexo` | — | — | ✅ | ✅ | ✅ |
| `nacionalidade` | — | — | ✅ | — | — |
| `naturalidade` | — | — | ✅ | — | — |
| `latitude` | — | ✅ | — | ✅ | ✅ |
| `longitude` | — | ✅ | — | ✅ | ✅ |
| `regional` | — | ✅ | — | ✅ | ✅ |
| `delegacia` | — | ✅ | — | ✅ | ✅ |
| `uop` | — | ✅ | — | ✅ | ✅ |

¹ No dicionário de ocorrência BAT o nome aparece acentuado (`horário`); nos demais, `horario`.
² No BR-Brasil, `marca` contém **marca e modelo**; no BAT, apenas a marca.

> **Nota sobre nomes:** os dicionários escrevem `classificação_acidente` e `condição_meteorologica` com acento. Nos CSVs os cabeçalhos costumam vir sem acento (e, em vários anos, com a grafia `condicao_metereologica`). Normalize os nomes de coluna no ETL em vez de confiar no dicionário.

---

## 4. Dicionário consolidado

Colunas: **Tipo sugerido** é uma recomendação para o banco (PostgreSQL), não algo definido pela PRF.

### 4.1 Identificadores

| Variável | Descrição | Tipo sugerido | Observações |
|---|---|---|---|
| `id` | Identificador numérico do acidente. | `BIGINT` | Chave de junção entre os conjuntos por ocorrência e por pessoa. |
| `pesid` | Identificador numérico da pessoa envolvida. No BR-Brasil, identifica de forma unívoca cada pessoa envolvida nos acidentes registrados. | `BIGINT` | Só nos conjuntos por pessoa. Pode vir nulo/vazio em alguns anos — validar. |
| `id_veiculo` | Identificador numérico do veículo envolvido. No BR-Brasil, identifica de forma unívoca cada veículo. | `BIGINT` | Pedestres não têm veículo associado (esperar nulos). |

### 4.2 Tempo

| Variável | Descrição | Tipo sugerido | Observações |
|---|---|---|---|
| `data_inversa` | Data da ocorrência. | `DATE` | Dicionário diz `dd/mm/aaaa`, mas há anos publicados em `aaaa-mm-dd`. Fazer parsing tolerante aos dois formatos. |
| `dia_semana` | Dia da semana da ocorrência (Segunda, Terça, …). | `VARCHAR` / derivável | Redundante com `data_inversa`; a grafia varia entre anos (com/sem "-feira", maiúsculas). Preferir recalcular a partir da data. |
| `horario` | Horário da ocorrência (`hh:mm:ss`). | `TIME` | Combinar com a data para obter `TIMESTAMP`. |
| `fase_dia` | Fase do dia no momento do acidente (Amanhecer, Pleno dia, Anoitecer, Plena noite). | `VARCHAR` (categórica) | Útil como feature; é uma percepção do agente, não derivada do relógio. |

### 4.3 Localização

| Variável | Descrição | Tipo sugerido | Observações |
|---|---|---|---|
| `uf` | Unidade da Federação (MG, PE, DF…). | `CHAR(2)` | UF **do local** do acidente (≠ UF da regional; ver 4.9). |
| `br` | Número da rodovia federal (BR) do acidente. | `SMALLINT` | Pode vir vazio/nulo em alguns registros. |
| `km` | Quilômetro onde ocorreu o acidente; mínimo 0,1 km; decimal separado por **ponto** segundo o dicionário. | `NUMERIC(7,1)` | Na prática há arquivos com **vírgula** decimal. Normalizar antes de converter. |
| `municipio` | Nome do município de ocorrência. | `VARCHAR` | Sem código IBGE — para cruzar com outras bases, fazer join por nome + UF (atenção a acentos/caixa). |
| `latitude` | Latitude do local, em graus decimais (geodésico). | `NUMERIC(10,7)` | **Apenas BAT (2017+).** Pode vir com vírgula decimal ou com valores fora do Brasil — validar faixa. |
| `longitude` | Longitude do local, em graus decimais (geodésico). | `NUMERIC(10,7)` | Idem. |
| `sentido_via` | Sentido da via considerando o ponto de colisão: Crescente ou Decrescente. | `VARCHAR` (categórica) | Refere-se à quilometragem crescente/decrescente da BR. Pode conter "Não Informado". |
| `uso_solo` | Característica do local. BR-Brasil: "Urbano" ou "Rural". BAT: **"Sim" = Urbano, "Não" = Rural**. | `BOOLEAN` (`is_urbano`) | ⚠️ Codificação diferente entre sistemas — padronizar. |

### 4.4 Dinâmica do acidente

| Variável | Descrição | Tipo sugerido | Observações |
|---|---|---|---|
| `causa_acidente` | **BR-Brasil:** causa presumível (ex.: Falta de atenção, Velocidade incompatível). **BAT (ocorrência e pessoa):** a causa **principal** do acidente — registros com causa principal = "Não" são excluídos. **BAT completo:** causa presumível, baseada nos vestígios, indícios e provas colhidas no local (uma linha por causa). | `VARCHAR` (categórica) | Vocabulário de causas mudou entre BR-Brasil e BAT; criar tabela de-para se for unir séries. |
| `causa_principal` | Indica se a causa daquela linha foi identificada pelo policial como principal (Sim/Não). | `BOOLEAN` | **Só no conjunto C.** Filtrar `causa_principal = 'Sim'` reproduz a lógica dos conjuntos A/B. |
| `tipo_acidente` | Tipo do acidente (ex.: Colisão frontal, Saída de pista). **BAT A/B:** somente o evento de ordem 1. | `VARCHAR` (categórica) | Lista de tipos também mudou entre sistemas. |
| `ordem_tipo_acidente` | Número que indica a sequência cronológica dos eventos sucessivos dentro do mesmo acidente (1 = primeiro evento). | `SMALLINT` | **Só no conjunto C.** Ex.: 1 = Colisão traseira → 2 = Saída de pista → 3 = Capotamento. |
| `classificacao_acidente` | Gravidade do acidente: Sem Vítimas, Com Vítimas Feridas, Com Vítimas Fatais, Ignorado. | `VARCHAR` (ordinal) | Candidata natural a **variável-alvo** do modelo de severidade. Ordem: Sem Vítimas < Feridas < Fatais. |

### 4.5 Condições do ambiente e da via

| Variável | Descrição | Tipo sugerido | Observações |
|---|---|---|---|
| `condicao_metereologica` | Condição meteorológica no momento do acidente (Céu claro, Chuva, Vento, Nublado, Neblina…). | `VARCHAR` (categórica) | Inclui "Ignorado"/"Ignorada" — tratar como faltante. |
| `tipo_pista` | Tipo de pista conforme a quantidade de faixas: Simples, Dupla ou Múltipla. | `VARCHAR` (categórica) | |
| `tracado_via` | Traçado da via. BR-Brasil: Reta, Curva ou Cruzamento. BAT: descrição mais ampla. | `VARCHAR` | No BAT pode conter **vários valores concatenados** por `;` (ex.: "Reta;Aclive"). Considerar explodir em flags (`is_reta`, `is_curva`, …). |

### 4.6 Contagens por ocorrência

Presentes apenas no conjunto **por ocorrência** (A). Todas são inteiros ≥ 0.

| Variável | Descrição | Regra de consistência |
|---|---|---|
| `pessoas` | Total de pessoas envolvidas. | `pessoas = mortos + feridos_leves + feridos_graves + ilesos + ignorados` |
| `mortos` | Total de mortos. | |
| `feridos_leves` | Total de feridos leves. | |
| `feridos_graves` | Total de feridos graves. | |
| `ilesos` | Total de ilesos. | |
| `ignorados` | Total de pessoas cujo estado físico não foi apurado. | |
| `feridos` | Total de feridos (= `feridos_leves + feridos_graves`). | Coluna **derivada** — pode ser recalculada e usada como checagem. |
| `veiculos` | Total de veículos envolvidos. | |

> As duas regras acima são boas candidatas a **testes de qualidade de dados** na pipeline (ex.: Great Expectations / asserts no pandas).
>
> ⚠️ **Verificação nos dados reais (arquivos `datatran` 2007–2026, out/2026):**
>
> | Regra | BR-Brasil (2007–2016) | BAT (2017+) |
> |---|---|---|
> | `feridos = feridos_leves + feridos_graves` | 100% das linhas | 100% das linhas |
> | `pessoas = mortos + feridos_leves + feridos_graves + ilesos + ignorados` | Falha em 2–18 linhas por ano | **Falha em ~5% das linhas** (35.305 em 2017–2026) |
>
> No BAT a divergência tem **sempre o mesmo sentido**: a soma das categorias é **maior** que `pessoas` (diferença mediana −1, máxima −80). Ou seja, há pessoas contadas em alguma categoria de estado físico mas não no total. A causa não está documentada pela PRF.
>
> **Tratamento no projeto:** a regra de `pessoas` é apenas um **aviso** em `etl/transform.py` (`validar_consistencia`) e não descarta linhas. Para análises de vítimas, prefira as colunas por categoria (`mortos`, `feridos_*`, `ilesos`) em vez de `pessoas`.

### 4.7 Veículo

Presentes apenas nos conjuntos **por pessoa** (B e C).

| Variável | Descrição | Tipo sugerido | Observações |
|---|---|---|---|
| `tipo_veiculo` | Tipo do veículo conforme o **Art. 96 do Código de Trânsito Brasileiro** (Automóvel, Caminhão, Motocicleta…). | `VARCHAR` (categórica) | |
| `marca` | BR-Brasil: marca **e modelo**. BAT: só a marca. | `VARCHAR` | No BAT costuma vir como "MARCA/MODELO" mesmo assim — inspecionar e, se útil, separar no `/`. |
| `ano_fabricacao_veiculo` | Ano de fabricação (`aaaa`). | `SMALLINT` | Validar faixa (anos futuros, 0, valores absurdos). |

### 4.8 Pessoa envolvida

Presentes apenas nos conjuntos **por pessoa** (B e C).

| Variável | Descrição | Tipo sugerido | Observações |
|---|---|---|---|
| `tipo_envolvido` | Papel da pessoa no evento: Condutor, Passageiro, Pedestre, Testemunha, etc. | `VARCHAR` (categórica) | Testemunhas aparecem como "envolvidos" — filtrar conforme a análise. |
| `estado_fisico` | Condição da pessoa conforme a gravidade das lesões (Ileso, Lesões Leves, Lesões Graves, Óbito, Não Informado). | `VARCHAR` (categórica) | Fonte de verdade para as flags abaixo. |
| `idade` | Idade da pessoa. **`-1` = não foi possível coletar.** | `SMALLINT` | Converter `-1` em `NULL`. Validar outliers (> 110). |
| `sexo` | Sexo da pessoa. **"Inválido" = não foi possível coletar.** | `VARCHAR` | Converter "Inválido"/"Ignorado"/"Não Informado" em `NULL`. |
| `nacionalidade` | Nacionalidade. "Não Informado" = não coletado. | `VARCHAR` | **Somente BR-Brasil (2007–2016).** |
| `naturalidade` | Naturalidade. "Não Informado" = não coletado. | `VARCHAR` | **Somente BR-Brasil (2007–2016).** |
| `ilesos` | Flag binária: a pessoa foi classificada como ilesa. | `BOOLEAN` | **Somente BAT.** Mesmo nome da coluna de contagem do conjunto A, mas **semântica diferente** (0/1 por pessoa). |
| `feridos_leves` | Flag binária: ferido leve. | `BOOLEAN` | Idem. |
| `feridos_graves` | Flag binária: ferido grave. | `BOOLEAN` | Idem. |
| `mortos` | Flag binária: morto. | `BOOLEAN` | Idem. |

> Em cada linha por pessoa no BAT, no máximo uma das quatro flags deve ser 1 (todas 0 ⇒ estado ignorado). Bom teste de consistência contra `estado_fisico`.

### 4.9 Estrutura administrativa da PRF

Presentes apenas no **BAT (2017+)**. Formam uma hierarquia: **Regional → Delegacia → UOP**.

| Variável | Descrição | Tipo sugerido | Observações |
|---|---|---|---|
| `regional` | Superintendência regional da PRF em cuja circunscrição o acidente ocorreu. | `VARCHAR` (FK) | ⚠️ A UF da regional **nem sempre coincide** com a UF do acidente. Ex.: boa parte da circunscrição da SPRF-DF fica em Goiás (GO). |
| `delegacia` | Delegacia da PRF em cuja circunscrição o acidente ocorreu. | `VARCHAR` (FK) | Filha de `regional`. |
| `uop` | Unidade Operacional da PRF em cuja circunscrição o acidente ocorreu. | `VARCHAR` (FK) | Filha de `delegacia`. |

> Como a UF da regional pode divergir de `uf`, **não modele `regional` como filha de `uf`**. Trate `uf` como dimensão de localização e `regional → delegacia → uop` como dimensão administrativa independente.

---

## 5. Como os conjuntos se relacionam

```
                 ┌──────────────────────────────┐
                 │  A. Por ocorrência            │  1 linha = 1 acidente
                 │  PK: id                       │
                 └──────────────┬───────────────┘
                                │ 1 : N  (id)
                 ┌──────────────▼───────────────┐
                 │  B. Por pessoa                │  1 linha = 1 pessoa
                 │  PK: (id, pesid)              │
                 │  agrupa por id_veiculo        │
                 └──────────────┬───────────────┘
                                │ 1 : N  (id, pesid)
                 ┌──────────────▼───────────────┐
                 │  C. Por pessoa – completo     │  1 linha = pessoa × causa × tipo
                 │  chave: (id, pesid, causa,    │
                 │          ordem_tipo_acidente) │
                 └──────────────────────────────┘
```

- `B` filtrado por `causa_principal = 'Sim'` e `ordem_tipo_acidente = 1` a partir de `C` ≈ conjunto B.
- Agregar `B` por `id` deve reproduzir as contagens de `A` (`pessoas`, `mortos`, …) e `COUNT(DISTINCT id_veiculo)` ≈ `veiculos`. Diferenças indicam registros inconsistentes ou excluídos pelos filtros.

**Modelagem relacional sugerida (estrela/floco):**

- **Dimensões:** `dim_uf`, `dim_br`, `dim_municipio`, `dim_regional → dim_delegacia → dim_uop`, `dim_tempo` (data/hora/fase), `dim_condicoes` (meteorologia, pista, traçado, uso do solo).
- **Fatos:** `fato_acidente` (grão A), `fato_envolvido` (grão B, com dados de veículo e pessoa), `fato_acidente_causa` e `fato_acidente_evento` (a partir do conjunto C, normalizando causas e sequência de tipos).

---

## 6. Diferenças BR-Brasil × BAT

| Aspecto | BR-Brasil (2007–2016) | BAT (2017+) |
|---|---|---|
| Coordenadas (`latitude`, `longitude`) | Não existem | Existem |
| Estrutura PRF (`regional`, `delegacia`, `uop`) | Não existe | Existe |
| `causa_acidente` | Causa presumível | Causa principal (A/B) ou todas as causas (C) |
| `causa_principal`, `ordem_tipo_acidente` | Não existem | Só no conjunto C |
| `uso_solo` | "Urbano" / "Rural" | "Sim" (urbano) / "Não" (rural) |
| `tracado_via` | Reta, Curva ou Cruzamento | Descrição livre/múltipla |
| `marca` | Marca + modelo | Marca |
| Flags de estado físico por pessoa | Não existem | `ilesos`, `feridos_leves`, `feridos_graves`, `mortos` (0/1) |
| `nacionalidade`, `naturalidade` | Existem | Não existem |
| Conjunto "todas as causas e tipos" | Não existe | Existe |

**Implicação:** séries históricas 2007–2025 só são comparáveis nas variáveis comuns, e mesmo assim com harmonização de vocabulário (causas, tipos, uso do solo). Análises geoespaciais e de *hot zones* dependem de lat/long, logo ficam restritas a **2017+** (ou exigem geocodificação por BR + km para o período anterior).

---

## 7. Armadilhas e regras de tratamento (ETL)

1. **Encoding:** os CSVs da PRF alternam entre `latin-1`/`cp1252` e `utf-8` conforme o ano. Detectar por arquivo.
2. **Separador:** geralmente `;`. Decimal pode ser `,` (contrariando o dicionário) em `km`, `latitude` e `longitude`.
3. **Datas:** aceitar `dd/mm/aaaa` e `aaaa-mm-dd`.
4. **Nomes de colunas:** remover acentos, padronizar caixa e mapear variações (`horário` → `horario`, `condição_meteorologica`/`condicao_metereologica` → nome único).
5. **Mesmo nome, semântica diferente:** `mortos`, `feridos_leves`, `feridos_graves`, `ilesos` são **contagens** em A e **flags 0/1** em B/C. Nunca somar colunas de conjuntos diferentes sem saber o grão.
6. **Duplicidade proposital no conjunto C:** uma pessoa aparece várias vezes. Usar `DISTINCT` ou filtrar `causa_principal = 'Sim' AND ordem_tipo_acidente = 1`.
7. **Regional ≠ UF:** não derivar UF da regional nem o contrário.
8. **`uso_solo`:** converter para booleano `is_urbano` harmonizando os dois sistemas.
9. **`tracado_via` multivalorado (BAT):** separar por `;`.
10. **Coordenadas inválidas:** checar se lat/long caem dentro do Brasil (aprox. lat −34 a 6, lon −74 a −34) e se são coerentes com a `uf`.
11. **Campos redundantes:** `dia_semana` e `feridos` podem ser recalculados — use-os como verificação, não como fonte.

---

## 8. Valores sentinela e faltantes

| Variável | Valor que significa "não informado" | Tratamento |
|---|---|---|
| `idade` | `-1` | → `NULL` |
| `sexo` | `Inválido` (também aparecem `Ignorado`, `Não Informado`) | → `NULL` |
| `nacionalidade`, `naturalidade` | `Não Informado` | → `NULL` |
| `classificacao_acidente` | `Ignorado` | → `NULL` ou categoria própria (decidir por análise) |
| `estado_fisico` | `Não Informado` / `Ignorado` | → `NULL` |
| `condicao_metereologica` | `Ignorado` / `Ignorada` | → `NULL` |
| `sentido_via`, `tipo_pista`, `fase_dia` | `Não Informado` / `(null)` | → `NULL` |
| `br`, `km`, `latitude`, `longitude` | vazio / `NA` / `(null)` | → `NULL` |

---

*Fonte: PRF — Dicionários de Variáveis de Acidentes: "Dados desagregados por ocorrência" e "Dados desagregados por pessoa" (Brasília, set/2016; BR-Brasil 2007–2016 e BAT 2017+); "Dados desagregados por ocorrência", "Dados agregados por pessoa" e "Dados agregados por pessoa, com todas as causas e tipos de acidentes" (Brasília, set/2017; BAT 2017+). As observações de tratamento (seções 7 e 8, colunas "Tipo sugerido" e "Observações") são recomendações do projeto, não definições oficiais da PRF.*