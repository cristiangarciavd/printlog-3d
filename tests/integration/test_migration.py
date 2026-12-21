"""The migration chain matches the models (§7 *Migration Test*, §3.1 *Migrations*).

AC-DB-01, AC-DB-02, AC-DB-10, AC-DB-11, AC-DB-12, AC-DB-16, AC-DB-17 and AC-DB-20. The only tests that use Alembic.
They run on a temporary SQLite file, never in memory, and reset the engine so
the file is not left locked on Windows.
"""

import importlib.util
import sqlite3
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from printlog import config, database
from printlog.models import Base, Printer, PrintJob
from printlog.services.pricing import CostVariables, JobState, compute_job_costs

VERSIONS = Path(database.__file__).resolve().parent / "migrations" / "versions"
# The revision chain, oldest first (spec §3.1 *Migrations*).
CHAIN = ["0001", "0002", "0003", "0004", "0005", "0006", "0007", "0008"]
HEAD = CHAIN[-1]
TABLES = {
    "alembic_version",
    "users",
    "printers",
    "filaments",
    "print_jobs",
    "print_job_filaments",
    "supplies",
    "print_job_supplies",
    "cost_variables",
}


@pytest.fixture
def db_url(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'migrated.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    config.get_settings.cache_clear()
    yield url
    database.reset_engine()


def _diff_and_tables(url):
    engine = database.build_engine(url)
    try:
        with engine.connect() as conn:
            diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
            tables = set(inspect(conn).get_table_names())
            revision = MigrationContext.configure(conn).get_current_revision()
    finally:
        engine.dispose()
    return diff, tables, revision


def test_migration_chain():
    # AC-DB-01: one linear chain, no branch.
    script = ScriptDirectory.from_config(_alembic_config("sqlite://"))
    assert script.get_heads() == [HEAD]
    chain = [rev.revision for rev in script.walk_revisions()]
    assert chain == list(reversed(CHAIN))
    assert sorted(p.name[:4] for p in VERSIONS.glob("*.py")) == CHAIN


def test_migrate_creates_schema_matching_models(db_url):
    # AC-DB-01: target taken from the settings.
    database.migrate()
    diff, tables, revision = _diff_and_tables(db_url)
    assert tables == TABLES
    assert diff == []
    assert revision == HEAD


def test_migrate_explicit_url(tmp_path):
    url = f"sqlite:///{tmp_path / 'explicit.db'}"
    database.migrate(url)
    diff, tables, _ = _diff_and_tables(url)
    assert "print_jobs" in tables
    assert diff == []


def test_migrate_again_from_another_directory(db_url, tmp_path, monkeypatch):
    # AC-DB-02: already at head; the working directory does not matter.
    database.migrate()
    other = tmp_path / "elsewhere"
    other.mkdir()
    monkeypatch.chdir(other)
    database.migrate()
    database.migrate()
    diff, _, revision = _diff_and_tables(db_url)
    assert diff == []
    assert revision == HEAD
    assert list(other.iterdir()) == []


def test_migrate_does_not_need_alembic_ini(db_url, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # no alembic.ini here
    assert not (tmp_path / "alembic.ini").exists()
    database.migrate()
    assert database.MIGRATIONS_DIR.is_absolute()


def test_env_uses_render_as_batch():
    env = (database.MIGRATIONS_DIR / "env.py").read_text(encoding="utf-8")
    assert env.count("render_as_batch=True") == 2


def test_developer_alembic_ini():
    ini = Path(__file__).resolve().parents[2] / "alembic.ini"
    assert "script_location = printlog:migrations" in ini.read_text(encoding="utf-8")


# --- 0002: filament lines (D26) ----------------------------------------------------

T0 = "2026-01-10 12:00:00.000000"
T1 = "2026-02-11 09:30:00.000000"


def _alembic_config(url: str) -> Config:
    alembic_config = Config()
    alembic_config.set_main_option("script_location", str(database.MIGRATIONS_DIR))
    alembic_config.set_main_option("sqlalchemy.url", url)
    return alembic_config


def _seed_0001(path: Path) -> None:
    """At `0001`: two filaments, an `OK` and a `FAILED` job; filament 2 edited after its job."""
    command.upgrade(_alembic_config(f"sqlite:///{path}"), "0001")
    con = sqlite3.connect(path)
    try:
        con.execute(f"INSERT INTO printers VALUES (1, 'Bambu Lab A1', 150, 100, 1, '{T0}')")
        con.execute(f"INSERT INTO filaments VALUES (1, 'Grilon3', 'PLA', 'Negro', 20000, 1, '{T0}')")
        con.execute(f"INSERT INTO filaments VALUES (2, 'Grilon3', 'PLA', 'Glow', 35000, 1, '{T0}')")
        columns = (
            "id, part_name, printer_id, filament_id, grams_used, print_time_minutes, status, "
            "failure_reason, printed_at, printer_name_snapshot, filament_label_snapshot, "
            "filament_price_kg_snapshot, printer_power_watts_snapshot, "
            "printer_wear_per_hour_snapshot, kwh_cost_snapshot, production_cost, price_2x, "
            "price_3x, price_4x, created_at, updated_at"
        )
        con.execute(
            f"INSERT INTO print_jobs ({columns}) VALUES (1, 'Engranaje', 1, 1, 27.2, 56, 'OK', "
            f"NULL, '{T0}', 'Bambu Lab A1', 'PLA Negro (Grilon3)', 20000, 150, 100, 150, "
            f"659, 1318, 1977, 2636, '{T0}', '{T1}')"
        )
        con.execute(
            f"INSERT INTO print_jobs ({columns}) VALUES (4, 'Tapa', 1, 2, 10.5, 30, 'FAILED', "
            f"'Se despegó', '{T0}', 'Bambu Lab A1', 'PLA Glow (Grilon3)', 35000, 150, 100, 150, "
            f"428, NULL, NULL, NULL, '{T0}', '{T0}')"
        )
        # A deleted job: its id (5) must not be reused after the table is recreated.
        con.execute(
            f"INSERT INTO print_jobs ({columns}) VALUES (5, 'Borrado', 1, 1, 1, 1, 'OK', "
            f"NULL, '{T0}', 'x', 'y', 1, 1, 1, 1, 1, 2, 3, 4, '{T0}', '{T0}')"
        )
        con.execute("DELETE FROM print_jobs WHERE id = 5")
        # The catalog row changes after the job (scope.md: the accepted edge case).
        con.execute(
            "UPDATE filaments SET material = 'PLA+', color = 'Brillo', price_per_kg = 99 "
            "WHERE id = 2"
        )
        con.commit()
    finally:
        con.close()


def _job_rows(path: Path) -> list[tuple]:
    con = sqlite3.connect(path)
    try:
        return con.execute(
            # The columns every revision keeps (`0007` replaces the wear snapshot
            # and rounds the tiers, so they are checked on their own).
            "SELECT id, part_name, printer_id, print_time_minutes, status, failure_reason, "
            "printer_name_snapshot, printer_power_watts_snapshot, kwh_cost_snapshot, "
            "production_cost, created_at, updated_at FROM print_jobs ORDER BY id"
        ).fetchall()
    finally:
        con.close()


def test_0002_moves_each_job_to_one_filament_line(tmp_path):  # AC-DB-10, AC-PRC-16
    path = tmp_path / "old.db"
    _seed_0001(path)
    jobs_before = _job_rows(path)
    url = f"sqlite:///{path}"

    database.migrate(url)  # the real `migrate()`; its engine has the FK listener

    assert _job_rows(path) == jobs_before
    con = sqlite3.connect(path)
    try:
        lines = con.execute(
            "SELECT print_job_id, position, filament_id, grams_used, filament_label_snapshot, "
            "filament_material_snapshot, filament_color_snapshot, filament_brand_snapshot, "
            "filament_price_kg_snapshot FROM print_job_filaments ORDER BY print_job_id"
        ).fetchall()
        assert con.execute("PRAGMA foreign_key_check").fetchall() == []
        old_columns = {row[1] for row in con.execute("PRAGMA table_info(print_jobs)")}
        (sequence,) = con.execute(
            "SELECT seq FROM sqlite_sequence WHERE name = 'print_jobs'"
        ).fetchone()
    finally:
        con.close()
    assert lines == [
        (1, 0, 1, 27.2, "PLA Negro (Grilon3)", "PLA", "Negro", "Grilon3", 20000),
        # Label and price as stored; material, color and brand from the current row.
        (4, 0, 2, 10.5, "PLA Glow (Grilon3)", "PLA+", "Brillo", "Grilon3", 35000),
    ]
    moved = {"filament_id", "grams_used", "filament_label_snapshot", "filament_price_kg_snapshot"}
    assert not moved & old_columns
    assert sequence == 5  # the deleted job's id is still never reused

    engine = database.build_engine(url)
    try:
        with engine.connect() as conn:
            assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
            assert compare_metadata(MigrationContext.configure(conn), Base.metadata) == []
        with Session(engine) as db:
            job = db.get(PrintJob, 1)
            costs = (job.production_cost, job.price_2x, job.price_3x, job.price_4x)
            assert costs == (659, 1400, 2000, 2700)  # the tiers rounded by `0007` (E15)
            assert job.updated_at == datetime(2026, 2, 11, 9, 30, tzinfo=UTC)
            (line,) = job.filament_lines
            assert line.grams_used == Decimal("27.2")
    finally:
        engine.dispose()


def test_without_foreign_keys_off_the_recreate_would_cascade(tmp_path):
    """Why `migrate()` turns the pragma off: with it on, batch mode's `DROP TABLE` deletes every line."""
    path = tmp_path / "old.db"
    _seed_0001(path)
    alembic_config = _alembic_config(f"sqlite:///{path}")
    engine = database.build_engine(f"sqlite:///{path}")  # FK listener: pragma on
    try:
        with engine.connect() as conn:
            assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
            alembic_config.attributes["connection"] = conn
            command.upgrade(alembic_config, "0002")
            if conn.in_transaction():
                conn.commit()
            assert conn.exec_driver_sql("SELECT COUNT(*) FROM print_job_filaments").scalar() == 0
    finally:
        engine.dispose()


def test_migrate_raises_when_foreign_key_check_finds_rows(tmp_path):
    path = tmp_path / "broken.db"
    _seed_0001(path)
    con = sqlite3.connect(path)
    con.execute("PRAGMA foreign_keys=OFF")
    con.execute("UPDATE print_jobs SET printer_id = 999 WHERE id = 4")
    con.commit()
    con.close()
    with pytest.raises(database.ForeignKeyCheckError):
        database.migrate(f"sqlite:///{path}")


def test_0002_downgrade_is_one_way():  # AC-DB-12
    spec = importlib.util.spec_from_file_location("m0002", VERSIONS / "0002_filament_lines.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert (module.revision, module.down_revision) == ("0002", "0001")
    with pytest.raises(NotImplementedError):
        module.downgrade()


def test_supplies_downgrade_drops_the_table(db_url):
    # AC-DB-12: `0003` is reversible; its `downgrade()` drops `supplies` only.
    cfg = _alembic_config(db_url)
    command.upgrade(cfg, "0003")
    command.downgrade(cfg, "-1")
    _, tables, revision = _diff_and_tables(db_url)
    assert "supplies" not in tables
    assert {"users", "printers", "filaments", "print_jobs", "print_job_filaments"} <= tables
    assert revision == CHAIN[CHAIN.index("0003") - 1]
    command.upgrade(cfg, "0003")
    _, tables, _ = _diff_and_tables(db_url)
    assert "supplies" in tables


# --- 0004: job supply lines (D27) --------------------------------------------------


def _seed_0003(path: Path) -> None:
    """At `0003`: `_seed_0001`'s jobs moved to filament lines, and one supply."""
    _seed_0001(path)
    command.upgrade(_alembic_config(f"sqlite:///{path}"), "0003")
    con = sqlite3.connect(path)
    try:
        con.execute(f"INSERT INTO supplies VALUES (1, 'Imán 10 mm', 150, 1, '{T0}')")
        con.commit()
    finally:
        con.close()


def test_0004_adds_supply_costs_without_touching_the_jobs(tmp_path):  # AC-DB-11
    path = tmp_path / "old.db"
    _seed_0003(path)
    jobs_before = _job_rows(path)
    con = sqlite3.connect(path)
    try:
        lines_before = con.execute("SELECT * FROM print_job_filaments ORDER BY id").fetchall()
    finally:
        con.close()
    assert len(lines_before) == 2
    url = f"sqlite:///{path}"

    database.migrate(url)  # the real `migrate()`; its engine has the FK listener

    assert _job_rows(path) == jobs_before  # tiers and `updated_at` unchanged
    con = sqlite3.connect(path)
    try:
        # Exactly one filament line per job: the recreate did not cascade.
        assert con.execute("SELECT * FROM print_job_filaments ORDER BY id").fetchall() == lines_before
        costs = con.execute(
            "SELECT id, production_cost, supplies_cost, total_cost FROM print_jobs ORDER BY id"
        ).fetchall()
        assert con.execute("PRAGMA foreign_key_check").fetchall() == []
        assert con.execute("SELECT COUNT(*) FROM print_job_supplies").fetchone() == (0,)
        (sequence,) = con.execute(
            "SELECT seq FROM sqlite_sequence WHERE name = 'print_jobs'"
        ).fetchone()
        columns = {row[1]: row for row in con.execute("PRAGMA table_info(print_jobs)")}
    finally:
        con.close()
    assert costs == [(1, 659, 0, 659), (4, 428, 0, 428)]
    assert columns["supplies_cost"][3] == 1 and columns["total_cost"][3] == 1  # NOT NULL
    assert sequence == 5  # the deleted job's id is still never reused

    engine = database.build_engine(url)
    try:
        with engine.connect() as conn:
            assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
            assert compare_metadata(MigrationContext.configure(conn), Base.metadata) == []
            assert MigrationContext.configure(conn).get_current_revision() == HEAD
        with Session(engine) as db:
            job = db.get(PrintJob, 1)
            assert (job.supplies_cost, job.total_cost, job.supply_lines) == (0, 659, [])
            assert job.updated_at == datetime(2026, 2, 11, 9, 30, tzinfo=UTC)
            assert len(job.filament_lines) == 1
    finally:
        engine.dispose()


def test_0004_recreate_would_cascade_with_foreign_keys_on(tmp_path):
    """Why `migrate()` turns the pragma off for `0004` too (AC-DB-11)."""
    path = tmp_path / "old.db"
    _seed_0003(path)
    alembic_config = _alembic_config(f"sqlite:///{path}")
    engine = database.build_engine(f"sqlite:///{path}")  # FK listener: pragma on
    try:
        with engine.connect() as conn:
            assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
            alembic_config.attributes["connection"] = conn
            command.upgrade(alembic_config, "0004")
            if conn.in_transaction():
                conn.commit()
            assert conn.exec_driver_sql("SELECT COUNT(*) FROM print_job_filaments").scalar() == 0
    finally:
        engine.dispose()


def test_0004_downgrade_is_one_way():  # AC-DB-12
    spec = importlib.util.spec_from_file_location("m0004", VERSIONS / "0004_job_supplies.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert (module.revision, module.down_revision) == ("0004", "0003")
    with pytest.raises(NotImplementedError):
        module.downgrade()


# --- 0005: cost variables (D30) ----------------------------------------------------


def test_0005_creates_cost_variables_empty(db_url):
    # AC-DB-17 (`0005` part), spec §3.1 *Migrations*: the row is seeded at startup.
    database.migrate()
    diff, tables, revision = _diff_and_tables(db_url)
    assert "cost_variables" in tables and diff == [] and revision == HEAD
    con = sqlite3.connect(db_url.removeprefix("sqlite:///"))
    try:
        assert con.execute("SELECT COUNT(*) FROM cost_variables").fetchone() == (0,)
    finally:
        con.close()


def test_0005_downgrade_drops_cost_variables(db_url):
    # AC-DB-17: `0005` is reversible; its `downgrade()` drops `cost_variables` only.
    cfg = _alembic_config(db_url)
    command.upgrade(cfg, "0005")
    command.downgrade(cfg, "-1")
    _, tables, revision = _diff_and_tables(db_url)
    assert tables == TABLES - {"cost_variables"}
    assert revision == "0004"
    command.upgrade(cfg, "head")
    diff, tables, _ = _diff_and_tables(db_url)
    assert tables == TABLES and diff == []


# --- 0006 / 0007: spare parts, useful life, margin, labour, 5x (D29, D30) -----------

# `print_jobs` at `0004`, in insert order.
_JOB_COLUMNS_0004 = (
    "id, part_name, printer_id, print_time_minutes, status, failure_reason, printed_at, "
    "printer_name_snapshot, printer_power_watts_snapshot, printer_wear_per_hour_snapshot, "
    "kwh_cost_snapshot, production_cost, supplies_cost, total_cost, price_2x, price_3x, "
    "price_4x, created_at, updated_at"
)


def _seed_0004(path: Path) -> None:
    """At `0004`: a printer with wear `100`, E4 as an `OK` job (id 1), E6 as a
    `FAILED` job (id 2), and job 3 deleted (AC-DB-16)."""
    command.upgrade(_alembic_config(f"sqlite:///{path}"), "0004")
    con = sqlite3.connect(path)
    try:
        con.execute(f"INSERT INTO printers VALUES (1, 'Bambu Lab A1', 150, 100, 1, '{T0}')")
        con.execute(f"INSERT INTO filaments VALUES (1, 'Grilon3', 'PLA', 'Negro', 20000, 1, '{T0}')")
        con.execute(f"INSERT INTO supplies VALUES (1, 'Imán 10 mm', 150, 1, '{T0}')")
        jobs = (
            f"(1, 'Engranaje', 1, 56, 'OK', NULL, '{T0}', 'Bambu Lab A1', 150, 100, 150, "
            f"659, 800, 1459, 2118, 2777, 3436, '{T0}', '{T1}')",
            f"(2, 'Tapa', 1, 56, 'FAILED', 'Se despegó', '{T0}', 'Bambu Lab A1', 150, 100, 150, "
            f"659, 800, 1459, NULL, NULL, NULL, '{T0}', '{T0}')",
            f"(3, 'Borrado', 1, 1, 'OK', NULL, '{T0}', 'x', 1, 1, 1, 1, 0, 1, 2, 3, 4, "
            f"'{T0}', '{T0}')",
        )
        for values in jobs:
            con.execute(f"INSERT INTO print_jobs ({_JOB_COLUMNS_0004}) VALUES {values}")
        for job_id in (1, 2):
            con.execute(
                "INSERT INTO print_job_filaments (print_job_id, position, filament_id, "
                "grams_used, filament_label_snapshot, filament_material_snapshot, "
                "filament_color_snapshot, filament_brand_snapshot, filament_price_kg_snapshot) "
                f"VALUES ({job_id}, 0, 1, 27.2, 'PLA Negro (Grilon3)', 'PLA', 'Negro', "
                "'Grilon3', 20000)"
            )
            con.execute(
                "INSERT INTO print_job_supplies (print_job_id, position, supply_id, "
                f"name_snapshot, quantity, unit_cost_snapshot) VALUES ({job_id}, 0, 1, "
                "'Imán 10 mm', 2, 150)"
            )
            con.execute(
                "INSERT INTO print_job_supplies (print_job_id, position, supply_id, "
                f"name_snapshot, quantity, unit_cost_snapshot) VALUES ({job_id}, 1, NULL, "
                "'Caja', 1, 500)"
            )
        con.execute("DELETE FROM print_jobs WHERE id = 3")
        con.commit()
    finally:
        con.close()


def _query(path: Path, sql: str) -> list[tuple]:
    con = sqlite3.connect(path)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


def test_0006_0007_migrate_printers_and_jobs(tmp_path):  # AC-DB-16, AC-PRC-16, E15
    path = tmp_path / "old.db"
    _seed_0004(path)
    jobs_before = _job_rows(path)
    lines_before = _query(path, "SELECT * FROM print_job_filaments ORDER BY id")
    supplies_before = _query(path, "SELECT * FROM print_job_supplies ORDER BY id")
    costs_before = _query(
        path, "SELECT id, supplies_cost, total_cost FROM print_jobs ORDER BY id"
    )
    url = f"sqlite:///{path}"

    database.migrate(url)  # the real `migrate()`; its engine has the FK listener

    printer_columns = {row[1]: row for row in _query(path, "PRAGMA table_info(printers)")}
    job_columns = {row[1]: row for row in _query(path, "PRAGMA table_info(print_jobs)")}
    assert "wear_cost_per_hour" not in printer_columns
    assert "printer_wear_per_hour_snapshot" not in job_columns
    # No `server_default` left (`compare_metadata` does not compare them).
    assert [name for name, row in printer_columns.items() if row[4] is not None] == []
    assert [name for name, row in job_columns.items() if row[4] is not None] == []
    assert _query(path, "SELECT id, spare_parts_cost, useful_life_hours FROM printers") == [
        (1, 500000, 5000)
    ]
    assert _job_rows(path) == jobs_before  # costs, snapshots and `updated_at` unchanged
    assert _query(path, "SELECT id, supplies_cost, total_cost FROM print_jobs ORDER BY id") == (
        costs_before
    )
    assert _query(path, "SELECT * FROM print_job_filaments ORDER BY id") == lines_before
    assert _query(path, "SELECT * FROM print_job_supplies ORDER BY id") == supplies_before
    assert _query(
        path,
        "SELECT id, printer_spare_parts_cost_snapshot, printer_useful_life_hours_snapshot, "
        "error_margin_percent_snapshot, labour_cost, design_mode, design_amount, design_rate, "
        "design_minutes, postprocess_mode, postprocess_amount, postprocess_rate, "
        "postprocess_minutes, price_2x, price_3x, price_4x, price_5x FROM print_jobs ORDER BY id",
    ) == [
        (1, 500000, 5000, 0, 0, *([None] * 8), 2200, 2800, 3500, 4100),
        (2, 500000, 5000, 0, 0, *([None] * 8), None, None, None, None),
    ]
    assert _query(path, "SELECT COUNT(*) FROM cost_variables") == [(0,)]
    assert _query(path, "PRAGMA foreign_key_check") == []
    for name in (
        "printer_spare_parts_cost_snapshot",
        "printer_useful_life_hours_snapshot",
        "error_margin_percent_snapshot",
        "labour_cost",
    ):
        assert job_columns[name][3] == 1, name  # NOT NULL

    engine = database.build_engine(url)
    try:
        with engine.connect() as conn:
            assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
            assert compare_metadata(MigrationContext.configure(conn), Base.metadata) == []
            assert MigrationContext.configure(conn).get_current_revision() == HEAD
        with Session(engine) as db:
            # E15: the pricing on the migrated snapshots gives the stored values.
            for job in db.query(PrintJob).order_by(PrintJob.id):
                costs = compute_job_costs(
                    _state_of(job), job, db.get(Printer, job.printer_id), {}, {},
                    CostVariables(kwh_cost=999, error_margin_percent=50, labour_rate_per_hour=1),
                )
                assert costs.job_values() == {
                    name: getattr(job, name) for name in costs.job_values()
                }
            # A new job gets the deleted job's id + 1 (`sqlite_sequence` kept).
            job = db.get(PrintJob, 1)
            new = PrintJob(
                **{
                    c.name: getattr(job, c.name)
                    for c in PrintJob.__table__.columns
                    if c.name != "id"
                }
            )
            db.add(new)
            db.commit()
            assert new.id == 4
            assert job.updated_at == datetime(2026, 2, 11, 9, 30, tzinfo=UTC)
    finally:
        engine.dispose()


def _state_of(job: PrintJob) -> JobState:
    return JobState(
        filament_lines=tuple((line.filament_id, line.grams_used) for line in job.filament_lines),
        print_time_minutes=job.print_time_minutes,
        status=job.status,
        printer_id=job.printer_id,
        supply_lines=tuple(
            (line.supply_id, line.quantity, None, None)
            if line.supply_id is not None
            else (None, line.quantity, line.name_snapshot, line.unit_cost_snapshot)
            for line in job.supply_lines
        ),
    )


def test_0006_recreate_would_fail_with_foreign_keys_on(tmp_path):
    """Why `migrate()` turns the pragma off for `0006`: `printers` is referenced."""
    path = tmp_path / "old.db"
    _seed_0004(path)
    alembic_config = _alembic_config(f"sqlite:///{path}")
    command.upgrade(alembic_config, "0005")
    engine = database.build_engine(f"sqlite:///{path}")  # FK listener: pragma on
    try:
        with engine.connect() as conn:
            alembic_config.attributes["connection"] = conn
            with pytest.raises(Exception, match="FOREIGN KEY"):
                command.upgrade(alembic_config, "0006")
    finally:
        engine.dispose()


@pytest.mark.parametrize(
    ("revision", "down", "filename"),
    [("0006", "0005", "0006_printer_spare_parts.py"), ("0007", "0006", "0007_job_cost_model.py")],
)
def test_0006_0007_downgrade_is_one_way(revision, down, filename):  # AC-DB-17
    spec = importlib.util.spec_from_file_location(f"m{revision}", VERSIONS / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert (module.revision, module.down_revision) == (revision, down)
    with pytest.raises(NotImplementedError):
        module.downgrade()


def test_0007_tier_sql_is_integer_only():
    """Portable SQL (§1.3): no `CEIL` and no float in the tier rounding."""
    source = (VERSIONS / "0007_job_cost_model.py").read_text(encoding="utf-8")
    assert "CEIL(" not in source.upper()
    assert "+ 99) / 100) * 100" in source
    assert "100.0" not in source


# --- 0008: part_name_key and the job list indexes (D31) ---------------------------

_INDEXES_0008 = {
    "ix_print_jobs_printed_at_id",
    "ix_print_jobs_total_cost",
    "ix_print_jobs_part_name_key",
    "ix_print_jobs_printer_id",
}


def _seed_0007(path: Path) -> None:
    """At `0007`: `Soporte Ñandú` (2 filament lines, 1 supply line), `ß-Teil`,
    and job 3 (the highest id) deleted (AC-DB-20)."""
    _seed_0004(path)
    command.upgrade(_alembic_config(f"sqlite:///{path}"), "0007")
    con = sqlite3.connect(path)
    try:
        con.execute(f"INSERT INTO filaments VALUES (2, 'Grilon3', 'PETG', 'Rojo', 25000, 1, '{T0}')")
        con.execute("UPDATE print_jobs SET part_name = 'Soporte Ñandú' WHERE id = 1")
        con.execute("UPDATE print_jobs SET part_name = 'ß-Teil' WHERE id = 2")
        con.execute(
            "INSERT INTO print_job_filaments (print_job_id, position, filament_id, "
            "grams_used, filament_label_snapshot, filament_material_snapshot, "
            "filament_color_snapshot, filament_brand_snapshot, filament_price_kg_snapshot) "
            "VALUES (1, 1, 2, 3.5, 'PETG Rojo (Grilon3)', 'PETG', 'Rojo', 'Grilon3', 25000)"
        )
        con.execute("DELETE FROM print_job_supplies WHERE print_job_id = 1 AND position = 1")
        con.commit()
    finally:
        con.close()


def _job_indexes(path: Path) -> set[str]:
    rows = _query(path, "PRAGMA index_list(print_jobs)")
    return {row[1] for row in rows if not row[1].startswith("sqlite_autoindex")}


def test_0008_adds_part_name_key_and_indexes(tmp_path):  # AC-DB-20
    path = tmp_path / "old.db"
    _seed_0007(path)
    jobs_before = _job_rows(path)
    lines_before = _query(path, "SELECT * FROM print_job_filaments ORDER BY id")
    supplies_before = _query(path, "SELECT * FROM print_job_supplies ORDER BY id")
    assert [len(lines_before), len(supplies_before)] == [3, 3]
    url = f"sqlite:///{path}"

    database.migrate(url)  # the real `migrate()`; its engine has the FK listener

    assert _query(path, "SELECT id, part_name_key FROM print_jobs ORDER BY id") == [
        (1, "soporte nandu"),
        (2, "ss-teil"),
    ]
    column = {row[1]: row for row in _query(path, "PRAGMA table_info(print_jobs)")}[
        "part_name_key"
    ]
    assert column[3] == 1 and column[4] is None  # NOT NULL, no `server_default`
    assert _job_indexes(path) == _INDEXES_0008
    assert _job_rows(path) == jobs_before  # `updated_at` included
    assert _query(path, "SELECT * FROM print_job_filaments ORDER BY id") == lines_before
    assert _query(path, "SELECT * FROM print_job_supplies ORDER BY id") == supplies_before
    assert _query(path, "PRAGMA foreign_key_check") == []

    engine = database.build_engine(url)
    try:
        with engine.connect() as conn:
            assert compare_metadata(MigrationContext.configure(conn), Base.metadata) == []
            assert MigrationContext.configure(conn).get_current_revision() == "0008"
        with Session(engine) as db:
            job = db.get(PrintJob, 1)
            new = PrintJob(
                **{
                    c.name: getattr(job, c.name)
                    for c in PrintJob.__table__.columns
                    if c.name not in ("id", "part_name_key")
                }
            )
            db.add(new)
            db.commit()
            assert new.id == 4  # above the deleted job 3
            assert new.part_name_key == "soporte nandu"
    finally:
        engine.dispose()

    command.downgrade(_alembic_config(url), "0007")  # `env.py` turns the pragma off
    assert "part_name_key" not in {
        row[1] for row in _query(path, "PRAGMA table_info(print_jobs)")
    }
    assert _job_indexes(path) == set()
    assert _query(path, "SELECT * FROM print_job_filaments ORDER BY id") == lines_before
    assert _query(path, "SELECT * FROM print_job_supplies ORDER BY id") == supplies_before
    assert _query(path, "SELECT COUNT(*) FROM print_jobs") == [(3,)]
    assert _query(path, "SELECT seq FROM sqlite_sequence WHERE name = 'print_jobs'") == [(4,)]
    assert _query(path, "PRAGMA foreign_key_check") == []


def test_0008_sort_key_copy_matches_the_app():
    """The frozen copy in `0008` folds like `sort_key()` today (§3.1 `0008`)."""
    from printlog.services.sorting import sort_key

    spec = importlib.util.spec_from_file_location("m0008", VERSIONS / "0008_job_list_search.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for text in ("Soporte Ñandú", "ß-Teil", "ÁRBOL", "ﬁ", "Ⅻ", "100%_off", ""):
        assert module._sort_key(text) == sort_key(text)
