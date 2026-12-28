"""Método de imputação de coordenadas e dados da PRF (substitui origem_coordenada)

Revision ID: d8f1b6a93e04
Revises: c5d2e8f4a7b3
Create Date: 2026-12-28 17:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd8f1b6a93e04'
down_revision: Union[str, Sequence[str], None] = 'c5d2e8f4a7b3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABELA = 'Acidentes_Registrados'


def upgrade() -> None:
    """Upgrade schema."""
    # origem_coordenada nunca foi preenchida pela carga; se houver valor, interrompe
    op.execute(f"""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM "{TABELA}" WHERE origem_coordenada IS NOT NULL) THEN
                RAISE EXCEPTION 'origem_coordenada tem valores: migre-os antes de remover a coluna';
            END IF;
        END $$""")
    op.drop_column(TABELA, 'origem_coordenada')
    op.add_column(TABELA, sa.Column('metodo_coordenada', sa.String(length=30), nullable=True))
    op.add_column(TABELA, sa.Column('metodo_dados_prf', sa.String(length=30), nullable=True))
    op.add_column(TABELA, sa.Column('is_coordenada_imputada', sa.Boolean(),
                                    sa.Computed('metodo_coordenada IS NOT NULL', persisted=True)))
    op.add_column(TABELA, sa.Column('is_dados_prf_imputados', sa.Boolean(),
                                    sa.Computed('metodo_dados_prf IS NOT NULL', persisted=True)))


def downgrade() -> None:
    """Downgrade schema."""
    for coluna in ('is_dados_prf_imputados', 'is_coordenada_imputada', 'metodo_dados_prf', 'metodo_coordenada'):
        op.drop_column(TABELA, coluna)
    op.add_column(TABELA, sa.Column('origem_coordenada', sa.String(length=20), nullable=True))
