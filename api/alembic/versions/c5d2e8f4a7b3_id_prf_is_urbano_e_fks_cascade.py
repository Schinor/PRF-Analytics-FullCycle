"""Reintegrando id da PRF, harmonizando uso_solo e FKs administrativas com ON UPDATE CASCADE

Revision ID: c5d2e8f4a7b3
Revises: b7e3f0a15c22
Create Date: 2026-10-04 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c5d2e8f4a7b3'
down_revision: Union[str, Sequence[str], None] = 'b7e3f0a15c22'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (tabela referenciada, coluna) das FKs administrativas criadas na migration inicial
FKS_ADMINISTRATIVAS = [("Regional", "regional_id"), ("Delegacia", "delegacia_id"), ("UOP", "uop_id")]


def _recriar_fks(onupdate: str) -> None:
    for tabela, coluna in FKS_ADMINISTRATIVAS:
        nome = f"Acidentes_Registrados_{coluna}_fkey"
        op.drop_constraint(nome, 'Acidentes_Registrados', type_='foreignkey')
        op.create_foreign_key(
            nome, 'Acidentes_Registrados', tabela, [coluna], ['id'],
            onupdate=onupdate, ondelete='SET NULL',
        )


def upgrade() -> None:
    """Upgrade schema."""
    # NOT NULL sem default: a tabela ainda está vazia (nenhuma carga feita)
    op.add_column('Acidentes_Registrados', sa.Column('id_prf', sa.BigInteger(), nullable=False))
    op.add_column('Acidentes_Registrados', sa.Column('sistema_origem', sa.String(length=10), nullable=False))
    op.add_column('Acidentes_Registrados', sa.Column('is_urbano', sa.Boolean(), nullable=True))
    # BR-Brasil e BAT reutilizam ids: a unicidade é por sistema
    op.create_unique_constraint(
        'uq_acidentes_sistema_id_prf', 'Acidentes_Registrados', ['sistema_origem', 'id_prf']
    )
    _recriar_fks(onupdate='CASCADE')


def downgrade() -> None:
    """Downgrade schema."""
    _recriar_fks(onupdate='SET NULL')
    op.drop_constraint('uq_acidentes_sistema_id_prf', 'Acidentes_Registrados', type_='unique')
    op.drop_column('Acidentes_Registrados', 'is_urbano')
    op.drop_column('Acidentes_Registrados', 'sistema_origem')
    op.drop_column('Acidentes_Registrados', 'id_prf')
