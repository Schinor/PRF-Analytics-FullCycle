from typing import Optional
from datetime import date, time, datetime
from sqlalchemy.orm import Mapped, mapped_column, DeclarativeBase
from sqlalchemy import (
    String, Text, Integer, BigInteger, Numeric, Date, Time, DateTime, Boolean, ForeignKey,
    UniqueConstraint, func, Computed
)


class Base(DeclarativeBase):
    pass


class UF(Base):
    __tablename__ = "UF"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sigla: Mapped[str] = mapped_column(String(2), nullable=False, unique=True)


class BR(Base):
    __tablename__ = "BR"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    numero: Mapped[str] = mapped_column(String(10), nullable=False, unique=True)


class Regional(Base):
    __tablename__ = "Regional"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sigla: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    # Optional: nao aceita NOT NULL porque o script de carga nunca preenche "nome"
    nome: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)


class Delegacia(Base):
    __tablename__ = "Delegacia"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sigla: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    nome: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)


class UOP(Base):
    __tablename__ = "UOP"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sigla: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    nome: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)


class Arquivo_Carregado(Base):
    __tablename__ = "Arquivo_Carregado"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nome_arquivo: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    carregado_em: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=func.now())
    # SHA-256 do conteúdo: permite detectar que o arquivo do mesmo nome mudou (ex.: ano corrente)
    hash_arquivo: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

# Valores que serão preenchidos nas variáveis novas: 
# metodo_coordenada	interp_uf_br_km, interp_sem_municipio, mediana_uf_br_municipio ou NULL
# metodo_dados_prf	trecho_uf_br_km ou NULL
# Isso é para manter a padronização até na analise posterior.

class Acidentes_Registrados(Base):
    __tablename__ = "Acidentes_Registrados"
    # BR-Brasil (<= 2016) e BAT (>= 2017) reutilizam a mesma faixa de ids:
    # o id da PRF só é único dentro do sistema de origem.
    __table_args__ = (
        UniqueConstraint("sistema_origem", "id_prf", name="uq_acidentes_sistema_id_prf"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # Id do acidente na PRF: chave de junção com os conjuntos por pessoa
    id_prf: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sistema_origem: Mapped[str] = mapped_column(String(10), nullable=False)  # "BR-Brasil" | "BAT"
    data_inversa: Mapped[Optional[date]] = mapped_column(Date)
    dia_semana: Mapped[Optional[str]] = mapped_column(String(15))
    horario: Mapped[Optional[time]] = mapped_column(Time)

    uf_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("UF.id", onupdate="CASCADE", ondelete="RESTRICT"), nullable=False
    )
    br_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("BR.id", onupdate="CASCADE", ondelete="RESTRICT"), nullable=False
    )

    km: Mapped[Optional[float]] = mapped_column(Numeric(8, 2))
    municipio: Mapped[Optional[str]] = mapped_column(String(100))
    latitude: Mapped[Optional[float]] = mapped_column(Numeric(10, 6))
    longitude: Mapped[Optional[float]] = mapped_column(Numeric(10, 6))
    causa_acidente: Mapped[Optional[str]] = mapped_column(Text)
    tipo_acidente: Mapped[Optional[str]] = mapped_column(String(100))
    classificacao_acidente: Mapped[Optional[str]] = mapped_column(String(30))
    fase_dia: Mapped[Optional[str]] = mapped_column(String(30))
    sentido_via: Mapped[Optional[str]] = mapped_column(String(15))
    condicao_metereologica: Mapped[Optional[str]] = mapped_column(String(120))
    tipo_pista: Mapped[Optional[str]] = mapped_column(String(120))
    tracado_via: Mapped[Optional[str]] = mapped_column(String(120))
    uso_solo: Mapped[Optional[str]] = mapped_column(String(30))
    # uso_solo harmonizado: "Urbano"/"Sim" -> True, "Rural"/"Não" -> False
    is_urbano: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    pessoas: Mapped[Optional[int]] = mapped_column(Integer)
    mortos: Mapped[Optional[int]] = mapped_column(Integer)
    feridos_leves: Mapped[Optional[int]] = mapped_column(Integer)
    feridos_graves: Mapped[Optional[int]] = mapped_column(Integer)
    ilesos: Mapped[Optional[int]] = mapped_column(Integer)
    ignorados: Mapped[Optional[int]] = mapped_column(Integer)
    feridos: Mapped[Optional[int]] = mapped_column(Integer)
    veiculos: Mapped[Optional[int]] = mapped_column(Integer)
    metodo_coordenada: Mapped[Optional[str]] = mapped_column(String(30))
    metodo_dados_prf: Mapped[Optional[str]] = mapped_column(String(30))

    is_coordenada_imputada: Mapped[bool] = mapped_column(
        Boolean, Computed("metodo_coordenada IS NOT NULL", persisted=True)
    )
    is_dados_prf_imputados: Mapped[bool] = mapped_column(
        Boolean, Computed("metodo_dados_prf IS NOT NULL", persisted=True)
    )
    # Arquivo de origem: apagar o registro em Arquivo_Carregado remove a carga inteira
    arquivo_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("Arquivo_Carregado.id", ondelete="CASCADE"), nullable=True, index=True
    )

    # Categorias comparáveis entre os esquemas <= 2016 e >= 2017 (ver etl/padronizacao.py).
    # As colunas originais (causa_acidente, tipo_acidente, tracado_via) mantêm o detalhe.
    causa_acidente_grupo: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    tipo_acidente_grupo: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    tracado_via_grupo: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)

    regional_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("Regional.id", onupdate="CASCADE", ondelete="SET NULL")
    )
    delegacia_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("Delegacia.id", onupdate="CASCADE", ondelete="SET NULL")
    )
    uop_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("UOP.id", onupdate="CASCADE", ondelete="SET NULL")
    )

    is_fimdesemana: Mapped[bool] = mapped_column(Boolean, nullable=False)
