"""Job list search and indexes: `print_jobs.part_name_key` and four indexes (D31).

Upgrade, in this order (spec §3.1 *Migrations* `0008`):

1. A batch block adds `part_name_key` (`Text`, nullable).
2. Python over `SELECT id, part_name`, in batches: `part_name_key =
   _sort_key(part_name)`, a copy of `printlog.services.sorting.sort_key()`
   frozen here (a migration never imports app code that may change later).
3. A second batch block makes it `NOT NULL` (no `server_default`) and creates
   `ix_print_jobs_printed_at_id`, `ix_print_jobs_total_cost`,
   `ix_print_jobs_part_name_key` and `ix_print_jobs_printer_id`.

`updated_at` and every other column do not change. `downgrade()` drops the
four indexes and the column (it is derived, so no data is lost).

On SQLite every batch block recreates `print_jobs`, so both directions run
with `PRAGMA foreign_keys=OFF` (`printlog.database.migrate()` and `env.py`;
with it on, the `DROP TABLE` would cascade-delete every line), and each block
keeps `sqlite_autoincrement` and restores the `sqlite_sequence` value, so the
id of a deleted job is never reused. Plain SQL only, no ORM models.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-21

"""
import unicodedata
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = '0008'
down_revision: str | Sequence[str] | None = '0007'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_BATCH = 500
_INDEXES = (
    ('ix_print_jobs_printed_at_id', ['printed_at', 'id']),
    ('ix_print_jobs_total_cost', ['total_cost']),
    ('ix_print_jobs_part_name_key', ['part_name_key']),
    ('ix_print_jobs_printer_id', ['printer_id']),
)


def _sort_key(s: str) -> str:
    """Frozen copy of `sort_key()` at `0008`: NFKD, combining marks removed, `casefold()`."""
    decomposed = unicodedata.normalize("NFKD", s)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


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


def _fill_keys(bind) -> None:
    last_id = 0
    while True:
        rows = bind.execute(
            sa.text(
                "SELECT id, part_name FROM print_jobs WHERE id > :last ORDER BY id LIMIT :n"
            ),
            {"last": last_id, "n": _BATCH},
        ).fetchall()
        if not rows:
            return
        bind.execute(
            sa.text("UPDATE print_jobs SET part_name_key = :key WHERE id = :id"),
            [{"id": row_id, "key": _sort_key(name)} for row_id, name in rows],
        )
        last_id = rows[-1][0]


def upgrade() -> None:
    bind = op.get_bind()
    sequence = _read_sequence(bind)

    with op.batch_alter_table(
        'print_jobs', table_kwargs={"sqlite_autoincrement": True}
    ) as batch_op:
        batch_op.add_column(sa.Column('part_name_key', sa.Text(), nullable=True))
    _restore_sequence(bind, sequence)

    _fill_keys(bind)

    with op.batch_alter_table(
        'print_jobs', table_kwargs={"sqlite_autoincrement": True}
    ) as batch_op:
        batch_op.alter_column('part_name_key', existing_type=sa.Text(), nullable=False)
        for name, columns in _INDEXES:
            batch_op.create_index(name, columns)
    _restore_sequence(bind, sequence)


def downgrade() -> None:
    bind = op.get_bind()
    sequence = _read_sequence(bind)
    with op.batch_alter_table(
        'print_jobs', table_kwargs={"sqlite_autoincrement": True}
    ) as batch_op:
        for name, _columns in reversed(_INDEXES):
            batch_op.drop_index(name)
        batch_op.drop_column('part_name_key')
    _restore_sequence(bind, sequence)
