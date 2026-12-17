"""Job cost model: `R` / `L` / margin snapshots, labour, `price_5x`, rounded tiers (D29, D30).

Three steps, in this order (a batch block runs when it exits, so the data
step sits between two blocks; spec §3.1 *Migrations* `0007`):

1. A batch block adds `printer_spare_parts_cost_snapshot`,
   `printer_useful_life_hours_snapshot`, `error_margin_percent_snapshot` and
   `labour_cost` (nullable, no `server_default`), the eight labour columns and
   `price_5x` (nullable), and widens `production_cost`, `supplies_cost`,
   `total_cost` and `price_2x`-`price_4x` to `BigInteger` (dropping the
   `server_default` `0004` left on `supplies_cost` / `total_cost`).
2. Plain SQL: `R = wear * 5000`, `L = 5000`, margin `0`, `labour_cost 0` on
   every job; on `OK` jobs every tier `((production_cost * k + supplies_cost
   + 99) / 100) * 100` for `k = 2..5` (integer division on non-negative
   integers, the same on SQLite and PostgreSQL; no `CEIL`, no float).
   `FAILED` jobs keep `NULL` tiers.
3. A second batch block makes the four columns of step 1 `NOT NULL` and drops
   `printer_wear_per_hour_snapshot`.

`production_cost`, `supplies_cost`, `total_cost`, the other snapshots, the
lines and `updated_at` do not change; `compute_job_costs()` on the migrated
snapshots gives the stored costs (E15).

On SQLite both blocks recreate `print_jobs`, so
`printlog.database.migrate()` runs this with `PRAGMA foreign_keys=OFF` (with
it on, the `DROP TABLE` would cascade-delete every line), and each block
keeps `sqlite_autoincrement` and restores the `sqlite_sequence` value, so the
id of a deleted job is never reused. Plain SQL only, no ORM models.

One-way: `downgrade()` raises `NotImplementedError`.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-17

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = '0007'
down_revision: str | Sequence[str] | None = '0006'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW_REQUIRED = (
    'printer_spare_parts_cost_snapshot',
    'printer_useful_life_hours_snapshot',
    'error_margin_percent_snapshot',
)
_WIDENED_REQUIRED = ('production_cost', 'supplies_cost', 'total_cost')
_WIDENED_TIERS = ('price_2x', 'price_3x', 'price_4x')
_LABOUR = (
    ('design_mode', sa.String(length=10)),
    ('design_amount', sa.Integer()),
    ('design_rate', sa.Integer()),
    ('design_minutes', sa.Integer()),
    ('postprocess_mode', sa.String(length=10)),
    ('postprocess_amount', sa.Integer()),
    ('postprocess_rate', sa.Integer()),
    ('postprocess_minutes', sa.Integer()),
)


def _read_sequence(bind) -> int | None:
    if bind.dialect.name != "sqlite":
        return None
    return bind.execute(
        sa.text("SELECT seq FROM sqlite_sequence WHERE name = 'print_jobs'")
    ).scalar()


def _restore_sequence(bind, sequence: int | None) -> None:
    """Recreating `print_jobs` resets its AUTOINCREMENT counter to the highest id
    left; put the old one back so the id of a deleted job is never reused."""
    if sequence is None:
        return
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


def upgrade() -> None:
    bind = op.get_bind()
    sequence = _read_sequence(bind)

    # Step 1: new columns (nullable) and the wide money columns.
    with op.batch_alter_table(
        'print_jobs', table_kwargs={"sqlite_autoincrement": True}
    ) as batch_op:
        for name in _NEW_REQUIRED:
            batch_op.add_column(sa.Column(name, sa.Integer(), nullable=True))
        for name, column_type in _LABOUR:
            batch_op.add_column(sa.Column(name, column_type, nullable=True))
        batch_op.add_column(sa.Column('labour_cost', sa.BigInteger(), nullable=True))
        batch_op.add_column(sa.Column('price_5x', sa.BigInteger(), nullable=True))
        for name in _WIDENED_REQUIRED:
            batch_op.alter_column(
                name, existing_type=sa.Integer(), type_=sa.BigInteger(),
                existing_nullable=False, server_default=None,
            )
        for name in _WIDENED_TIERS:
            batch_op.alter_column(
                name, existing_type=sa.Integer(), type_=sa.BigInteger(),
                existing_nullable=True,
            )
    _restore_sequence(bind, sequence)

    # Step 2: the data. `labour_cost` is 0 here, so the tiers leave it out.
    op.execute(
        "UPDATE print_jobs SET "
        "printer_spare_parts_cost_snapshot = printer_wear_per_hour_snapshot * 5000, "
        "printer_useful_life_hours_snapshot = 5000, "
        "error_margin_percent_snapshot = 0, "
        "labour_cost = 0"
    )
    op.execute(
        "UPDATE print_jobs SET "
        "price_2x = ((production_cost * 2 + supplies_cost + 99) / 100) * 100, "
        "price_3x = ((production_cost * 3 + supplies_cost + 99) / 100) * 100, "
        "price_4x = ((production_cost * 4 + supplies_cost + 99) / 100) * 100, "
        "price_5x = ((production_cost * 5 + supplies_cost + 99) / 100) * 100 "
        "WHERE status = 'OK'"
    )

    # Step 3: required columns and the old wear snapshot gone.
    with op.batch_alter_table(
        'print_jobs', table_kwargs={"sqlite_autoincrement": True}
    ) as batch_op:
        for name in _NEW_REQUIRED:
            batch_op.alter_column(name, existing_type=sa.Integer(), nullable=False)
        batch_op.alter_column('labour_cost', existing_type=sa.BigInteger(), nullable=False)
        batch_op.drop_column('printer_wear_per_hour_snapshot')
    _restore_sequence(bind, sequence)


def downgrade() -> None:
    raise NotImplementedError("0007 is one-way: copy the database file before updating")
