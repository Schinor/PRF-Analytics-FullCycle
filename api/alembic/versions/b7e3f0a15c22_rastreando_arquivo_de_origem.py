"""Rastreando arquivo de origem das cargas (hash + arquivo_id)

Revision ID: b7e3f0a15c22
Revises: a41c7d9e2b10
Create Date: 2026-09-21 21:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b7e3f0a15c22'
down_revision: Union[str, Sequence[str], None] = 'a41c7d9e2b10'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('Arquivo_Carregado', sa.Column('hash_arquivo', sa.String(length=64), nullable=True))
    op.add_column('Acidentes_Registrados', sa.Column('arquivo_id', sa.Integer(), nullable=True))
    op.create_index(op.f('ix_Acidentes_Registrados_arquivo_id'), 'Acidentes_Registrados', ['arquivo_id'], unique=False)
    op.create_foreign_key(
        'fk_acidentes_arquivo_carregado', 'Acidentes_Registrados', 'Arquivo_Carregado',
        ['arquivo_id'], ['id'], ondelete='CASCADE',
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint('fk_acidentes_arquivo_carregado', 'Acidentes_Registrados', type_='foreignkey')
    op.drop_index(op.f('ix_Acidentes_Registrados_arquivo_id'), table_name='Acidentes_Registrados')
    op.drop_column('Acidentes_Registrados', 'arquivo_id')
    op.drop_column('Arquivo_Carregado', 'hash_arquivo')
