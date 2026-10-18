"""Adicionando colunas *_grupo padronizadas e origem_coordenada

Revision ID: a41c7d9e2b10
Revises: 303bf7dc75eb
Create Date: 2026-09-21 21:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a41c7d9e2b10'
down_revision: Union[str, Sequence[str], None] = '303bf7dc75eb'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # origem_coordenada já existia no models.py mas nenhuma migration a criava
    op.add_column('Acidentes_Registrados', sa.Column('origem_coordenada', sa.String(length=20), nullable=True))
    op.add_column('Acidentes_Registrados', sa.Column('causa_acidente_grupo', sa.String(length=60), nullable=True))
    op.add_column('Acidentes_Registrados', sa.Column('tipo_acidente_grupo', sa.String(length=60), nullable=True))
    op.add_column('Acidentes_Registrados', sa.Column('tracado_via_grupo', sa.String(length=30), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('Acidentes_Registrados', 'tracado_via_grupo')
    op.drop_column('Acidentes_Registrados', 'tipo_acidente_grupo')
    op.drop_column('Acidentes_Registrados', 'causa_acidente_grupo')
    op.drop_column('Acidentes_Registrados', 'origem_coordenada')
