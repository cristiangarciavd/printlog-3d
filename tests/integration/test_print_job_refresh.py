"""Manual snapshot refresh (decision D15, spec §4.2 *Manual snapshot refresh*).

`update_job(..., refresh_snapshots=True)` and `recalculate_jobs()`:
AC-PRC-06 to AC-PRC-15.
"""

import logging
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from printlog.models import Filament, PrintJob, PrintJobFilament, Printer
from printlog.schemas.filament import FilamentCreate, FilamentUpdate
from printlog.schemas.print_job import PrintJobCreate, PrintJobUpdate
from printlog.schemas.printer import PrinterCreate, PrinterUpdate
from printlog.services import clock
from printlog.services import filament as filament_service
from printlog.services import print_job as job_service
from printlog.services import printer as printer_service
from printlog.services.pricing import JobState, compute_job_costs
from tests.helpers import assert_no_markers, current_variables, set_kwh

CREATED = datetime(2026, 3, 1, 14, 37, 52, tzinfo=UTC)
LATER = datetime(2026, 3, 2, 9, 15, 0, tzinfo=UTC)
SNAPSHOT_FIELDS = (
    "printer_name_snapshot",
    "filament_label_snapshot",
    "filament_price_kg_snapshot",
    "printer_power_watts_snapshot",
    "printer_spare_parts_cost_snapshot",
    "printer_useful_life_hours_snapshot",
    "kwh_cost_snapshot",
    "error_margin_percent_snapshot",
)
COST_FIELDS = ("production_cost", "price_2x", "price_3x", "price_4x", "price_5x")
LINE_SNAPSHOT_FIELDS = ("filament_label_snapshot", "filament_price_kg_snapshot")
ROW_FIELDS = tuple(c.key for c in inspect(PrintJob).columns)
LINE_FIELDS = tuple(c.key for c in inspect(PrintJobFilament).columns)
# `supplies_cost` and `total_cost` (D27) are costs too.
KEPT_FIELDS = tuple(
    f for f in ROW_FIELDS if f not in SNAPSHOT_FIELDS + COST_FIELDS + ("supplies_cost", "total_cost")
)


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    set_clock(monkeypatch, CREATED)


def set_clock(monkeypatch, value: datetime) -> None:
    monkeypatch.setattr(clock, "now", lambda: value)


def make_printer(db, name="Bambu Lab A1", power_watts=150, wear=100) -> Printer:
    data = PrinterCreate(name=name, power_watts=power_watts, spare_parts_cost=wear * 5000, useful_life_hours=5000)
    return printer_service.create_printer(db, data)


def make_filament(db, color="Negro", price=20000) -> Filament:
    data = FilamentCreate(brand="Grilon3", material="PLA", color=color, price_per_kg=price)
    return filament_service.create_filament(db, data)


def make_job(db, printer, filament, grams_used=27.19, **overrides) -> PrintJob:
    data = {
        "part_name": "Engranaje",
        "printer_id": printer.id,
        "filaments": [{"filament_id": filament.id, "grams_used": grams_used}],
        "print_time_minutes": 56,
        "status": "OK",
        **overrides,
    }
    return job_service.create_job(db, PrintJobCreate(**data))


def stored_row(engine, job_id) -> dict:
    """The job as stored, read in a new session.

    The job columns, `lines` (every filament line's columns), and the first
    line's columns but `id` copied flat, for one-line assertions.
    """
    with Session(engine) as session:
        job = session.get(PrintJob, job_id)
        assert job is not None
        lines = [{f: getattr(item, f) for f in LINE_FIELDS} for item in job.filament_lines]
        first = {k: v for k, v in lines[0].items() if k not in ("id", "print_job_id")}
        return {**{f: getattr(job, f) for f in ROW_FIELDS}, **first, "lines": lines}


def pick(row: dict, fields) -> tuple:
    return tuple(row[f] for f in fields)


def current_costs(engine, row: dict):
    """What the refresh must give `row`: the pure function with `existing_job=None`."""
    with Session(engine) as session:
        printer = session.get(Printer, row["printer_id"])
        filaments = {
            item["filament_id"]: session.get(Filament, item["filament_id"]) for item in row["lines"]
        }
        state = JobState(
            tuple((item["filament_id"], Decimal(item["grams_used"])) for item in row["lines"]),
            row["print_time_minutes"],
            row["status"],
            row["printer_id"],
            (),
        )
        variables = current_variables()
        costs = compute_job_costs(state, None, printer, filaments, {}, variables)
    first = costs.filament_lines[0]
    return tuple(
        getattr(first if f in LINE_SNAPSHOT_FIELDS else costs, f)
        for f in SNAPSHOT_FIELDS + COST_FIELDS
    )


def change_prices(db, monkeypatch, printer, filament) -> None:
    filament_service.update_filament(db, filament.id, FilamentUpdate(price_per_kg=30000))
    printer_service.update_printer(
        db, printer.id, PrinterUpdate(power_watts=300, spare_parts_cost=1000000, useful_life_hours=5000)
    )
    set_kwh(200)


def assert_nothing_pending(db) -> None:
    assert not db.new and not db.dirty and not db.deleted


@pytest.fixture
def printer(db) -> Printer:
    return make_printer(db)


@pytest.fixture
def filament(db) -> Filament:
    return make_filament(db)


# --- Per job: update_job(..., refresh_snapshots=True) -----------------------------


def test_refresh_recaptures_current_values(db, engine, monkeypatch, printer, filament):
    # AC-PRC-06
    set_kwh(150)
    job = make_job(db, printer, filament, notes="nota")
    before = stored_row(engine, job.id)
    assert pick(before, COST_FIELDS) == (659, 1400, 2000, 2700, 3300)

    filament_service.update_filament(
        db, filament.id, FilamentUpdate(color="Gris", price_per_kg=30000)
    )
    printer_service.update_printer(
        db, printer.id, PrinterUpdate(name="A1 mod", power_watts=300, spare_parts_cost=1000000, useful_life_hours=5000)
    )
    set_kwh(200)
    set_clock(monkeypatch, LATER)

    job_service.update_job(db, job.id, PrintJobUpdate(), refresh_snapshots=True)
    row = stored_row(engine, job.id)
    assert pick(row, SNAPSHOT_FIELDS) == (
        "A1 mod",
        "PLA Gris (Grilon3)",
        30000,
        300,
        1000000,
        5000,
        200,
        0,
    )
    assert pick(row, SNAPSHOT_FIELDS + COST_FIELDS) == current_costs(engine, row)
    # 816 filament + 56 energy + 186.67 wear, ceil -> 1059.
    assert pick(row, COST_FIELDS) == (1059, 2200, 3200, 4300, 5300)
    assert row["updated_at"].replace(tzinfo=UTC) == LATER
    unchanged = tuple(f for f in KEPT_FIELDS if f != "updated_at")
    assert pick(row, unchanged) == pick(before, unchanged)
    assert pick(row, ("filament_id", "grams_used")) == pick(before, ("filament_id", "grams_used"))


def test_refresh_with_a_field_change(db, engine, monkeypatch, printer, filament):  # AC-PRC-07
    job = make_job(db, printer, filament)
    change_prices(db, monkeypatch, printer, filament)

    data = PrintJobUpdate(print_time_minutes=112)
    job_service.update_job(db, job.id, data, refresh_snapshots=True)
    row = stored_row(engine, job.id)
    assert row["print_time_minutes"] == 112
    assert pick(row, SNAPSHOT_FIELDS) == (
        "Bambu Lab A1",
        "PLA Negro (Grilon3)",
        30000,
        300,
        1000000,
        5000,
        200,
        0,
    )
    assert pick(row, SNAPSHOT_FIELDS + COST_FIELDS) == current_costs(engine, row)


@pytest.mark.parametrize("inactive", ["printer", "filament"])
def test_refresh_with_inactive_item(db, engine, monkeypatch, printer, filament, inactive):
    # AC-PRC-08
    job = make_job(db, printer, filament)
    change_prices(db, monkeypatch, printer, filament)
    if inactive == "printer":
        printer_service.deactivate_printer(db, printer.id)
    else:
        filament_service.deactivate_filament(db, filament.id)

    job_service.update_job(db, job.id, PrintJobUpdate(), refresh_snapshots=True)
    row = stored_row(engine, job.id)
    assert pick(row, ("printer_id", "filament_id")) == (printer.id, filament.id)
    assert pick(row, SNAPSHOT_FIELDS)[2:] == (30000, 300, 1000000, 5000, 200, 0)
    assert pick(row, SNAPSHOT_FIELDS + COST_FIELDS) == current_costs(engine, row)


def test_refresh_failed_job(db, engine, monkeypatch, printer, filament):  # AC-PRC-09
    job = make_job(db, printer, filament, status="FAILED", failure_reason="Se despegó")
    change_prices(db, monkeypatch, printer, filament)

    job_service.update_job(db, job.id, PrintJobUpdate(), refresh_snapshots=True)
    row = stored_row(engine, job.id)
    assert pick(row, COST_FIELDS) == (1059, None, None, None, None)
    assert (row["status"], row["failure_reason"]) == ("FAILED", "Se despegó")


def test_refresh_without_changes_writes_nothing(db, engine, monkeypatch, printer, filament):
    # AC-PRC-10
    job = make_job(db, printer, filament)
    before = stored_row(engine, job.id)
    set_clock(monkeypatch, LATER)

    job_service.update_job(db, job.id, PrintJobUpdate(), refresh_snapshots=True)
    assert_nothing_pending(db)
    assert stored_row(engine, job.id) == before


def test_no_refresh_without_the_flag(db, engine, monkeypatch, printer, filament):
    # AC-PRC-10 (AC-JOB-21 and AC-CAT-14 stay as they are)
    job = make_job(db, printer, filament)
    before = stored_row(engine, job.id)
    change_prices(db, monkeypatch, printer, filament)

    job_service.update_job(db, job.id, PrintJobUpdate(notes="n"))
    row = stored_row(engine, job.id)
    assert pick(row, SNAPSHOT_FIELDS + COST_FIELDS) == pick(before, SNAPSHOT_FIELDS + COST_FIELDS)


# --- Bulk: recalculate_jobs(db, status) -----------------------------------------


@pytest.fixture
def three_jobs(db, monkeypatch, printer, filament) -> list[int]:
    """Two OK jobs and one FAILED job, then a price change and a later clock."""
    ids = [
        make_job(db, printer, filament).id,
        make_job(db, printer, filament, grams_used=100, print_time_minutes=200).id,
        make_job(db, printer, filament, status="FAILED", failure_reason="Falló").id,
    ]
    change_prices(db, monkeypatch, printer, filament)
    set_clock(monkeypatch, LATER)
    return ids


def test_recalculate_all(db, engine, monkeypatch, three_jobs):  # AC-PRC-11
    assert job_service.recalculate_jobs(db) == 3
    rows = [stored_row(engine, job_id) for job_id in three_jobs]
    for row in rows:
        assert pick(row, SNAPSHOT_FIELDS)[2:] == (30000, 300, 1000000, 5000, 200, 0)
        assert pick(row, SNAPSHOT_FIELDS + COST_FIELDS) == current_costs(engine, row)
        assert row["updated_at"].replace(tzinfo=UTC) == LATER
    assert pick(rows[2], COST_FIELDS)[1:] == (None, None, None, None)

    set_clock(monkeypatch, datetime(2026, 3, 3, tzinfo=UTC))
    assert job_service.recalculate_jobs(db) == 0
    assert [stored_row(engine, job_id) for job_id in three_jobs] == rows
    assert_nothing_pending(db)


def test_recalculate_by_status(db, engine, three_jobs):  # AC-PRC-12
    before = [stored_row(engine, job_id) for job_id in three_jobs]
    assert job_service.recalculate_jobs(db, job_service.JobFilter(status="FAILED")) == 1
    after = [stored_row(engine, job_id) for job_id in three_jobs]
    assert after[:2] == before[:2]
    assert after[2]["filament_price_kg_snapshot"] == 30000
    assert after[2]["updated_at"].replace(tzinfo=UTC) == LATER

    assert job_service.recalculate_jobs(db, job_service.JobFilter(status="OK")) == 2


def test_recalculate_has_no_list_limit(db, engine, monkeypatch, printer, filament):
    # AC-PRC-13
    template = stored_row(engine, make_job(db, printer, filament).id)
    job_values = {f: template[f] for f in ROW_FIELDS if f != "id"}
    line_values = {
        f: v for f, v in template["lines"][0].items() if f not in ("id", "print_job_id")
    }
    for _ in range(200):
        copy = PrintJob(**job_values)
        copy.filament_lines = [PrintJobFilament(**line_values)]
        db.add(copy)
    db.commit()
    assert job_service.count_jobs(db) == 201
    change_prices(db, monkeypatch, printer, filament)

    assert job_service.recalculate_jobs(db) == 201


def test_recalculate_jobs_on_inactive_items(db, engine, monkeypatch, three_jobs):  # AC-PRC-11
    job = db.get(PrintJob, three_jobs[0])
    printer_service.deactivate_printer(db, job.printer_id)
    filament_service.deactivate_filament(db, job.filament_lines[0].filament_id)
    assert job_service.recalculate_jobs(db) == 3


def test_recalculate_is_all_or_nothing(db, engine, monkeypatch, three_jobs):  # AC-PRC-14
    before = [stored_row(engine, job_id) for job_id in three_jobs]
    real_costs = job_service._costs
    calls = []

    def costs_failing_on_second(*args, **kwargs):
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("boom")
        return real_costs(*args, **kwargs)

    monkeypatch.setattr(job_service, "_costs", costs_failing_on_second)
    with pytest.raises(RuntimeError, match="boom"):
        job_service.recalculate_jobs(db)
    assert_nothing_pending(db)
    assert [stored_row(engine, job_id) for job_id in three_jobs] == before


def test_recalculate_reads_variables_and_items_once(db, monkeypatch, three_jobs):
    # Spec §4.2: the variables row and `clock.now()` once per run; each item row once.
    counts = {"now": 0, "variables": 0, "printer": 0, "filament": 0}

    def counted(name, real):
        def wrapper(*args, **kwargs):
            counts[name] += 1
            return real(*args, **kwargs)

        return wrapper

    monkeypatch.setattr(clock, "now", counted("now", clock.now))
    monkeypatch.setattr(
        job_service, "get_variables", counted("variables", job_service.get_variables)
    )
    monkeypatch.setattr(job_service, "get_printer", counted("printer", job_service.get_printer))
    monkeypatch.setattr(
        job_service, "get_filament", counted("filament", job_service.get_filament)
    )
    assert job_service.recalculate_jobs(db) == 3
    assert counts == {"now": 1, "variables": 1, "printer": 1, "filament": 1}


def test_recalculate_log_line(db, caplog, monkeypatch, printer, filament):  # AC-PRC-15
    markers = ["MARKER-part-r7", "MARKER-notes-r8", "MARKER-reason-r9"]
    make_job(db, printer, filament, part_name=markers[0], notes=markers[1])
    make_job(
        db, printer, filament, part_name=markers[0], status="FAILED", failure_reason=markers[2]
    )
    change_prices(db, monkeypatch, printer, filament)
    caplog.set_level(logging.DEBUG)

    assert job_service.recalculate_jobs(db, job_service.JobFilter(status="FAILED")) == 1
    assert job_service.recalculate_jobs(db) == 1
    lines = [r for r in caplog.records if r.name == job_service.__name__]
    assert [(r.levelno, r.getMessage()) for r in lines] == [
        (logging.INFO, "Recalculated 1 print jobs (status filter: FAILED)"),
        (logging.INFO, "Recalculated 1 print jobs (status filter: all)"),
    ]
    assert_no_markers(caplog, markers)


def test_refresh_values_are_integers(db, engine, monkeypatch, three_jobs):
    job_service.recalculate_jobs(db)
    for job_id in three_jobs:
        row = stored_row(engine, job_id)
        values = pick(row, SNAPSHOT_FIELDS[2:] + COST_FIELDS)
        assert all(v is None or type(v) is int for v in values)
