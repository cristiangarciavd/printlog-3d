"""`services/print_job.py` (spec §3.1, §3.2, §4.2, §1.1 *Images*).

AC-JOB-01, 05 to 11, 14 to 21, 23, 25, 27, 33, 42; AC-PRC-01 (saved);
AC-DSH-01 to 03 (service); AC-LOG-01 (job save); AC-CAT-14 (#28).
"""

import io
import logging
from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from printlog.models import Filament, PrintJob, PrintJobFilament, Printer
from printlog.schemas.filament import FilamentCreate, FilamentUpdate
from printlog.schemas.print_job import PrintJobCreate, PrintJobUpdate
from printlog.schemas.printer import PrinterCreate, PrinterUpdate
from printlog.services import clock, storage
from printlog.services import filament as filament_service
from printlog.services import print_job as job_service
from printlog.services import printer as printer_service
from printlog.services.errors import DomainError, ErrorCode, NotFoundError
from printlog.services.pricing import JobState, compute_job_costs, round_up_100
from tests.helpers import assert_no_markers, current_variables, set_kwh

NOW = datetime(2026, 3, 1, 14, 37, 52, tzinfo=UTC)
ART = timezone(timedelta(hours=-3))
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
LINE_SNAPSHOT_FIELDS = ("filament_label_snapshot", "filament_price_kg_snapshot")
COST_FIELDS = ("production_cost", "price_2x", "price_3x", "price_4x", "price_5x")
ROW_FIELDS = tuple(c.key for c in inspect(PrintJob).columns)
LINE_FIELDS = tuple(c.key for c in inspect(PrintJobFilament).columns)


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    monkeypatch.setattr(clock, "now", lambda: NOW)


def set_clock(monkeypatch, value: datetime) -> None:
    monkeypatch.setattr(clock, "now", lambda: value)


def make_printer(db, name="Bambu Lab A1", power_watts=150, wear=100) -> Printer:
    data = PrinterCreate(name=name, power_watts=power_watts, spare_parts_cost=wear * 5000, useful_life_hours=5000)
    return printer_service.create_printer(db, data)


def make_filament(db, color="Negro", price=20000) -> Filament:
    data = FilamentCreate(brand="Grilon3", material="PLA", color=color, price_per_kg=price)
    return filament_service.create_filament(db, data)


@pytest.fixture
def printer(db) -> Printer:
    return make_printer(db)


@pytest.fixture
def filament(db) -> Filament:
    return make_filament(db)


def line(filament, grams=27.2) -> dict:
    """One `filaments` input line."""
    filament_id = filament.id if isinstance(filament, Filament) else filament
    return {"filament_id": filament_id, "grams_used": grams}


def job_input(printer, filament, grams_used=27.19, **overrides) -> PrintJobCreate:
    """A one-line job input (`filaments` in `overrides` replaces the line)."""
    data = {
        "part_name": "Engranaje",
        "printer_id": printer.id if isinstance(printer, Printer) else printer,
        "filaments": [line(filament, grams_used)],
        "print_time_minutes": 56,
        "status": "OK",
    }
    return PrintJobCreate(**{**data, **overrides})


def make_job(db, printer, filament, **overrides) -> PrintJob:
    return job_service.create_job(db, job_input(printer, filament, **overrides))


def stored_row(engine, job_id) -> dict | None:
    """The job as stored, read in a new session.

    The job columns, `lines` (every filament line's columns), and the first
    line's columns but `id` copied flat, for one-line assertions.
    """
    with Session(engine) as session:
        job = session.get(PrintJob, job_id)
        if job is None:
            return None
        lines = [{f: getattr(item, f) for f in LINE_FIELDS} for item in job.filament_lines]
        first = {k: v for k, v in lines[0].items() if k not in ("id", "print_job_id")}
        return {**{f: getattr(job, f) for f in ROW_FIELDS}, **first, "lines": lines}


def as_job(row: dict) -> SimpleNamespace:
    """A stored row as a job-like object (for `compute_job_costs(existing_job=...)`)."""
    return SimpleNamespace(
        **row, filament_lines=[SimpleNamespace(**item) for item in row["lines"]], supply_lines=[]
    )


def costs_of(job) -> tuple:
    """The snapshots (line ones from the first line) and costs of a job, row or `JobCosts`."""
    first = job.filament_lines[0] if hasattr(job, "filament_lines") else job
    return tuple(
        getattr(first if f in LINE_SNAPSHOT_FIELDS else job, f)
        for f in SNAPSHOT_FIELDS + COST_FIELDS
    )


def png_bytes(color=(200, 10, 10)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (40, 30), color).save(out, format="PNG")
    return out.getvalue()


def upload_files(settings) -> list[str]:
    folder = settings.upload_dir
    return sorted(p.name for p in folder.iterdir()) if folder.exists() else []


def assert_unchanged(db, engine, job_id, before) -> None:
    """After an error: nothing pending in the session, the stored row unchanged."""
    assert not db.new and not db.dirty and not db.deleted
    assert stored_row(engine, job_id) == before


# --- Create, defaults and the official example ----------------------------------


def test_official_example_saved(db, monkeypatch, printer, filament):  # AC-PRC-01
    set_kwh(150)
    job = make_job(db, printer, filament)
    db.expire_all()
    job = job_service.get_job(db, job.id)
    (stored_line,) = job.filament_lines
    assert stored_line.grams_used == Decimal("27.2")
    assert (stored_line.position, stored_line.filament_id) == (0, filament.id)
    assert costs_of(job) == (
        "Bambu Lab A1",
        "PLA Negro (Grilon3)",
        20000,
        150,
        500000,
        5000,
        150,
        0,
        659,
        1400,
        2000,
        2700,
        3300,
    )
    assert all(type(v) is int for v in costs_of(job)[2:])


def test_printed_at_defaults_to_now(db, printer, filament):  # AC-JOB-01
    job = make_job(db, printer, filament)
    db.expire_all()
    job = job_service.get_job(db, job.id)
    assert job.printed_at == datetime(2026, 3, 1, 14, 37, tzinfo=UTC)
    assert job.created_at == NOW
    assert job.updated_at == NOW


def test_printed_at_with_offset_read_back_in_utc(db, printer, filament):
    printed = datetime(2026, 3, 1, 10, 0, tzinfo=ART)
    job = make_job(db, printer, filament, printed_at=printed)
    db.expire_all()
    stored = job_service.get_job(db, job.id).printed_at
    assert stored == printed
    assert stored.utcoffset() == timedelta(0)
    assert stored == datetime(2026, 3, 1, 13, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("printed_at", "ok"),
    [
        (datetime(2026, 3, 1, 10, 30, 59, tzinfo=UTC), True),
        (datetime(2026, 3, 1, 10, 31, 0, tzinfo=UTC), False),
        (datetime(2026, 3, 1, 7, 31, 0, tzinfo=ART), False),
    ],
)
def test_printed_at_future_check(db, engine, monkeypatch, printer, filament, printed_at, ok):
    # AC-JOB-14
    set_clock(monkeypatch, datetime(2026, 3, 1, 10, 30, 45, tzinfo=UTC))
    if ok:
        job = make_job(db, printer, filament, printed_at=printed_at)
        assert stored_row(engine, job.id)["printed_at"] == datetime(
            2026, 3, 1, 10, 30, tzinfo=UTC
        )
        return
    with pytest.raises(DomainError) as exc:
        make_job(db, printer, filament, printed_at=printed_at)
    assert (exc.value.code, exc.value.field) == (ErrorCode.PRINTED_AT_IN_FUTURE, "printed_at")
    assert job_service.count_jobs(db) == 0


def test_printed_at_future_check_on_update(db, engine, monkeypatch, printer, filament):
    # AC-JOB-14
    job = make_job(db, printer, filament, printed_at=datetime(2026, 3, 1, 9, 0, tzinfo=UTC))
    set_clock(monkeypatch, datetime(2026, 3, 1, 10, 30, 45, tzinfo=UTC))
    before = stored_row(engine, job.id)
    with pytest.raises(DomainError) as exc:
        job_service.update_job(
            db, job.id, PrintJobUpdate(printed_at=datetime(2026, 3, 1, 10, 31, tzinfo=UTC))
        )
    assert exc.value.code == ErrorCode.PRINTED_AT_IN_FUTURE
    assert_unchanged(db, engine, job.id, before)
    job_service.update_job(
        db, job.id, PrintJobUpdate(printed_at=datetime(2026, 3, 1, 10, 30, 59, tzinfo=UTC))
    )
    assert stored_row(engine, job.id)["printed_at"] == datetime(2026, 3, 1, 10, 30, tzinfo=UTC)


# --- Catalog references --------------------------------------------------------


def test_missing_printer_on_create(db, filament):  # AC-JOB-15
    with pytest.raises(NotFoundError) as exc:
        make_job(db, 999, filament)
    assert (exc.value.resource, exc.value.loc) == ("printer", "printer_id")


def test_missing_filament_on_create(db, printer):
    with pytest.raises(NotFoundError) as exc:
        make_job(db, printer, 999)
    assert (exc.value.resource, exc.value.loc, exc.value.index) == ("filament", "filament_id", 0)


def test_inactive_printer_on_create(db, printer, filament):  # AC-JOB-16
    printer_service.deactivate_printer(db, printer.id)
    with pytest.raises(DomainError) as exc:
        make_job(db, printer, filament)
    assert (exc.value.code, exc.value.field) == (ErrorCode.INACTIVE_PRINTER, "printer_id")
    assert job_service.count_jobs(db) == 0


def test_inactive_filament_on_create(db, printer, filament):  # AC-JOB-16
    filament_service.deactivate_filament(db, filament.id)
    with pytest.raises(DomainError) as exc:
        make_job(db, printer, filament)
    assert (exc.value.code, exc.value.field, exc.value.index) == (
        ErrorCode.INACTIVE_FILAMENT,
        "filament_id",
        0,
    )


def test_check_order_missing_printer_first(db, filament):  # AC-JOB-33
    filament_service.deactivate_filament(db, filament.id)
    with pytest.raises(NotFoundError) as exc:
        make_job(db, 999, filament)
    assert exc.value.loc == "printer_id"


def test_check_order_both_inactive(db, printer, filament):  # AC-JOB-33
    printer_service.deactivate_printer(db, printer.id)
    filament_service.deactivate_filament(db, filament.id)
    with pytest.raises(DomainError) as exc:
        make_job(db, printer, filament)
    assert exc.value.code == ErrorCode.INACTIVE_PRINTER


def test_check_order_catalog_before_future_and_reason(db, monkeypatch, printer, filament):
    filament_service.deactivate_filament(db, filament.id)
    future = datetime(2027, 1, 1, tzinfo=UTC)
    with pytest.raises(DomainError) as exc:
        make_job(db, printer, filament, status="FAILED", printed_at=future)
    assert exc.value.code == ErrorCode.INACTIVE_FILAMENT
    filament_service.reactivate_filament(db, filament.id)
    with pytest.raises(DomainError) as exc:
        make_job(db, printer, filament, status="FAILED", printed_at=future)
    assert exc.value.code == ErrorCode.PRINTED_AT_IN_FUTURE


def test_unchanged_inactive_printer_allowed_on_update(db, engine, printer, filament):
    # AC-JOB-17
    job = make_job(db, printer, filament)
    printer_service.deactivate_printer(db, printer.id)
    filament_service.deactivate_filament(db, filament.id)
    job_service.update_job(db, job.id, PrintJobUpdate(filaments=[line(filament, 30)]))
    assert stored_row(engine, job.id)["grams_used"] == Decimal("30.0")


def test_change_to_inactive_printer_rejected(db, engine, printer, filament):  # AC-JOB-20
    job = make_job(db, printer, filament)
    other = make_printer(db, name="Ender 3")
    printer_service.deactivate_printer(db, other.id)
    before = stored_row(engine, job.id)
    with pytest.raises(DomainError) as exc:
        job_service.update_job(db, job.id, PrintJobUpdate(printer_id=other.id))
    assert (exc.value.code, exc.value.field) == (ErrorCode.INACTIVE_PRINTER, "printer_id")
    assert_unchanged(db, engine, job.id, before)


def test_change_to_inactive_filament_rejected(db, engine, printer, filament):
    job = make_job(db, printer, filament)
    other = make_filament(db, color="Blanco")
    filament_service.deactivate_filament(db, other.id)
    before = stored_row(engine, job.id)
    with pytest.raises(DomainError) as exc:
        job_service.update_job(db, job.id, PrintJobUpdate(filaments=[line(other)]))
    assert (exc.value.code, exc.value.field) == (ErrorCode.INACTIVE_FILAMENT, "filament_id")
    assert_unchanged(db, engine, job.id, before)


@pytest.mark.parametrize("field", ["printer_id", "filament_id"])
def test_change_to_missing_item_on_update(db, engine, printer, filament, field):
    job = make_job(db, printer, filament)
    before = stored_row(engine, job.id)
    if field == "printer_id":
        data = PrintJobUpdate(printer_id=999)
    else:
        data = PrintJobUpdate(filaments=[line(999)])
    with pytest.raises(NotFoundError) as exc:
        job_service.update_job(db, job.id, data)
    assert exc.value.loc == field
    assert_unchanged(db, engine, job.id, before)


# --- Merged state and failure_reason -------------------------------------------


@pytest.mark.parametrize("reason", [None, "   "])
def test_failed_needs_reason_on_create(db, printer, filament, reason):  # AC-JOB-05
    overrides = {"status": "FAILED"} | ({} if reason is None else {"failure_reason": reason})
    with pytest.raises(DomainError) as exc:
        make_job(db, printer, filament, **overrides)
    assert (exc.value.code, exc.value.field) == (
        ErrorCode.FAILURE_REASON_REQUIRED,
        "failure_reason",
    )
    assert job_service.count_jobs(db) == 0


@pytest.mark.parametrize("reason", [None, "   "])
def test_failed_job_reason_cannot_be_cleared(db, engine, printer, filament, reason):
    # AC-JOB-05 on update
    job = make_job(db, printer, filament, status="FAILED", failure_reason="warping")
    before = stored_row(engine, job.id)
    with pytest.raises(DomainError) as exc:
        job_service.update_job(db, job.id, PrintJobUpdate(failure_reason=reason))
    assert (exc.value.code, exc.value.field) == (
        ErrorCode.FAILURE_REASON_REQUIRED,
        "failure_reason",
    )
    assert_unchanged(db, engine, job.id, before)


def test_failed_job_stored_with_trimmed_reason(db, printer, filament):  # AC-JOB-06
    job = make_job(db, printer, filament, status="FAILED", failure_reason="  warping  ")
    db.expire_all()
    job = job_service.get_job(db, job.id)
    assert job.failure_reason == "warping"
    assert job.production_cost == 659
    assert (job.price_2x, job.price_3x, job.price_4x, job.price_5x) == (None, None, None, None)


def test_ok_job_drops_reason(db, printer, filament):  # AC-JOB-07
    job = make_job(db, printer, filament, failure_reason="x")
    db.expire_all()
    assert job_service.get_job(db, job.id).failure_reason is None


def test_patch_status_failed_without_reason(db, engine, printer, filament):  # AC-JOB-08
    job = make_job(db, printer, filament)
    before = stored_row(engine, job.id)
    with pytest.raises(DomainError) as exc:
        job_service.update_job(db, job.id, PrintJobUpdate(status="FAILED"))
    assert exc.value.code == ErrorCode.FAILURE_REASON_REQUIRED
    assert_unchanged(db, engine, job.id, before)
    # The session holds no half edit: the next call commits only its own change.
    job_service.update_job(db, job.id, PrintJobUpdate(notes="n"))
    after = stored_row(engine, job.id)
    assert after == {**before, "notes": "n", "updated_at": NOW}


def test_patch_status_failed_with_reason(db, engine, monkeypatch, printer, filament):
    # AC-JOB-09
    job = make_job(db, printer, filament)
    filament_service.update_filament(db, filament.id, FilamentUpdate(price_per_kg=99999))
    set_kwh(999)
    job_service.update_job(
        db,
        job.id,
        PrintJobUpdate(status="FAILED", failure_reason=" capa ", filaments=[line(filament, 54.4)]),
    )
    row = stored_row(engine, job.id)
    assert (row["status"], row["failure_reason"]) == ("FAILED", "capa")
    # Same snapshots: 1088 filament + 21 energy + 93.33 wear, ceil -> 1203.
    assert row["filament_price_kg_snapshot"] == 20000
    assert row["kwh_cost_snapshot"] == 150
    assert row["production_cost"] == 1088 + 659 - 544
    assert (row["price_2x"], row["price_3x"], row["price_4x"]) == (None, None, None)


def test_patch_status_ok_drops_reason(db, engine, printer, filament):  # AC-JOB-10
    job = make_job(db, printer, filament, status="FAILED", failure_reason="warping")
    job_service.update_job(
        db, job.id, PrintJobUpdate(status="OK", failure_reason="x", print_time_minutes=112)
    )
    row = stored_row(engine, job.id)
    assert row["failure_reason"] is None
    expected = compute_job_costs(
        JobState(((filament.id, Decimal("27.2")),), 112, "OK", printer.id, ()),
        None,
        printer,
        {filament.id: filament}, {},
        current_variables(),
    )
    assert row["production_cost"] == expected.production_cost
    assert (row["price_2x"], row["price_3x"], row["price_4x"]) == (
        round_up_100(expected.production_cost * 2),
        round_up_100(expected.production_cost * 3),
        round_up_100(expected.production_cost * 4),
    )


def test_validate_job_state():
    assert job_service.validate_job_state({"status": "OK", "failure_reason": "x"}) is None
    assert (
        job_service.validate_job_state({"status": "FAILED", "failure_reason": " a "}) == "a"
    )
    with pytest.raises(DomainError):
        job_service.validate_job_state({"status": "FAILED", "failure_reason": None})


# --- No-op, timestamps, notes ----------------------------------------------------


def test_empty_patch_writes_nothing(db, engine, monkeypatch, printer, filament):  # AC-JOB-11
    job = make_job(db, printer, filament)
    before = stored_row(engine, job.id)
    set_clock(monkeypatch, NOW + timedelta(hours=1))
    job_service.update_job(db, job.id, PrintJobUpdate())
    job_service.update_job(db, job.id, PrintJobUpdate(), image_intent="remove")
    assert stored_row(engine, job.id) == before


def test_real_update_sets_updated_at_only(db, engine, monkeypatch, printer, filament):
    job = make_job(db, printer, filament)
    later = NOW + timedelta(hours=1)
    set_clock(monkeypatch, later)
    job_service.update_job(db, job.id, PrintJobUpdate(part_name="Tapa"))
    row = stored_row(engine, job.id)
    assert (row["part_name"], row["created_at"], row["updated_at"]) == ("Tapa", NOW, later)


def test_notes_cleared(db, engine, printer, filament):  # AC-JOB-23
    job = make_job(db, printer, filament, notes="   ")
    assert stored_row(engine, job.id)["notes"] is None
    for value in ("", None):
        job_service.update_job(db, job.id, PrintJobUpdate(notes="algo"))
        assert stored_row(engine, job.id)["notes"] == "algo"
        job_service.update_job(db, job.id, PrintJobUpdate(notes=value))
        assert stored_row(engine, job.id)["notes"] is None


# --- Snapshots -----------------------------------------------------------------


def test_old_snapshots_kept_on_edit(db, engine, monkeypatch, printer, filament):  # AC-JOB-21
    job = make_job(db, printer, filament)
    filament_service.update_filament(db, filament.id, FilamentUpdate(price_per_kg=40000))
    set_kwh(300)
    before = stored_row(engine, job.id)

    job_service.update_job(db, job.id, PrintJobUpdate(notes="n", part_name="Tapa"))
    row = stored_row(engine, job.id)
    assert costs_of(as_job(row)) == costs_of(as_job(before))

    job_service.update_job(db, job.id, PrintJobUpdate(print_time_minutes=112))
    row = stored_row(engine, job.id)
    assert tuple(row[f] for f in SNAPSHOT_FIELDS) == tuple(before[f] for f in SNAPSHOT_FIELDS)
    # Old rates: 544 filament + 42 energy + 186.67 wear, ceil -> 773.
    expected = compute_job_costs(
        JobState(((filament.id, Decimal("27.2")),), 112, "OK", printer.id, ()),
        as_job(before),
        printer,
        {filament.id: filament}, {},
        current_variables(),
    )
    assert row["production_cost"] == expected.production_cost == 773


@pytest.mark.parametrize("swap", [False, True])
def test_changing_one_item_recaptures_all_six(db, engine, monkeypatch, swap):  # AC-JOB-18
    printer = make_printer(db)
    filament = make_filament(db)
    job = make_job(db, printer, filament)
    printer_service.update_printer(
        db, printer.id, PrinterUpdate(name="A1 mod", power_watts=300, spare_parts_cost=1000000, useful_life_hours=5000)
    )
    filament_service.update_filament(
        db, filament.id, FilamentUpdate(color="Gris", price_per_kg=30000)
    )
    set_kwh(200)
    if not swap:
        printer_service.deactivate_printer(db, printer.id)
        other = make_filament(db, color="Blanco", price=25000)
        job_service.update_job(db, job.id, PrintJobUpdate(filaments=[line(other)]))
        expected = ("A1 mod", "PLA Blanco (Grilon3)", 25000, 300, 1000000, 5000, 200, 0)
    else:
        filament_service.deactivate_filament(db, filament.id)
        other = make_printer(db, name="Ender 3", power_watts=350, wear=50)
        job_service.update_job(db, job.id, PrintJobUpdate(printer_id=other.id))
        expected = ("Ender 3", "PLA Gris (Grilon3)", 30000, 350, 250000, 5000, 200, 0)
    row = stored_row(engine, job.id)
    assert tuple(row[f] for f in SNAPSHOT_FIELDS) == expected


def test_change_to_active_printer_recalculates(db, engine, printer, filament):  # AC-JOB-19
    job = make_job(db, printer, filament)
    other = make_printer(db, name="Ender 3", power_watts=300, wear=200)
    job_service.update_job(db, job.id, PrintJobUpdate(printer_id=other.id))
    row = stored_row(engine, job.id)
    assert tuple(row[f] for f in SNAPSHOT_FIELDS) == (
        "Ender 3",
        "PLA Negro (Grilon3)",
        20000,
        300,
        1000000,
        5000,
        150,
        0,
    )
    # 544 filament + 42 energy + 186.67 wear -> 773 (ceil); 4x raw 3092 -> 3100.
    assert (row["production_cost"], row["price_4x"]) == (773, 3100)


def _expected_costs(row, existing, printer, filaments, variables):
    state = JobState(
        tuple((item["filament_id"], item["grams_used"]) for item in row["lines"]),
        row["print_time_minutes"],
        row["status"],
        row["printer_id"],
        (),
    )
    return compute_job_costs(state, existing, printer, filaments, {}, variables)


@pytest.mark.parametrize(
    "case", ["create", "edit_same_items", "edit_changed_item", "edit_refresh"]
)
def test_preview_equals_saved(db, engine, monkeypatch, case):  # AC-JOB-27
    printer = make_printer(db)
    filament = make_filament(db)
    job = make_job(db, printer, filament, status="OK", grams_used=13.37, print_time_minutes=91)
    existing = None
    if case != "create":
        before = as_job(stored_row(engine, job.id))
        printer_service.update_printer(db, printer.id, PrinterUpdate(power_watts=999))
        set_kwh(777)
        if case == "edit_same_items":
            data = PrintJobUpdate(filaments=[line(filament, 101.01)], print_time_minutes=1234)
        elif case == "edit_refresh":
            data = PrintJobUpdate(filaments=[line(filament, 101.01)])
        else:
            other = make_filament(db, color="Rojo", price=33333)
            data = PrintJobUpdate(filaments=[line(other, 101.01)])
        refresh = case == "edit_refresh"
        existing = None if refresh else before
        job_service.update_job(db, job.id, data, refresh_snapshots=refresh)
    row = stored_row(engine, job.id)
    preview_printer = db.get(Printer, row["printer_id"])
    preview_filament = db.get(Filament, row["filament_id"])
    variables = current_variables()
    filaments = {preview_filament.id: preview_filament}
    expected = _expected_costs(row, existing, preview_printer, filaments, variables)
    assert costs_of(as_job(row)) == costs_of(expected)


def test_catalog_edits_keep_job_snapshots(db, engine, printer, filament):  # AC-CAT-14, #28
    job = make_job(db, printer, filament)
    before = costs_of(as_job(stored_row(engine, job.id)))
    assert before[1:3] == ("PLA Negro (Grilon3)", 20000)

    filament_service.update_filament(
        db, filament.id, FilamentUpdate(color="Blanco", price_per_kg=35000)
    )
    printer_service.update_printer(
        db, printer.id, PrinterUpdate(name="Otra", power_watts=9000, spare_parts_cost=4995000, useful_life_hours=5000)
    )
    printer_service.deactivate_printer(db, printer.id)
    filament_service.deactivate_filament(db, filament.id)

    row = stored_row(engine, job.id)
    assert costs_of(as_job(row)) == before
    assert row["filament_label_snapshot"] == "PLA Negro (Grilon3)"
    assert row["filament_price_kg_snapshot"] == 20000
    assert row["printer_name_snapshot"] == "Bambu Lab A1"
    assert row["printer_power_watts_snapshot"] == 150
    assert row["printer_spare_parts_cost_snapshot"] == 500000
    assert row["printer_useful_life_hours_snapshot"] == 5000
    assert (row["production_cost"], row["price_2x"], row["price_3x"], row["price_4x"]) == (
        659,
        1400,
        2000,
        2700,
    )


# --- Images --------------------------------------------------------------------


def test_create_with_image(db, engine, settings, printer, filament):
    job = job_service.create_job(db, job_input(printer, filament), "replace", png_bytes())
    path = stored_row(engine, job.id)["image_path"]
    assert path is not None
    assert upload_files(settings) == [path]


@pytest.mark.parametrize("intent", ["keep", "remove"])
def test_create_without_image(db, engine, settings, printer, filament, intent):
    job = job_service.create_job(db, job_input(printer, filament), intent)
    assert stored_row(engine, job.id)["image_path"] is None
    assert upload_files(settings) == []


def test_replace_keep_remove_image(db, engine, monkeypatch, settings, printer, filament):
    job = job_service.create_job(db, job_input(printer, filament), "replace", png_bytes())
    first = job.image_path

    later = NOW + timedelta(hours=1)
    set_clock(monkeypatch, later)
    before = stored_row(engine, job.id)
    job_service.update_job(db, job.id, PrintJobUpdate(), "replace", png_bytes((0, 0, 255)))
    row = stored_row(engine, job.id)
    second = row["image_path"]
    assert second not in (None, first)
    assert upload_files(settings) == [second]
    # Image-only update: snapshots and costs kept, `updated_at` set.
    assert costs_of(as_job(row)) == costs_of(as_job(before))
    assert row["updated_at"] == later

    job_service.update_job(db, job.id, PrintJobUpdate(notes="n"), "keep")
    assert stored_row(engine, job.id)["image_path"] == second
    assert upload_files(settings) == [second]

    job_service.update_job(db, job.id, PrintJobUpdate(), "remove")
    assert stored_row(engine, job.id)["image_path"] is None
    assert upload_files(settings) == []


def test_invalid_image_on_create(db, settings, printer, filament):
    with pytest.raises(DomainError) as exc:
        job_service.create_job(db, job_input(printer, filament), "replace", b"not an image")
    assert (exc.value.code, exc.value.field) == (ErrorCode.INVALID_IMAGE, "image")
    assert job_service.count_jobs(db) == 0
    assert upload_files(settings) == []


def test_invalid_image_on_update(db, engine, settings, printer, filament):
    job = job_service.create_job(db, job_input(printer, filament), "replace", png_bytes())
    before = stored_row(engine, job.id)
    with pytest.raises(DomainError) as exc:
        job_service.update_job(
            db, job.id, PrintJobUpdate(part_name="Tapa"), "replace", b"not an image"
        )
    assert exc.value.code == ErrorCode.INVALID_IMAGE
    assert_unchanged(db, engine, job.id, before)
    assert upload_files(settings) == [before["image_path"]]


def test_domain_error_before_image_processing(db, monkeypatch, settings, printer, filament):
    def fail(data):
        raise AssertionError("image processed before the checks")

    monkeypatch.setattr(storage, "process_image", fail)
    with pytest.raises(DomainError) as exc:
        job_service.create_job(
            db, job_input(printer, filament, status="FAILED"), "replace", png_bytes()
        )
    assert exc.value.code == ErrorCode.FAILURE_REASON_REQUIRED


def _failing_commit(db, monkeypatch):
    def fail():
        raise RuntimeError("disk full")

    monkeypatch.setattr(db, "commit", fail)


def test_failed_commit_on_create_deletes_new_file(
    db, engine, monkeypatch, settings, printer, filament
):
    _failing_commit(db, monkeypatch)
    with pytest.raises(RuntimeError):
        job_service.create_job(db, job_input(printer, filament), "replace", png_bytes())
    assert upload_files(settings) == []
    assert not db.new and not db.dirty
    with Session(engine) as session:
        assert session.query(PrintJob).count() == 0


def test_failed_commit_on_update_deletes_new_file(
    db, engine, monkeypatch, settings, printer, filament
):
    job = job_service.create_job(db, job_input(printer, filament), "replace", png_bytes())
    before = stored_row(engine, job.id)
    _failing_commit(db, monkeypatch)
    with pytest.raises(RuntimeError):
        job_service.update_job(db, job.id, PrintJobUpdate(notes="n"), "replace", png_bytes())
    assert upload_files(settings) == [before["image_path"]]
    assert_unchanged(db, engine, job.id, before)


# --- Get, delete, ids ------------------------------------------------------------


def test_missing_job(db, printer, filament):
    for call in (
        lambda: job_service.get_job(db, 1),
        lambda: job_service.update_job(db, 1, PrintJobUpdate(notes="n")),
        lambda: job_service.delete_job(db, 1),
    ):
        with pytest.raises(NotFoundError) as exc:
            call()
        assert (exc.value.resource, exc.value.loc) == ("print_job", "job_id")


def test_delete_removes_row_and_file(db, engine, settings, printer, filament):
    job = job_service.create_job(db, job_input(printer, filament), "replace", png_bytes())
    job_service.delete_job(db, job.id)
    assert stored_row(engine, job.id) is None
    assert upload_files(settings) == []


def test_delete_without_image(db, engine, printer, filament):
    job = make_job(db, printer, filament)
    job_service.delete_job(db, job.id)
    assert stored_row(engine, job.id) is None


def test_delete_file_failure_only_warns(
    db, engine, monkeypatch, caplog, settings, printer, filament
):  # AC-JOB-25
    job = job_service.create_job(db, job_input(printer, filament), "replace", png_bytes())

    def fail_unlink(self, *args, **kwargs):
        raise PermissionError("locked")

    monkeypatch.setattr(Path, "unlink", fail_unlink)
    caplog.set_level(logging.DEBUG)
    job_service.delete_job(db, job.id)
    assert stored_row(engine, job.id) is None
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert [r.name for r in warnings] == ["printlog.services.storage"]


def test_deleted_ids_not_reused(db, printer, filament):  # AC-JOB-42
    ids = [make_job(db, printer, filament).id for _ in range(5)]
    assert ids == [1, 2, 3, 4, 5]
    job_service.delete_job(db, 5)
    assert make_job(db, printer, filament).id == 6
    with pytest.raises(NotFoundError) as exc:
        job_service.update_job(db, 5, PrintJobUpdate(notes="n"))
    assert exc.value.loc == "job_id"


# --- List and count --------------------------------------------------------------


def _seed(db, printer, filament, specs) -> None:
    """Insert rows directly (one commit); `specs` is a list of (status, printed_at)."""
    for status, printed_at in specs:
        job = PrintJob(
            part_name="P",
            printer_id=printer.id,
            print_time_minutes=1,
            status=status,
            failure_reason="r" if status == "FAILED" else None,
            printed_at=printed_at,
            printer_name_snapshot="x",
            printer_power_watts_snapshot=1,
            printer_spare_parts_cost_snapshot=1,
            printer_useful_life_hours_snapshot=1,
            kwh_cost_snapshot=1,
            error_margin_percent_snapshot=0,
            production_cost=1,
            supplies_cost=0,
            labour_cost=0,
            total_cost=1,
            created_at=NOW,
            updated_at=NOW,
        )
        job.filament_lines = [
            PrintJobFilament(
                position=0,
                filament_id=filament.id,
                grams_used=Decimal("1.0"),
                filament_label_snapshot="y",
                filament_material_snapshot="m",
                filament_color_snapshot="c",
                filament_brand_snapshot="b",
                filament_price_kg_snapshot=1,
            )
        ]
        db.add(job)
    db.commit()


def test_list_order(db, printer, filament):  # AC-DSH-01
    t = datetime(2026, 2, 1, 10, 0, tzinfo=UTC)
    day, minute = timedelta(days=1), timedelta(minutes=1)
    specs = [("OK", t), ("FAILED", t), ("OK", t - day), ("OK", t + minute)]
    _seed(db, printer, filament, specs)
    jobs = job_service.list_jobs(db)
    assert [j.id for j in jobs] == [4, 2, 1, 3]
    assert {j.status for j in jobs} == {"OK", "FAILED"}


def test_list_limit_and_count(db, printer, filament):  # AC-DSH-02
    t = datetime(2026, 2, 1, tzinfo=UTC)
    _seed(db, printer, filament, [("OK", t + timedelta(minutes=i)) for i in range(201)])
    jobs = job_service.list_jobs(db)
    assert len(jobs) == 200
    assert jobs[0].id == 201
    assert job_service.count_jobs(db) == 201


def test_list_and_count_by_status(db, printer, filament):  # AC-DSH-03
    t = datetime(2026, 2, 1, tzinfo=UTC)
    _seed(db, printer, filament, [("FAILED", t)] * 250 + [("OK", t)] * 10)
    assert len(job_service.list_jobs(db, status="FAILED")) == 200
    assert job_service.count_jobs(db, status="FAILED") == 250
    assert len(job_service.list_jobs(db, status="OK")) == 10
    assert job_service.count_jobs(db, status="OK") == 10
    assert job_service.count_jobs(db) == 260


# --- No customer data in logs ----------------------------------------------------


def test_no_markers_in_logs_on_job_save(db, caplog, settings, printer, filament):  # AC-LOG-01
    caplog.set_level(logging.DEBUG)
    markers = ["MARKER-part-k3", "MARKER-notes-p8", "MARKER-reason-z1", "MARKER-reason-w4"]
    job = job_service.create_job(
        db,
        job_input(
            printer,
            filament,
            part_name=markers[0],
            notes=markers[1],
            status="FAILED",
            failure_reason=markers[2],
        ),
        "replace",
        png_bytes(),
    )
    data = PrintJobUpdate(failure_reason=markers[3], notes=markers[1] + "2")
    job_service.update_job(db, job.id, data)
    with pytest.raises(DomainError):
        data = PrintJobUpdate(failure_reason="  ", part_name=markers[0] + "x")
        job_service.update_job(db, job.id, data)
    with pytest.raises(DomainError):
        make_job(db, printer, filament, part_name=markers[0], status="FAILED", notes=markers[1])
    job_service.delete_job(db, job.id)
    assert any(r.name.startswith("printlog") for r in caplog.records)
    assert_no_markers(caplog, markers)
