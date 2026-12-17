"""The `cost_variables` row and its service (spec §3.1 `cost_variables`, §4.2; D30).

AC-DB-19, AC-CAT-42 (service part), AC-PRC-38. The seed through `bootstrap()`
(AC-DB-18, AC-RUN-18) is in `test_first_run.py`; `0005` in `test_migration.py`.
"""

import dataclasses
import logging
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import event, func, select
from sqlalchemy.exc import IntegrityError

from printlog import config, database
from printlog.models import CostVariablesRow, PrintJob, Printer
from printlog.schemas.cost_variables import CostVariablesUpdate
from printlog.schemas.filament import FilamentCreate
from printlog.schemas.print_job import PrintJobCreate
from printlog.schemas.printer import PrinterCreate
from printlog.services import clock
from printlog.services import filament as filament_service
from printlog.services import print_job as job_service
from printlog.services import printer as printer_service
from printlog.services import variables
from printlog.services.variables import (
    CostVariables,
    MissingVariablesError,
    ensure_variables,
    get_variables,
    update_variables,
)

T0 = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
LOGGER = variables.__name__


@pytest.fixture
def file_db(tmp_path, monkeypatch):
    """A migrated SQLite file (`0005`: `cost_variables` empty), as `DATABASE_URL`."""
    url = f"sqlite:///{tmp_path / 'variables.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    config.get_settings.cache_clear()
    database.migrate(url)
    yield url
    database.reset_engine()


def _rows() -> list[tuple]:
    with database.db_session() as db:
        return [
            (r.id, r.kwh_cost, r.error_margin_percent, r.labour_rate_per_hour)
            for r in db.scalars(select(CostVariablesRow))
        ]


def _info_lines(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == LOGGER]


# --- Seed and read (AC-DB-19) ---


def test_seed_inserts_the_defaults_once(file_db, caplog, monkeypatch):
    caplog.set_level(logging.INFO)
    monkeypatch.setenv("DEFAULT_KWH_COST", "180")
    config.get_settings.cache_clear()
    monkeypatch.setattr(clock, "now", lambda: T0)
    ensure_variables()
    ensure_variables()
    assert _rows() == [(1, 180, 15, 5000)]
    assert _info_lines(caplog) == ["Seeded cost variables"]
    with database.db_session() as db:
        assert db.get(CostVariablesRow, 1).updated_at == T0


def test_concurrent_seed_one_row_and_no_error(file_db, caplog, monkeypatch):
    # AC-DB-19: the second insert hits the primary key; only its own session rolls back.
    caplog.set_level(logging.INFO)
    real_now = clock.now
    calls = []

    def now_with_a_rival_seed():
        # Called after the "no row yet" check: a second process seeds first.
        calls.append(1)
        if len(calls) == 1:
            ensure_variables()
        return real_now()

    monkeypatch.setattr(clock, "now", now_with_a_rival_seed)
    ensure_variables()  # does not raise
    assert len(calls) == 2
    assert _rows() == [(1, 150, 15, 5000)]
    assert _info_lines(caplog) == ["Seeded cost variables"]


def test_clash_keeps_the_callers_pending_change(file_db, monkeypatch):
    # AC-DB-19: `ensure_variables()` never uses (or rolls back) the caller's session.
    ensure_variables()
    real_session = variables.db_session

    @contextmanager
    def clashing_session():
        # The row looks missing, and the insert then hits the primary key.
        with real_session() as own:
            own.get = lambda *args, **kwargs: None

            def clash():
                raise IntegrityError("INSERT INTO cost_variables", {}, Exception("UNIQUE"))

            own.commit = clash
            yield own

    monkeypatch.setattr(variables, "db_session", clashing_session)
    with database.db_session() as db:
        db.add(Printer(name="Pendiente", power_watts=150, spare_parts_cost=500000, useful_life_hours=5000,
                       is_active=True, created_at=clock.now()))
        db.flush()
        ensure_variables()  # does not raise
        assert db.scalar(select(func.count(Printer.id))) == 1  # still flushed, not lost
        assert get_variables(db) == CostVariables(150, 15, 5000)
        db.commit()
    with database.db_session() as db:
        assert db.scalars(select(Printer.name)).all() == ["Pendiente"]
    assert _rows() == [(1, 150, 15, 5000)]


def test_get_variables_never_inserts(file_db):
    # AC-DB-19: with the row deleted, `get_variables()` raises and inserts nothing.
    ensure_variables()
    with database.db_session() as db:
        db.execute(CostVariablesRow.__table__.delete())
        db.commit()
        with pytest.raises(MissingVariablesError):
            get_variables(db)
        db.commit()
    assert _rows() == []


def test_get_variables_reads_a_change_made_in_another_session(db):
    assert get_variables(db).kwh_cost == 150
    with database.db_session() as other:
        update_variables(other, CostVariablesUpdate(kwh_cost=200))
    assert get_variables(db).kwh_cost == 200


def test_cost_variables_is_frozen():
    values = CostVariables(kwh_cost=150, error_margin_percent=15, labour_rate_per_hour=5000)
    with pytest.raises(dataclasses.FrozenInstanceError):
        values.kwh_cost = 1  # type: ignore[misc]


# --- Update (AC-CAT-42, service part) ---


def test_update_with_the_stored_values_writes_nothing(db, caplog, monkeypatch):
    caplog.set_level(logging.INFO)
    before = db.get(CostVariablesRow, 1).updated_at
    monkeypatch.setattr(clock, "now", lambda: before + timedelta(hours=1))
    # The `db` fixture set the margin to `0` (tests/conftest.py).
    data = CostVariablesUpdate(kwh_cost=150, error_margin_percent=0, labour_rate_per_hour=5000)
    assert update_variables(db, data) is False
    assert update_variables(db, CostVariablesUpdate()) is False
    db.expire_all()
    assert db.get(CostVariablesRow, 1).updated_at == before
    assert _info_lines(caplog) == []


def test_update_writes_only_the_changed_fields(db, caplog, monkeypatch):
    caplog.set_level(logging.INFO)
    later = datetime(2027, 1, 2, 3, 4, tzinfo=UTC)
    monkeypatch.setattr(clock, "now", lambda: later)
    assert update_variables(db, CostVariablesUpdate(kwh_cost=180.2, error_margin_percent=15))
    db.expire_all()
    row = db.get(CostVariablesRow, 1)
    assert (row.kwh_cost, row.error_margin_percent, row.labour_rate_per_hour) == (181, 15, 5000)
    assert row.updated_at == later
    assert _info_lines(caplog) == ["Updated cost variables"]


def test_update_on_a_missing_row_raises(db):
    db.execute(CostVariablesRow.__table__.delete())
    db.commit()
    with pytest.raises(MissingVariablesError):
        update_variables(db, CostVariablesUpdate(kwh_cost=1))


@pytest.mark.parametrize(
    ("payload", "loc", "error_type"),
    [
        ({"error_margin_percent": None}, ("error_margin_percent",), "missing"),
        ({"kwh_cost": None}, ("kwh_cost",), "missing"),
        ({"labour_rate_per_hour": None}, ("labour_rate_per_hour",), "missing"),
        ({"wear": 1}, ("wear",), "extra_forbidden"),
        ({"kwh_cost": 10001}, ("kwh_cost",), "less_than_equal"),
        ({"kwh_cost": -1}, ("kwh_cost",), "greater_than_equal"),
        ({"error_margin_percent": 101}, ("error_margin_percent",), "less_than_equal"),
        ({"error_margin_percent": 15.5}, ("error_margin_percent",), "int_type"),
        ({"labour_rate_per_hour": 1000001}, ("labour_rate_per_hour",), "less_than_equal"),
    ],
)
def test_update_schema_rejects(payload, loc, error_type):
    with pytest.raises(ValidationError) as exc:
        CostVariablesUpdate(**payload)
    [error] = exc.value.errors()
    assert (error["loc"], error["type"]) == (loc, error_type)


def test_update_schema_rounds_money_up():
    data = CostVariablesUpdate(kwh_cost="150.01", labour_rate_per_hour=4999.5)
    assert (data.kwh_cost, data.labour_rate_per_hour) == (151, 5000)
    assert data.model_dump(exclude_unset=True) == {"kwh_cost": 151, "labour_rate_per_hour": 5000}


# --- Jobs (AC-PRC-38) ---

COSTS = ("kwh_cost_snapshot", "production_cost", "total_cost", "price_2x", "updated_at")


def _jobs(db) -> list[tuple]:
    db.expire_all()
    return [
        tuple(getattr(job, name) for name in COSTS)
        for job in db.scalars(select(PrintJob).order_by(PrintJob.id))
    ]


def test_variables_change_no_job_until_recalculation(db, engine, monkeypatch):
    monkeypatch.setattr(clock, "now", lambda: T0)
    printer = printer_service.create_printer(
        db, PrinterCreate(name="Bambu Lab A1", power_watts=150, spare_parts_cost=500000, useful_life_hours=5000)
    )
    filament = filament_service.create_filament(
        db, FilamentCreate(brand="Grilon3", material="PLA", color="Negro", price_per_kg=20000)
    )
    for status, reason in (("OK", None), ("FAILED", "Se despegó")):
        job_service.create_job(db, PrintJobCreate(
            part_name="Engranaje", printer_id=printer.id,
            filaments=[{"filament_id": filament.id, "grams_used": 27.19}],
            print_time_minutes=56, status=status, failure_reason=reason,
        ))
    before = _jobs(db)
    assert [row[:2] for row in before] == [(150, 659), (150, 659)]  # E4 at kWh 150

    later = T0 + timedelta(days=1)
    monkeypatch.setattr(clock, "now", lambda: later)
    for change in ({"kwh_cost": 300}, {"error_margin_percent": 20}, {"labour_rate_per_hour": 6000}):
        assert update_variables(db, CostVariablesUpdate(**change))
        assert _jobs(db) == before

    statements: list[str] = []

    def count(conn, cursor, statement, parameters, context, executemany):
        if "FROM cost_variables" in statement:
            statements.append(statement)

    event.listen(engine, "before_cursor_execute", count)
    try:
        assert job_service.recalculate_jobs(db) == 2
    finally:
        event.remove(engine, "before_cursor_execute", count)
    assert len(statements) == 1  # the variables row is read once per run
    after = _jobs(db)
    assert [row[0] for row in after] == [300, 300]
    assert all(row[1] > 659 and row[4] == later for row in after)
