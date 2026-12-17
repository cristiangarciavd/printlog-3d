"""Jobs with several filament lines through the service (decision D26, #92).

AC-PRC-16 to -18, -24 (filament part), -25, -26, -30 (filament part),
AC-PRC-11 (multi-line); AC-JOB-18 (reworded), -52 to -54, -70 (filament
part); AC-DB-13 through `delete_job`. *Preview = saved* (spec §7): the
"preview" is `compute_job_costs()` with the modal's plain copies of the job
and the catalog rows (`ui/job_form.py`), the "saved" values are the stored
job's.
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from printlog.models import Filament, PrintJob, PrintJobFilament, Printer
from printlog.schemas.filament import FilamentCreate, FilamentUpdate
from printlog.schemas.print_job import PrintJobCreate, PrintJobUpdate
from printlog.schemas.printer import PrinterCreate, PrinterUpdate
from printlog.services import clock
from printlog.services import filament as filament_service
from printlog.services import print_job as job_service
from printlog.services import printer as printer_service
from printlog.services.errors import DomainError, ErrorCode, NotFoundError
from printlog.services.pricing import JobState, compute_job_costs
from printlog.ui.job_form import FilamentOption, LoadedJob, PrinterOption

from tests.helpers import current_variables, set_kwh

NOW = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
LATER = NOW + timedelta(hours=2)
JOB_FIELDS = (
    "printer_name_snapshot",
    "printer_power_watts_snapshot",
    "printer_spare_parts_cost_snapshot",
    "printer_useful_life_hours_snapshot",
    "kwh_cost_snapshot",
    "error_margin_percent_snapshot",
    "production_cost",
    "price_2x",
    "price_3x",
    "price_4x",
    "price_5x",
    "supplies_cost",
    "labour_cost",
    "total_cost",
)
LINE_FIELDS = (
    "position",
    "filament_id",
    "grams_used",
    "filament_label_snapshot",
    "filament_material_snapshot",
    "filament_color_snapshot",
    "filament_brand_snapshot",
    "filament_price_kg_snapshot",
)


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    set_clock(monkeypatch, NOW)


def set_clock(monkeypatch, value: datetime) -> None:
    monkeypatch.setattr(clock, "now", lambda: value)


def make_printer(db, name="Bambu Lab A1", power_watts=150, wear=100) -> Printer:
    data = PrinterCreate(name=name, power_watts=power_watts, spare_parts_cost=wear * 5000, useful_life_hours=5000)
    return printer_service.create_printer(db, data)


def make_filament(db, color="Negro", price=20000, material="PLA", brand="Grilon3") -> Filament:
    data = FilamentCreate(brand=brand, material=material, color=color, price_per_kg=price)
    return filament_service.create_filament(db, data)


def lines(*pairs) -> list[dict]:
    return [{"filament_id": f.id if isinstance(f, Filament) else f, "grams_used": g} for f, g in pairs]


def job_input(printer, filament_lines, **overrides) -> PrintJobCreate:
    data = {
        "part_name": "Engranaje",
        "printer_id": printer.id if isinstance(printer, Printer) else printer,
        "filaments": filament_lines,
        "print_time_minutes": 56,
        "status": "OK",
    }
    return PrintJobCreate(**{**data, **overrides})


def stored(engine, job_id) -> tuple[dict, list[dict]]:
    """The stored cost columns (and `updated_at`) and lines, read in a new session."""
    with Session(engine) as session:
        job = session.get(PrintJob, job_id)
        values = {name: getattr(job, name) for name in (*JOB_FIELDS, "updated_at")}
        rows = [{name: getattr(line, name) for name in LINE_FIELDS} for line in job.filament_lines]
        return values, rows


def line_ids(engine, job_id) -> list[int]:
    with Session(engine) as session:
        return [line.id for line in session.get(PrintJob, job_id).filament_lines]


def count_lines(db) -> int:
    return db.scalar(select(func.count()).select_from(PrintJobFilament))


@pytest.fixture
def e2(db, monkeypatch):
    """E2 (§4.3): the official job plus `PLA Glow (Grilon3)` at 35000/kg, 10,5 g."""
    set_kwh(150)
    printer = make_printer(db)
    negro = make_filament(db)
    glow = make_filament(db, color="Glow", price=35000)
    job = job_service.create_job(
        db, job_input(printer, lines((negro, 27.19), (glow, 10.5)))
    )
    return job.id, printer, negro, glow


# --- Worked examples (§4.3) -------------------------------------------------------


def test_e1_line_snapshots(db, engine, monkeypatch):  # AC-PRC-01, AC-PRC-16
    set_kwh(150)
    printer, negro = make_printer(db), make_filament(db)
    job = job_service.create_job(db, job_input(printer, lines((negro, 27.19))))
    values, rows = stored(engine, job.id)
    assert rows == [
        {
            "position": 0,
            "filament_id": negro.id,
            "grams_used": Decimal("27.2"),
            "filament_label_snapshot": "PLA Negro (Grilon3)",
            "filament_material_snapshot": "PLA",
            "filament_color_snapshot": "Negro",
            "filament_brand_snapshot": "Grilon3",
            "filament_price_kg_snapshot": 20000,
        }
    ]
    assert [values[f] for f in JOB_FIELDS] == [
        "Bambu Lab A1", 150, 500000, 5000, 150, 0, 659, 1400, 2000, 2700, 3300, 0, 0, 659
    ]


def test_e2_two_lines(engine, e2):  # AC-PRC-17
    job_id, _, negro, glow = e2
    values, rows = stored(engine, job_id)
    assert [values[f] for f in JOB_FIELDS[6:]] == [1026, 2100, 3100, 4200, 5200, 0, 0, 1026]
    assert [(r["position"], r["filament_id"], r["grams_used"]) for r in rows] == [
        (0, negro.id, Decimal("27.2")),
        (1, glow.id, Decimal("10.5")),
    ]
    assert rows[1]["filament_label_snapshot"] == "PLA Glow (Grilon3)"


def test_e3_one_ceiling(db, engine, monkeypatch):  # AC-PRC-18
    set_kwh(0)
    printer = make_printer(db, power_watts=1, wear=0)
    one, two = make_filament(db, price=1000), make_filament(db, color="Blanco", price=1000)
    job = job_service.create_job(
        db, job_input(printer, lines((one, 0.5), (two, 0.5)), print_time_minutes=1)
    )
    assert stored(engine, job.id)[0]["production_cost"] == 1


def test_e9_sixteen_distinct_filaments_at_the_bounds(db, engine, monkeypatch):  # AC-PRC-24
    set_kwh(10000)
    printer = make_printer(db, power_watts=10000, wear=100000)
    filaments = [make_filament(db, color=f"C{i}", price=2_000_000) for i in range(16)]
    job = job_service.create_job(
        db,
        job_input(printer, lines(*((f, 5000) for f in filaments)), print_time_minutes=20160),
    )
    values, rows = stored(engine, job.id)
    assert len(rows) == 16
    assert values["production_cost"] == 227_200_000
    assert values["price_4x"] == 908_800_000  # no supplies until #96
    assert values["price_4x"] < 2_147_483_647


# --- Check order and line errors (§3.2) --------------------------------------------


def test_duplicate_filament_on_the_later_line(db):  # AC-JOB-52, AC-JOB-70, AC-ERR-04
    printer, one, two = make_printer(db), make_filament(db), make_filament(db, color="Glow")
    with pytest.raises(DomainError) as exc:
        job_service.create_job(db, job_input(printer, lines((one, 1), (one, 2), (two, 3))))
    assert (exc.value.code, exc.value.field, exc.value.index) == (
        ErrorCode.DUPLICATE_FILAMENT,
        "filament_id",
        1,
    )
    assert job_service.count_jobs(db) == 0
    assert count_lines(db) == 0


def test_inactive_filament_rules_on_edit(db, engine):  # AC-JOB-53
    printer, one = make_printer(db), make_filament(db)
    job = job_service.create_job(db, job_input(printer, lines((one, 10))))
    other = make_filament(db, color="Glow")
    filament_service.deactivate_filament(db, one.id)
    filament_service.deactivate_filament(db, other.id)

    job_service.update_job(db, job.id, PrintJobUpdate(filaments=lines((one, 12))))
    assert stored(engine, job.id)[1][0]["grams_used"] == Decimal("12.0")

    before = stored(engine, job.id)
    with pytest.raises(DomainError) as exc:
        job_service.update_job(db, job.id, PrintJobUpdate(filaments=lines((one, 12), (other, 1))))
    assert (exc.value.code, exc.value.index) == (ErrorCode.INACTIVE_FILAMENT, 1)
    assert stored(engine, job.id) == before
    assert not db.new and not db.dirty and not db.deleted


def test_inactive_filament_on_create_names_its_line(db):
    printer, one, two = make_printer(db), make_filament(db), make_filament(db, color="Glow")
    filament_service.deactivate_filament(db, two.id)
    with pytest.raises(DomainError) as exc:
        job_service.create_job(db, job_input(printer, lines((one, 1), (two, 1))))
    assert (exc.value.code, exc.value.field, exc.value.index) == (
        ErrorCode.INACTIVE_FILAMENT,
        "filament_id",
        1,
    )


def test_check_order_printer_then_lines(db):  # AC-JOB-54
    printer, one = make_printer(db), make_filament(db)
    bad_lines = lines((one, 1), (999, 1), (one, 1))
    with pytest.raises(NotFoundError) as exc:
        job_service.create_job(db, job_input(999, bad_lines))
    assert (exc.value.loc, exc.value.index) == ("printer_id", None)
    with pytest.raises(NotFoundError) as exc:
        job_service.create_job(db, job_input(printer, bad_lines))
    assert (exc.value.resource, exc.value.loc, exc.value.index) == ("filament", "filament_id", 1)


def test_line_checks_before_printed_at(db):
    printer, one = make_printer(db), make_filament(db)
    future = NOW + timedelta(days=1)
    with pytest.raises(DomainError) as exc:
        job_service.create_job(
            db, job_input(printer, lines((one, 1), (one, 1)), printed_at=future)
        )
    assert exc.value.code == ErrorCode.DUPLICATE_FILAMENT


# --- Snapshot paths, preview = saved (§4.2) ----------------------------------------


def preview(db, job_id, data: PrintJobUpdate, refresh=False):
    """What the modal's preview gives for the edit: `compute_job_costs()` on plain copies."""
    db.expire_all()
    job = job_service.get_job(db, job_id)
    loaded = LoadedJob.from_model(job)
    merged = {
        "printer_id": job.printer_id,
        "print_time_minutes": job.print_time_minutes,
        "status": job.status,
        "filaments": [
            {"filament_id": line.filament_id, "grams_used": line.grams_used}
            for line in job.filament_lines
        ],
    } | data.model_dump(exclude_unset=True)
    state = JobState(
        tuple((line["filament_id"], line["grams_used"]) for line in merged["filaments"]),
        merged["print_time_minutes"],
        merged["status"],
        merged["printer_id"],
        (),
    )
    printer = PrinterOption.from_model(db.get(Printer, merged["printer_id"]))
    filaments = {
        line["filament_id"]: FilamentOption.from_model(db.get(Filament, line["filament_id"]))
        for line in merged["filaments"]
    }
    variables = current_variables()
    return compute_job_costs(state, None if refresh else loaded, printer, filaments, {}, variables)


def assert_preview_equals_saved(engine, job_id, costs) -> tuple[dict, list[dict]]:
    values, rows = stored(engine, job_id)
    expected = costs.job_values()
    assert {f: values[f] for f in JOB_FIELDS} == expected
    assert rows == [{f: line[f] for f in LINE_FIELDS} for line in costs.line_values()]
    return values, rows


def change_catalog(db, monkeypatch, printer, negro, glow) -> None:
    printer_service.update_printer(
        db, printer.id, PrinterUpdate(name="A1 mod", power_watts=300, spare_parts_cost=1000000, useful_life_hours=5000)
    )
    filament_service.update_filament(db, negro.id, FilamentUpdate(color="Gris", price_per_kg=30000))
    filament_service.update_filament(db, glow.id, FilamentUpdate(color="Brillo", price_per_kg=40000))
    set_kwh(200)


@pytest.mark.parametrize("edit", ["grams", "reorder"])
def test_same_set_keeps_the_production_group(db, engine, monkeypatch, e2, edit):  # AC-PRC-25
    job_id, printer, negro, glow = e2
    _, rows_before = stored(engine, job_id)
    change_catalog(db, monkeypatch, printer, negro, glow)
    if edit == "grams":
        data = PrintJobUpdate(filaments=lines((negro, 27.2), (glow, 20)))
    else:
        data = PrintJobUpdate(filaments=lines((glow, 10.5), (negro, 27.2)))
    costs = preview(db, job_id, data)
    job_service.update_job(db, job_id, data)
    values, rows = assert_preview_equals_saved(engine, job_id, costs)
    assert [values[f] for f in JOB_FIELDS[:6]] == ["Bambu Lab A1", 150, 500000, 5000, 150, 0]
    kept = {r["filament_id"]: r["filament_label_snapshot"] for r in rows}
    assert kept == {r["filament_id"]: r["filament_label_snapshot"] for r in rows_before}
    if edit == "reorder":
        assert values["production_cost"] == 1026
        assert [r["filament_id"] for r in rows] == [glow.id, negro.id]
    else:
        assert values["production_cost"] == 1359


@pytest.mark.parametrize("edit", ["add", "remove", "change", "printer"])
def test_changed_set_or_printer_recaptures_everything(db, engine, monkeypatch, e2, edit):
    # AC-PRC-26
    job_id, printer, negro, glow = e2
    third = make_filament(db, material="PETG", color="Azul", price=25000)
    other_printer = make_printer(db, name="Prusa MK4", power_watts=230, wear=75)
    change_catalog(db, monkeypatch, printer, negro, glow)
    data = {
        "add": PrintJobUpdate(filaments=lines((negro, 27.2), (glow, 10.5), (third, 5))),
        "remove": PrintJobUpdate(filaments=lines((negro, 27.2))),
        "change": PrintJobUpdate(filaments=lines((negro, 27.2), (third, 10.5))),
        "printer": PrintJobUpdate(printer_id=other_printer.id),
    }[edit]
    costs = preview(db, job_id, data)
    job_service.update_job(db, job_id, data)
    values, rows = assert_preview_equals_saved(engine, job_id, costs)
    expected_printer = (
        ["Prusa MK4", 230, 375000, 5000, 200, 0] if edit == "printer" else ["A1 mod", 300, 1000000, 5000, 200, 0]
    )
    assert [values[f] for f in JOB_FIELDS[:6]] == expected_printer
    prices = {negro.id: 30000, glow.id: 40000, third.id: 25000}
    assert [r["filament_price_kg_snapshot"] for r in rows] == [
        prices[r["filament_id"]] for r in rows
    ]
    assert rows[0]["filament_label_snapshot"] == "PLA Gris (Grilon3)"


@pytest.mark.parametrize("swap", [False, True])
def test_inactive_items_are_recaptured_when_the_group_changes(db, engine, monkeypatch, e2, swap):
    # AC-JOB-18 (reworded): an unchanged inactive item stays and is recaptured with the rest.
    job_id, printer, negro, glow = e2
    change_catalog(db, monkeypatch, printer, negro, glow)
    if not swap:
        printer_service.deactivate_printer(db, printer.id)
        third = make_filament(db, color="Blanco", price=25000)
        data = PrintJobUpdate(filaments=lines((negro, 27.2), (third, 10.5)))
    else:
        filament_service.deactivate_filament(db, glow.id)
        other = make_printer(db, name="Ender 3", power_watts=350, wear=50)
        data = PrintJobUpdate(printer_id=other.id)
    costs = preview(db, job_id, data)
    job_service.update_job(db, job_id, data)
    values, rows = assert_preview_equals_saved(engine, job_id, costs)
    if not swap:
        assert [values[f] for f in JOB_FIELDS[:6]] == ["A1 mod", 300, 1000000, 5000, 200, 0]
        assert [r["filament_price_kg_snapshot"] for r in rows] == [30000, 25000]
    else:
        assert [values[f] for f in JOB_FIELDS[:6]] == ["Ender 3", 350, 250000, 5000, 200, 0]
        assert rows[1]["filament_label_snapshot"] == "PLA Brillo (Grilon3)"


def test_refresh_recaptures_every_line(db, engine, monkeypatch, e2):  # AC-DSH-69 (service)
    job_id, printer, negro, glow = e2
    change_catalog(db, monkeypatch, printer, negro, glow)
    filament_service.deactivate_filament(db, glow.id)
    set_clock(monkeypatch, LATER)
    costs = preview(db, job_id, PrintJobUpdate(), refresh=True)
    job_service.update_job(db, job_id, PrintJobUpdate(), refresh_snapshots=True)
    values, rows = assert_preview_equals_saved(engine, job_id, costs)
    assert [r["filament_price_kg_snapshot"] for r in rows] == [30000, 40000]
    assert [r["grams_used"] for r in rows] == [Decimal("27.2"), Decimal("10.5")]
    assert values["updated_at"] == LATER
    # Already current: a second refresh writes nothing.
    set_clock(monkeypatch, LATER + timedelta(hours=1))
    ids = line_ids(engine, job_id)
    job_service.update_job(db, job_id, PrintJobUpdate(), refresh_snapshots=True)
    assert stored(engine, job_id)[0]["updated_at"] == LATER
    assert line_ids(engine, job_id) == ids


def test_recalculate_jobs_on_multi_line_jobs(db, engine, monkeypatch, e2):  # AC-PRC-11
    job_id, printer, negro, glow = e2
    single = job_service.create_job(db, job_input(printer, lines((glow, 5)))).id
    change_catalog(db, monkeypatch, printer, negro, glow)
    set_clock(monkeypatch, LATER)
    assert job_service.recalculate_jobs(db) == 2
    _, rows = stored(engine, job_id)
    assert [r["filament_price_kg_snapshot"] for r in rows] == [30000, 40000]
    assert stored(engine, single)[1][0]["filament_label_snapshot"] == "PLA Brillo (Grilon3)"
    before = (stored(engine, job_id), line_ids(engine, job_id))
    assert job_service.recalculate_jobs(db) == 0
    assert (stored(engine, job_id), line_ids(engine, job_id)) == before


# --- Writing the lines (§3.1) ------------------------------------------------------


def test_swapping_two_lines_saves(db, engine, e2):  # AC-PRC-30 (filament part)
    job_id, _, negro, glow = e2
    values_before, rows_before = stored(engine, job_id)
    job_service.update_job(db, job_id, PrintJobUpdate(filaments=lines((glow, 10.5), (negro, 27.2))))
    values, rows = stored(engine, job_id)
    assert {f: values[f] for f in JOB_FIELDS} == {f: values_before[f] for f in JOB_FIELDS}
    assert [r["filament_id"] for r in rows] == [glow.id, negro.id]
    assert [r["position"] for r in rows] == [0, 1]
    unpositioned = [{k: v for k, v in r.items() if k != "position"} for r in rows]
    assert unpositioned == [
        {k: v for k, v in r.items() if k != "position"} for r in reversed(rows_before)
    ]
    assert count_lines(db) == 2


def test_same_lines_sent_again_is_a_no_op(db, engine, monkeypatch, e2):
    job_id, _, negro, glow = e2
    before = stored(engine, job_id)
    ids = line_ids(engine, job_id)
    set_clock(monkeypatch, LATER)
    job_service.update_job(db, job_id, PrintJobUpdate(filaments=lines((negro, 27.19), (glow, 10.5))))
    assert stored(engine, job_id) == before
    assert line_ids(engine, job_id) == ids


def test_failed_flush_rolls_back(db, engine, monkeypatch, e2):
    job_id, _, negro, glow = e2
    before = stored(engine, job_id)

    def fail():
        raise RuntimeError("disk full")

    monkeypatch.setattr(db, "flush", fail)
    with pytest.raises(RuntimeError):
        job_service.update_job(db, job_id, PrintJobUpdate(filaments=lines((glow, 1))))
    monkeypatch.undo()
    assert not db.new and not db.dirty and not db.deleted
    assert stored(engine, job_id) == before


def test_delete_job_removes_its_lines(db, e2):  # AC-DB-13 (filament part)
    job_id, _, negro, glow = e2
    assert count_lines(db) == 2
    job_service.delete_job(db, job_id)
    assert count_lines(db) == 0
    assert {f.id for f in filament_service.list_filaments(db)} == {negro.id, glow.id}
