"""The D29 / D30 cost model through the job service (spec §4.1-§4.3, §3.1 *Labour input*).

AC-PRC-31 to -37 (service side), AC-JOB-73. The error margin follows the
production group (decision D30, default 8, option B): captured on create,
kept by an edit that keeps the printer and the set of filaments, recaptured
by an edit that changes either and by the row or bulk refresh. The labour
items are inputs: no refresh or rate change touches them. *Preview = saved*
(§7): the modal's `preview_costs()` gives what the service stores.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from printlog.database import db_session
from printlog.models import PrintJob, Supply
from printlog.schemas.cost_variables import CostVariablesUpdate
from printlog.schemas.filament import FilamentCreate
from printlog.schemas.print_job import PrintJobCreate, PrintJobUpdate
from printlog.schemas.printer import PrinterCreate
from printlog.schemas.supply import SupplyCreate
from printlog.services import clock
from printlog.services import filament as filament_service
from printlog.services import print_job as job_service
from printlog.services import printer as printer_service
from printlog.services import supply as supply_service
from printlog.services.pricing import JobState, LabourState, compute_job_costs
from printlog.services.variables import update_variables
from printlog.ui.job_form import (
    FilamentOption,
    LoadedJob,
    PrinterOption,
    LineForm,
    SupplyOption,
    form_from_job,
    new_form,
    preview_costs,
)
from tests.helpers import current_variables, set_kwh, set_margin

NOW = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
LATER = NOW + timedelta(hours=3)
TZ = "America/Argentina/Mendoza"
COSTS = (
    "production_cost", "supplies_cost", "labour_cost", "total_cost",
    "price_2x", "price_3x", "price_4x", "price_5x",
)
LABOUR_COLUMNS = tuple(
    f"{item}_{name}"
    for item in ("design", "postprocess")
    for name in ("mode", "amount", "rate", "minutes")
)
E11_DESIGN = {"mode": "fixed", "amount": 3000}
E11_POST = {"mode": "hourly", "rate": 5000, "minutes": 30}


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    set_clock(monkeypatch, NOW)


def set_clock(monkeypatch, value: datetime) -> None:
    monkeypatch.setattr(clock, "now", lambda: value)


@pytest.fixture
def catalog(db):
    """AC-PRC-01's printer (`R 500.000`, `L 5.000`) and filament, kWh 150, the Imán supply."""
    set_kwh(150)
    printer = printer_service.create_printer(
        db,
        PrinterCreate(
            name="Bambu Lab A1", power_watts=150, spare_parts_cost=500000, useful_life_hours=5000
        ),
    )
    filament = filament_service.create_filament(
        db, FilamentCreate(brand="Grilon3", material="PLA", color="Negro", price_per_kg=20000)
    )
    iman = supply_service.create_supply(db, SupplyCreate(name="Imán 10 mm", unit_cost=150))
    return printer, filament, iman


def job_input(printer, filament, **overrides) -> PrintJobCreate:
    data = {
        "part_name": "Engranaje",
        "printer_id": printer.id,
        "filaments": [{"filament_id": filament.id, "grams_used": 27.19}],
        "print_time_minutes": 56,
        "status": "OK",
    }
    return PrintJobCreate(**(data | overrides))


def e4_supplies(iman: Supply) -> list[dict]:
    return [
        {"supply_id": iman.id, "quantity": 2},
        {"supply_id": None, "quantity": 1, "name": "Caja", "unit_cost": 500},
    ]


def stored(engine, job_id) -> dict:
    """The stored job columns, read in a new session."""
    with Session(engine) as session:
        job = session.get(PrintJob, job_id)
        return {c.name: getattr(job, c.name) for c in PrintJob.__table__.columns}


def pick(row: dict, names) -> tuple:
    return tuple(row[name] for name in names)


def preview(db, job_id: int, printers, filaments, supplies, **changes):
    """The modal's preview of an edit with `changes` (the same plain copies the modal uses)."""
    db.expire_all()
    loaded = LoadedJob.from_model(job_service.get_job(db, job_id))
    form = form_from_job(loaded, TZ).with_values(**changes)
    return preview_costs(
        form,
        loaded,
        [PrinterOption.from_model(p) for p in printers],
        [FilamentOption.from_model(f) for f in filaments],
        current_variables(),
        [SupplyOption.from_model(s) for s in supplies],
    )


def assert_preview_equals_saved(engine, job_id, costs) -> dict:
    row = stored(engine, job_id)
    assert costs is not None
    assert {name: row[name] for name in costs.job_values()} == costs.job_values()
    return row


# --- Create (E10 to E14) ------------------------------------------------------------


def test_e10_official_example_with_the_default_margin(db, engine, catalog):  # AC-PRC-31
    printer, filament, _ = catalog
    set_margin(15)
    job = job_service.create_job(db, job_input(printer, filament))
    row = stored(engine, job.id)
    assert row["error_margin_percent_snapshot"] == 15
    assert pick(row, COSTS) == (758, 0, 0, 758, 1600, 2300, 3100, 3800)
    assert pick(row, LABOUR_COLUMNS) == (None,) * 8


def test_e1_at_margin_zero(db, engine, catalog):  # AC-PRC-01 (E1)
    printer, filament, _ = catalog
    job = job_service.create_job(db, job_input(printer, filament))
    row = stored(engine, job.id)
    assert pick(row, ("printer_spare_parts_cost_snapshot", "printer_useful_life_hours_snapshot")) == (
        500000, 5000
    )
    assert row["error_margin_percent_snapshot"] == 0
    assert pick(row, COSTS) == (659, 0, 0, 659, 1400, 2000, 2700, 3300)


def _e11(db, printer, filament, **overrides) -> PrintJob:
    set_margin(15)
    return job_service.create_job(
        db, job_input(printer, filament, design=E11_DESIGN, postprocess=E11_POST, **overrides)
    )


def test_e11_labour_stored_and_not_multiplied(db, engine, catalog):  # AC-PRC-32
    printer, filament, _ = catalog
    job = _e11(db, printer, filament)
    row = stored(engine, job.id)
    assert pick(row, COSTS) == (758, 0, 5500, 6258, 7100, 7800, 8600, 9300)
    assert pick(row, LABOUR_COLUMNS) == ("fixed", 3000, None, None, "hourly", None, 5000, 30)


def test_e12_failed_with_supplies_and_labour(db, engine, catalog):  # AC-PRC-33
    printer, filament, iman = catalog
    job = _e11(
        db, printer, filament, status="FAILED", failure_reason="Se despegó",
        supplies=e4_supplies(iman),
    )
    row = stored(engine, job.id)
    assert pick(row, COSTS) == (758, 800, 5500, 7058, None, None, None, None)


def test_e13_reference_calculator_defaults(db, engine):  # AC-PRC-34
    set_kwh(460)
    set_margin(15)
    printer = printer_service.create_printer(
        db, PrinterCreate(name="Ref", power_watts=120, spare_parts_cost=300000, useful_life_hours=5000)
    )
    filament = filament_service.create_filament(
        db, FilamentCreate(brand="X", material="PLA", color="Blanco", price_per_kg=32000)
    )
    job = job_service.create_job(
        db,
        job_input(
            printer, filament, filaments=[{"filament_id": filament.id, "grams_used": 50}],
            print_time_minutes=150,
        ),
    )
    row = stored(engine, job.id)
    assert pick(row, COSTS) == (2172, 0, 0, 2172, 4400, 6600, 8700, 10900)


def test_e14_one_ceiling_over_both_labour_items(db, engine, catalog):  # AC-PRC-35
    printer, filament, _ = catalog
    job = job_service.create_job(
        db,
        job_input(
            printer, filament,
            design={"mode": "hourly", "rate": 1000, "minutes": 1},
            postprocess={"mode": "hourly", "rate": 1000, "minutes": 2},
        ),
    )
    row = stored(engine, job.id)
    assert pick(row, COSTS) == (659, 0, 50, 709, 1400, 2100, 2700, 3400)


# --- E16: the margin follows the production group (AC-PRC-36) ------------------------


@pytest.fixture
def e15_job(db, catalog):
    """E15's `OK` job: E4 saved at margin `0` (as a migrated job is), then the margin set to 15."""
    printer, filament, iman = catalog
    job = job_service.create_job(db, job_input(printer, filament, supplies=e4_supplies(iman)))
    assert job.error_margin_percent_snapshot == 0
    set_margin(15)
    return job.id


def test_e16_plain_edit_keeps_the_margin(db, engine, catalog, e15_job):
    printer, filament, iman = catalog
    costs = preview(db, e15_job, [printer], [filament], [iman], part_name="Otra pieza")
    job_service.update_job(db, e15_job, PrintJobUpdate(part_name="Otra pieza"))
    row = assert_preview_equals_saved(engine, e15_job, costs)
    assert row["error_margin_percent_snapshot"] == 0
    assert pick(row, COSTS) == (659, 800, 0, 1459, 2200, 2800, 3500, 4100)
    assert row["updated_at"] == NOW


E16_COSTS = (758, 800, 0, 1558, 2400, 3100, 3900, 4600)


def test_e16_printer_change_recaptures_the_margin(db, engine, catalog, e15_job):
    printer, filament, iman = catalog
    other = printer_service.create_printer(
        db,
        PrinterCreate(name="Bambu Lab A1", power_watts=150, spare_parts_cost=500000, useful_life_hours=5000),
    )
    costs = preview(db, e15_job, [printer, other], [filament], [iman], printer_id=other.id)
    job_service.update_job(db, e15_job, PrintJobUpdate(printer_id=other.id))
    row = assert_preview_equals_saved(engine, e15_job, costs)
    assert row["error_margin_percent_snapshot"] == 15
    assert pick(row, COSTS) == E16_COSTS


@pytest.mark.parametrize("how", ["row", "bulk"])
def test_e16_refresh_recaptures_the_margin(db, engine, monkeypatch, catalog, e15_job, how):
    printer, filament, iman = catalog
    set_clock(monkeypatch, LATER)
    db.expire_all()
    job = job_service.get_job(db, e15_job)
    state = JobState(
        filament_lines=((filament.id, job.filament_lines[0].grams_used),),
        print_time_minutes=56, status="OK", printer_id=printer.id,
        supply_lines=((iman.id, 2, None, None), (None, 1, "Caja", 500)),
    )
    expected = compute_job_costs(
        state, None, printer, {filament.id: filament}, {iman.id: iman}, current_variables()
    )
    if how == "row":
        job_service.update_job(db, e15_job, PrintJobUpdate(), refresh_snapshots=True)
    else:
        assert job_service.recalculate_jobs(db) == 1
    row = assert_preview_equals_saved(engine, e15_job, expected)
    assert row["error_margin_percent_snapshot"] == 15
    assert pick(row, COSTS) == E16_COSTS
    assert row["updated_at"] == LATER


def test_filament_set_change_recaptures_the_margin(db, engine, catalog, e15_job):
    printer, filament, iman = catalog
    other = filament_service.create_filament(
        db, FilamentCreate(brand="Grilon3", material="PLA", color="Rojo", price_per_kg=20000)
    )
    job_service.update_job(
        db, e15_job,
        PrintJobUpdate(filaments=[{"filament_id": other.id, "grams_used": 27.2}]),
    )
    row = stored(engine, e15_job)
    assert (row["error_margin_percent_snapshot"], row["production_cost"]) == (15, 758)


def test_supply_or_labour_edit_keeps_the_margin(db, engine, catalog, e15_job):
    """§4.2: the groups are independent; a supply or labour change recaptures nothing."""
    job_service.update_job(db, e15_job, PrintJobUpdate(supplies=[], design=E11_DESIGN))
    row = stored(engine, e15_job)
    assert row["error_margin_percent_snapshot"] == 0
    assert pick(row, COSTS) == (659, 0, 3000, 3659, 4400, 5000, 5700, 6300)


# --- AC-PRC-37: a refresh keeps the labour ------------------------------------------


def test_refresh_keeps_labour_and_writes_nothing_when_current(db, engine, monkeypatch, catalog):
    printer, filament, _ = catalog
    job = _e11(db, printer, filament)
    with db_session() as session:
        update_variables(session, CostVariablesUpdate(labour_rate_per_hour=8000, kwh_cost=200))
    set_clock(monkeypatch, LATER)
    job_service.update_job(db, job.id, PrintJobUpdate(), refresh_snapshots=True)
    row = stored(engine, job.id)
    assert pick(row, LABOUR_COLUMNS) == ("fixed", 3000, None, None, "hourly", None, 5000, 30)
    assert (row["kwh_cost_snapshot"], row["error_margin_percent_snapshot"]) == (200, 15)
    # 544 + 28 + 93,33 = 665,33 x 1,15 = 765,13 -> 766
    assert pick(row, COSTS) == (766, 0, 5500, 6266, 7100, 7800, 8600, 9400)
    assert row["updated_at"] == LATER

    # Nothing changed since: a refresh (row or bulk) writes nothing.
    set_clock(monkeypatch, LATER + timedelta(hours=1))
    job_service.update_job(db, job.id, PrintJobUpdate(), refresh_snapshots=True)
    assert job_service.recalculate_jobs(db) == 0
    assert stored(engine, job.id)["updated_at"] == LATER


# --- AC-JOB-73: `null` clears an item, omitted keeps it -----------------------------


def test_design_null_clears_the_item(db, engine, monkeypatch, catalog):
    printer, filament, _ = catalog
    job = _e11(db, printer, filament)
    set_clock(monkeypatch, LATER)
    job_service.update_job(db, job.id, PrintJobUpdate(design=None))
    row = stored(engine, job.id)
    assert pick(row, LABOUR_COLUMNS) == (None, None, None, None, "hourly", None, 5000, 30)
    assert row["labour_cost"] == 2500
    assert row["total_cost"] == 758 + 2500
    assert row["updated_at"] == LATER


def test_omitted_design_keeps_the_item(db, engine, monkeypatch, catalog):
    printer, filament, _ = catalog
    job = _e11(db, printer, filament)
    job_service.update_job(db, job.id, PrintJobUpdate(part_name="Otra"))
    row = stored(engine, job.id)
    assert pick(row, LABOUR_COLUMNS) == ("fixed", 3000, None, None, "hourly", None, 5000, 30)
    assert row["labour_cost"] == 5500


def test_switching_a_mode_replaces_the_whole_item(db, engine, catalog):
    printer, filament, _ = catalog
    job = _e11(db, printer, filament)
    job_service.update_job(
        db, job.id, PrintJobUpdate(design={"mode": "hourly", "rate": 6000, "minutes": 10})
    )
    row = stored(engine, job.id)
    assert pick(row, LABOUR_COLUMNS[:4]) == ("hourly", None, 6000, 10)
    assert row["labour_cost"] == 1000 + 2500


def test_same_labour_sent_again_writes_nothing(db, engine, monkeypatch, catalog):
    printer, filament, _ = catalog
    job = _e11(db, printer, filament)
    set_clock(monkeypatch, LATER)
    job_service.update_job(db, job.id, PrintJobUpdate(design=E11_DESIGN, postprocess=E11_POST))
    assert stored(engine, job.id)["updated_at"] == NOW


def test_preview_keeps_the_stored_labour(db, engine, catalog):
    """The modal sends no labour yet (#122): its preview uses the stored items, as the save keeps them."""
    printer, filament, _ = catalog
    job = _e11(db, printer, filament)
    costs = preview(db, job.id, [printer], [filament], [], minutes="60")
    job_service.update_job(db, job.id, PrintJobUpdate(print_time_minutes=60))
    row = assert_preview_equals_saved(engine, job.id, costs)
    assert row["labour_cost"] == 5500


def test_labour_state_matches_the_stored_columns(db, catalog):
    printer, filament, _ = catalog
    job = _e11(db, printer, filament)
    loaded = LoadedJob.from_model(job_service.get_job(db, job.id))
    assert loaded.labour("design") == LabourState("fixed", amount=3000)
    assert loaded.labour("postprocess") == LabourState("hourly", rate=5000, minutes=30)



def test_saved_variables_reach_a_new_job_but_not_an_existing_one(db, engine, catalog):
    """kWh and margin variables feed new jobs (preview = saved); an existing job keeps its snapshots until recalculated."""
    printer, filament, _ = catalog
    set_margin(15)
    old = job_service.create_job(db, job_input(printer, filament))
    before = stored(engine, old.id)
    assert pick(before, COSTS) == (758, 0, 0, 758, 1600, 2300, 3100, 3800)

    set_kwh(300)
    set_margin(20)
    form = new_form([printer], [filament], NOW, TZ).with_values(
        part_name="Nueva", lines=(LineForm(filament.id, "27,19"),), minutes="56"
    )
    costs = preview_costs(
        form, None, [PrinterOption.from_model(printer)], [FilamentOption.from_model(filament)],
        current_variables(),
    )
    new = job_service.create_job(db, job_input(printer, filament, part_name="Nueva"))
    row = assert_preview_equals_saved(engine, new.id, costs)
    assert row["kwh_cost_snapshot"] == 300
    assert row["error_margin_percent_snapshot"] == 20
    assert row["production_cost"] > before["production_cost"]

    assert stored(engine, old.id) == before
    assert job_service.recalculate_jobs(db) == 1  # only the old job changes
    again = stored(engine, old.id)
    assert (again["kwh_cost_snapshot"], again["error_margin_percent_snapshot"]) == (300, 20)
    assert pick(again, COSTS) == pick(row, COSTS)
