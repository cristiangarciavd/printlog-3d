"""Printer spare parts and useful life: `R` and `L` replace the wear per hour (decision D30).

Adds `printers.spare_parts_cost` and `printers.useful_life_hours` nullable,
sets `spare_parts_cost = wear_cost_per_hour * 5000` and
`useful_life_hours = 5000` on every printer (so `R / L` equals the old wear
exactly and no price changes), makes both `NOT NULL`, then drops
`wear_cost_per_hour`. No `server_default` is left.

On SQLite the batch block recreates `printers`, which `print_jobs.printer_id`
references, so `printlog.database.migrate()` runs this with
`PRAGMA foreign_keys=OFF` (spec §3.1 *Foreign keys during migrations*).
Plain SQL only, no ORM models.

One-way: `downgrade()` raises `NotImplementedError`.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-17

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = '0006'
down_revision: str | Sequence[str] | None = '0005'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # `ALTER TABLE ... ADD COLUMN`: no recreate yet.
    op.add_column('printers', sa.Column('spare_parts_cost', sa.Integer(), nullable=True))
    op.add_column('printers', sa.Column('useful_life_hours', sa.Integer(), nullable=True))
    op.execute(
        "UPDATE printers SET spare_parts_cost = wear_cost_per_hour * 5000, "
        "useful_life_hours = 5000"
    )
    with op.batch_alter_table('printers') as batch_op:
        batch_op.alter_column('spare_parts_cost', existing_type=sa.Integer(), nullable=False)
        batch_op.alter_column('useful_life_hours', existing_type=sa.Integer(), nullable=False)
        batch_op.drop_column('wear_cost_per_hour')


def downgrade() -> None:
    raise NotImplementedError("0006 is one-way: copy the database file before updating")
