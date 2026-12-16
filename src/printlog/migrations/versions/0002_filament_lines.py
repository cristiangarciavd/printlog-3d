"""Filament lines: `print_job_filaments`, one line per existing job (decision D26).

Creates `print_job_filaments`, copies one line per job at `position 0` (its
`filament_id`, `grams_used`, label and price snapshots unchanged; material,
color and brand from the filament's **current** catalog row, because the
first schema has no separate snapshot for them), then drops the four
`print_jobs` columns. Costs, tiers and `updated_at` do not change.

On SQLite, dropping the columns recreates `print_jobs` (batch mode), so
`printlog.database.migrate()` runs this with `PRAGMA foreign_keys=OFF`; with
it on, the `DROP TABLE` would cascade-delete every new line (spec §3.1
*Foreign keys during migrations*). Plain SQL only, no ORM models.

One-way: `downgrade()` raises `NotImplementedError`.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-16

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = '0002'
down_revision: str | Sequence[str] | None = '0001'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('print_job_filaments',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('print_job_id', sa.Integer(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('filament_id', sa.Integer(), nullable=False),
    sa.Column('grams_used', sa.Numeric(precision=10, scale=1), nullable=False),
    sa.Column('filament_label_snapshot', sa.String(length=210), nullable=False),
    sa.Column('filament_material_snapshot', sa.String(length=50), nullable=False),
    sa.Column('filament_color_snapshot', sa.String(length=50), nullable=False),
    sa.Column('filament_brand_snapshot', sa.String(length=100), nullable=False),
    sa.Column('filament_price_kg_snapshot', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['filament_id'], ['filaments.id'], ),
    sa.ForeignKeyConstraint(['print_job_id'], ['print_jobs.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('print_job_id', 'filament_id', name='uq_print_job_filaments_job_filament'),
    sa.UniqueConstraint('print_job_id', 'position', name='uq_print_job_filaments_job_position')
    )
    op.execute(
        "INSERT INTO print_job_filaments ("
        "print_job_id, position, filament_id, grams_used, filament_label_snapshot, "
        "filament_material_snapshot, filament_color_snapshot, filament_brand_snapshot, "
        "filament_price_kg_snapshot) "
        "SELECT j.id, 0, j.filament_id, j.grams_used, j.filament_label_snapshot, "
        "f.material, f.color, f.brand, j.filament_price_kg_snapshot "
        "FROM print_jobs j JOIN filaments f ON f.id = j.filament_id"
    )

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
        batch_op.drop_column('filament_price_kg_snapshot')
        batch_op.drop_column('filament_label_snapshot')
        batch_op.drop_column('grams_used')
        batch_op.drop_column('filament_id')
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
    raise NotImplementedError("0002 is one-way: copy the database file before updating")
