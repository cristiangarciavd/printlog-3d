"""Supplies catalog: the `supplies` table (spec §3.1 *Migrations*, decision D27).

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-16

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from printlog.models.types import UTCDateTime

# revision identifiers, used by Alembic.
revision: str = '0003'
# TODO(#92): `0002` does not exist on main yet; re-point to "0002" once #92 merges.
down_revision: str | Sequence[str] | None = '0001'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('supplies',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('unit_cost', sa.Integer(), nullable=False),
    sa.Column('is_active', sa.Boolean(), nullable=False),
    sa.Column('created_at', UTCDateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )


def downgrade() -> None:
    op.drop_table('supplies')
