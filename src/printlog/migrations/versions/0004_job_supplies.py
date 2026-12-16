"""Job supply lines: `print_job_supplies`, `supplies_cost` and `total_cost` (decision D27).

Creates `print_job_supplies`, adds `print_jobs.supplies_cost` and
`print_jobs.total_cost` nullable with `server_default="0"`, sets
`total_cost = production_cost` on every existing job, then makes both
columns `NOT NULL`. Tiers and `updated_at` do not change (an existing job has
no supply line, so `supplies_cost` is `0`).

On SQLite, `NOT NULL` recreates `print_jobs` (batch mode), so
`printlog.database.migrate()` runs this with `PRAGMA foreign_keys=OFF`; with
it on, the `DROP TABLE` would cascade-delete every filament line (spec §3.1
*Foreign keys during migrations*). Plain SQL only, no ORM models.

One-way: `downgrade()` raises `NotImplementedError`.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-16

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = '0004'
down_revision: str | Sequence[str] | None = '0003'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('print_job_supplies',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('print_job_id', sa.Integer(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('supply_id', sa.Integer(), nullable=True),
    sa.Column('name_snapshot', sa.String(length=100), nullable=False),
    sa.Column('quantity', sa.Integer(), nullable=False),
    sa.Column('unit_cost_snapshot', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['print_job_id'], ['print_jobs.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['supply_id'], ['supplies.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('print_job_id', 'position', name='uq_print_job_supplies_job_position')
    )
    # `ALTER TABLE ... ADD COLUMN`: no recreate yet.
    op.add_column(
        'print_jobs', sa.Column('supplies_cost', sa.Integer(), nullable=True, server_default='0')
    )
    op.add_column(
        'print_jobs', sa.Column('total_cost', sa.Integer(), nullable=True, server_default='0')
    )
    op.execute("UPDATE print_jobs SET supplies_cost = 0, total_cost = production_cost")

    bind = op.get_bind()
    sqlite = bind.dialect.name == "sqlite"
    # Recreating `print_jobs` resets its AUTOINCREMENT counter to the highest
    # id left; keep the old one so the id of a deleted job is never reused.
    sequence = None
    if sqlite:
        sequence = bind.execute(
            sa.text("SELECT seq FROM sqlite_sequence WHERE name = 'print_jobs'")
        ).scalar()
    with op.batch_alter_table(
        'print_jobs', table_kwargs={"sqlite_autoincrement": True}
    ) as batch_op:
        batch_op.alter_column(
            'supplies_cost', existing_type=sa.Integer(), nullable=False,
            existing_server_default='0',
        )
        batch_op.alter_column(
            'total_cost', existing_type=sa.Integer(), nullable=False,
            existing_server_default='0',
        )
    if sqlite and sequence is not None:
        bind.execute(
            sa.text("UPDATE sqlite_sequence SET seq = :seq WHERE name = 'print_jobs' AND seq < :seq"),
            {"seq": sequence},
        )
        bind.execute(
            sa.text(
                "INSERT INTO sqlite_sequence (name, seq) SELECT 'print_jobs', :seq "
                "WHERE NOT EXISTS (SELECT 1 FROM sqlite_sequence WHERE name = 'print_jobs')"
            ),
            {"seq": sequence},
        )


def downgrade() -> None:
    raise NotImplementedError("0004 is one-way: copy the database file before updating")
