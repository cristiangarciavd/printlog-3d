"""Cost variables: the `cost_variables` table (decision D30).

Creates `cost_variables` empty; the one row is seeded at startup by
`ensure_variables()` (bootstrap step 6b, spec §3.1 `cost_variables`). Plain
SQL only, no ORM models.

`downgrade()` drops the table.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-17

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = '0005'
down_revision: str | Sequence[str] | None = '0004'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('cost_variables',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('kwh_cost', sa.Integer(), nullable=False),
    sa.Column('error_margin_percent', sa.Integer(), nullable=False),
    sa.Column('labour_rate_per_hour', sa.Integer(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )


def downgrade() -> None:
    op.drop_table('cost_variables')
