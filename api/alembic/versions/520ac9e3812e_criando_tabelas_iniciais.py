"""Criando tabelas iniciais

Revision ID: 520ac9e3812e
Revises: 
Create Date: 2026-08-05 21:38:49.132132

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '520ac9e3812e'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # A migration original foi gerada vazia (as tabelas foram criadas fora do Alembic),
    # o que impedia `alembic upgrade head` em banco novo. Aqui fica o schema original;
    # as migrations seguintes ajustam tamanhos e adicionam colunas.
    op.create_table('UF',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('sigla', sa.String(length=2), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('sigla'),
    )
    op.create_table('BR',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('numero', sa.String(length=10), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('numero'),
    )
    op.create_table('Regional',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('sigla', sa.String(length=20), nullable=False),
        sa.Column('nome', sa.String(length=100), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('sigla'),
    )
    op.create_table('Delegacia',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('sigla', sa.String(length=20), nullable=False),
        sa.Column('nome', sa.String(length=100), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('sigla'),
    )
    op.create_table('UOP',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('sigla', sa.String(length=30), nullable=False),
        sa.Column('nome', sa.String(length=100), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('sigla'),
    )
    op.create_table('Arquivo_Carregado',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('nome_arquivo', sa.String(length=255), nullable=False),
        sa.Column('carregado_em', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('nome_arquivo'),
    )
    op.create_table('Acidentes_Registrados',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('data_inversa', sa.Date(), nullable=True),
        sa.Column('dia_semana', sa.String(length=15), nullable=True),
        sa.Column('horario', sa.Time(), nullable=True),
        sa.Column('uf_id', sa.Integer(), nullable=False),
        sa.Column('br_id', sa.Integer(), nullable=False),
        sa.Column('km', sa.Numeric(precision=8, scale=2), nullable=True),
        sa.Column('municipio', sa.String(length=100), nullable=True),
        sa.Column('latitude', sa.Numeric(precision=10, scale=6), nullable=True),
        sa.Column('longitude', sa.Numeric(precision=10, scale=6), nullable=True),
        sa.Column('causa_acidente', sa.Text(), nullable=True),
        sa.Column('tipo_acidente', sa.String(length=60), nullable=True),
        sa.Column('classificacao_acidente', sa.String(length=30), nullable=True),
        sa.Column('fase_dia', sa.String(length=30), nullable=True),
        sa.Column('sentido_via', sa.String(length=15), nullable=True),
        sa.Column('condicao_metereologica', sa.String(length=60), nullable=True),
        sa.Column('tipo_pista', sa.String(length=60), nullable=True),
        sa.Column('tracado_via', sa.String(length=60), nullable=True),
        sa.Column('uso_solo', sa.String(length=30), nullable=True),
        sa.Column('pessoas', sa.Integer(), nullable=True),
        sa.Column('mortos', sa.Integer(), nullable=True),
        sa.Column('feridos_leves', sa.Integer(), nullable=True),
        sa.Column('feridos_graves', sa.Integer(), nullable=True),
        sa.Column('ilesos', sa.Integer(), nullable=True),
        sa.Column('ignorados', sa.Integer(), nullable=True),
        sa.Column('feridos', sa.Integer(), nullable=True),
        sa.Column('veiculos', sa.Integer(), nullable=True),
        sa.Column('regional_id', sa.Integer(), nullable=True),
        sa.Column('delegacia_id', sa.Integer(), nullable=True),
        sa.Column('uop_id', sa.Integer(), nullable=True),
        sa.Column('is_fimdesemana', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['uf_id'], ['UF.id'], onupdate='CASCADE', ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['br_id'], ['BR.id'], onupdate='CASCADE', ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['regional_id'], ['Regional.id'], onupdate='SET NULL', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['delegacia_id'], ['Delegacia.id'], onupdate='SET NULL', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['uop_id'], ['UOP.id'], onupdate='SET NULL', ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table('Acidentes_Registrados')
    op.drop_table('Arquivo_Carregado')
    op.drop_table('UOP')
    op.drop_table('Delegacia')
    op.drop_table('Regional')
    op.drop_table('BR')
    op.drop_table('UF')
