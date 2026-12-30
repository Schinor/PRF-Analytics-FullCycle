# Sobre o projeto

Este projeto é uma base para testes e fixação de aprendizado/estudo de alguns bootcamps que participei. Ele foi pensado para rodar todo o ciclo de uma ETL até a sua disponibilização/consumo, seja para modelos de aprendizado ou para análises de dados. A principio o projeto surgiu como base para escrita de um artigo cientifico sobre acidentes de transito no Brasil, mas acabou que não foi para frente, depois do fracasso do artigo decidi seguir ocmo uma base de fixação de conhecimento. Por fim, o projeto também segue alguns padrões cientificos em algumas decisões, como ele seria utilizado para gerar uma rtigfo pópsterioremente, cerneei todas minhas decisões em pautas justificaveis e que pudessem ser defendidas, sem achismos ou pressupostos.

Estrutura do projeto:

    prf-analytics-fullcycle/
    ├── .github/workflows/   # (CI/CD) Automação via GitHub Actions
    ├── data/                # (Local) Onde os CSVs brutos e processados ficam temporariamente
    ├── docker/              # Arquivos de configuração de containers (MySQL, Airflow/Prefect)
    ├── etl/                 # O Coração do projeto
    │   ├── extract.py       # Crawler que baixa o CSV
    │   ├── transform.py     # Limpeza com Pandas
    │   └── load.py          # Salva no Banco de Dados
    ├── api/                 # Backend (FastAPI)
    ├── dashboard/           # Frontend (Angular ou Streamlit)
    ├── requirements.txt     # Dependências
    ├── docker-compose.yml   # Sobe o banco e a API com um comando
    └── README.md            # Documentação

## Como executar

Todos os comandos partem da **raiz do projeto**, com o `.venv` ativo.

```bash
cp .env.example .env                 # e preencha DATABASE_URL (BASE_PATH é opcional)
pip install -r requirements.txt
playwright install chromium          # só para o extract
docker compose up -d                 # Postgres (:5432) e PgAdmin (:5050)
(cd api && alembic upgrade head)     # cria as tabelas

python -m etl.extract                # baixa os CSVs brutos em data/raw (o ano corrente é sempre atualizado)
python -m etl.transform              # limpa/padroniza e grava em data/processed
python -m etl.load                   # carrega no Postgres (recarrega arquivos que mudaram)
python -m etl.enrich validar         # mede o erro da imputação de coordenadas (não grava)
python -m etl.enrich simular         # mostra o que seria imputado (não grava)
python -m etl.enrich aplicar --confirmar   # imputa; repita se recarregar algum arquivo

(cd api && uvicorn main:app --reload)   # API em http://localhost:8000
(cd dashboard && npm install && npm start)
```

Os módulos do ETL usam `python -m etl.<nome>` (e não `python etl/<nome>.py`) para que
`etl` e `api` sejam encontrados como pacotes.

### Padronização dos dados (`etl/padronizacao.py`)

Os arquivos da PRF mudaram de taxonomia em 2017. As colunas originais (`causa_acidente`,
`tipo_acidente`, `tracado_via`) mantêm o detalhe, com a grafia unificada; as colunas
`causa_acidente_grupo`, `tipo_acidente_grupo` e `tracado_via_grupo` são comparáveis entre
todos os anos. `uso_solo` não é padronizado (`Rural/Urbano` até 2016, `Não/Sim` depois), pois
a equivalência ainda não foi confirmada.
