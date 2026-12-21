"""Jobs with supply lines through the service (decision D27, #96).

AC-PRC-19 to -24 (service), -27, -28, -30 (supply part); AC-JOB-63, -64,
-70 (supply part); AC-DB-13 (supply part) through `delete_job`; AC-QTE-31,
-32; AC-LOG-01 (job save with supplies); AC-DSH-69 (service).
"""

import io
import logging
from datetime import UTC, datetime, timedelta

import pypdf
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from printlog.models import Filament, PrintJob, PrintJobSupply, Printer, Supply
from printlog.schemas.filament import FilamentCreate, FilamentUpdate
from printlog.schemas.print_job import PrintJobCreate, PrintJobUpdate
from printlog.schemas.printer import PrinterCreate, PrinterUpdate
from printlog.schemas.quote import QuoteRequest
from printlog.schemas.supply import SupplyCreate, SupplyUpdate
from printlog.services import clock
from printlog.services import filament as filament_service
from printlog.services import print_job as job_service
from printlog.services import printer as printer_service
from printlog.services import supply as supply_service
from printlog.services.errors import DomainError, ErrorCode, NotFoundError
from printlog.services.pdf_generator import generate_quote_pdf
from printlog.ui.job_form import (
    FilamentOption,
    LoadedJob,
    PrinterOption,
    form_from_job,
    preview_costs,
)
from tests.helpers import assert_no_markers, current_variables, set_kwh, set_margin

NOW = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
LATER = NOW + timedelta(hours=2)
COSTS = ("production_cost", "supplies_cost", "total_cost", "price_2x", "price_3x", "price_4x")
SUPPLY_FIELDS = ("id", "position", "supply_id", "name_snapshot", "quantity", "unit_cost_snapshot")


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    set_clock(monkeypatch, NOW)


def set_clock(monkeypatch, value: datetime) -> None:
    monkeypatch.setattr(clock, "now", lambda: value)


def make_printer(db, power_watts=150, wear=100) -> Printer:
    data = PrinterCreate(name="Bambu Lab A1", power_watts=power_watts, spare_parts_cost=wear * 5000, useful_life_hours=5000)
    return printer_service.create_printer(db, data)


def make_filament(db, color="Negro", price=20000) -> Filament:
    data = FilamentCreate(brand="Grilon3", material="PLA", color=color, price_per_kg=price)
    return filament_service.create_filament(db, data)


def make_supply(db, name="Imán 10 mm", unit_cost=150) -> Supply:
    return supply_service.create_supply(db, SupplyCreate(name=name, unit_cost=unit_cost))


def catalog(supply, quantity) -> dict:
    return {"supply_id": supply.id if isinstance(supply, Supply) else supply, "quantity": quantity}


def otro(name, quantity, unit_cost) -> dict:
    return {"supply_id": None, "quantity": quantity, "name": name, "unit_cost": unit_cost}


def job_input(printer, filaments, supplies, **overrides) -> PrintJobCreate:
    data = {
        "part_name": "Engranaje",
        "printer_id": printer.id,
        "filaments": [{"filament_id": f.id, "grams_used": g} for f, g in filaments],
        "supplies": supplies,
        "print_time_minutes": 56,
        "status": "OK",
    }
    return PrintJobCreate(**{**data, **overrides})


def pdf_lines(content: bytes) -> list[str]:
    reader = pypdf.PdfReader(io.BytesIO(content))
    return [line.strip() for line in reader.pages[0].extract_text().splitlines()]


def costs_of(engine, job_id) -> tuple:
    with Session(engine) as session:
        job = session.get(PrintJob, job_id)
        return tuple(getattr(job, name) for name in COSTS)


def supply_rows(engine, job_id) -> list[tuple]:
    """Every supply line of the job, in `position` order, with its id."""
    with Session(engine) as session:
        job = session.get(PrintJob, job_id)
        return [tuple(getattr(line, f) for f in SUPPLY_FIELDS) for line in job.supply_lines]


def updated_at(engine, job_id) -> datetime:
    with Session(engine) as session:
        return session.get(PrintJob, job_id).updated_at


def count_supply_lines(db) -> int:
    return db.scalar(select(func.count()).select_from(PrintJobSupply))


@pytest.fixture
def e4(db, monkeypatch):
    """E4 (§4.3): E1 + `Imán 10 mm` 150 x 2 + Otro `Caja` 500 x 1."""
    set_kwh(150)
    printer = make_printer(db)
    negro = make_filament(db)
    iman = make_supply(db)
    job = job_service.create_job(
        db, job_input(printer, [(negro, 27.19)], [catalog(iman, 2), otro("Caja", 1, 500)])
    )
    return job.id, printer, negro, iman


# --- Worked examples (§4.3) ---------------------------------------------------------


def test_e4_create(engine, e4):  # AC-PRC-19
    job_id, _, _, iman = e4
    assert costs_of(engine, job_id) == (659, 800, 1459, 2200, 2800, 3500)
    rows = [row[1:] for row in supply_rows(engine, job_id)]
    assert rows == [(0, iman.id, "Imán 10 mm", 2, 150), (1, None, "Caja", 1, 500)]


def test_e5_two_filaments_and_supplies(db, engine, monkeypatch):  # AC-PRC-20
    set_kwh(150)
    printer = make_printer(db)
    negro, glow = make_filament(db), make_filament(db, color="Glow", price=35000)
    iman = make_supply(db)
    job = job_service.create_job(
        db,
        job_input(
            printer, [(negro, 27.19), (glow, 10.5)], [catalog(iman, 2), otro("Caja", 1, 500)]
        ),
    )
    assert costs_of(engine, job.id) == (1026, 800, 1826, 2900, 3900, 5000)


def test_e6_failed(db, engine, monkeypatch):  # AC-PRC-21
    set_kwh(150)
    printer, negro, iman = make_printer(db), make_filament(db), make_supply(db)
    job = job_service.create_job(
        db,
        job_input(
            printer,
            [(negro, 27.19)],
            [catalog(iman, 2), otro("Caja", 1, 500)],
            status="FAILED",
            failure_reason="Se despegó",
        ),
    )
    assert costs_of(engine, job.id) == (659, 800, 1459, None, None, None)


def test_e8_zero_production_cost_and_otro(db, engine, monkeypatch):  # AC-PRC-23, AC-QTE-32
    set_kwh(0)
    printer, filament = make_printer(db, power_watts=1, wear=0), make_filament(db, price=0)
    job = job_service.create_job(
        db, job_input(printer, [(filament, 27.19)], [otro("Caja", 1, 100)])
    )
    assert costs_of(engine, job.id) == (0, 100, 100, 100, 100, 100)
    result = generate_quote_pdf(
        db, job.id, QuoteRequest(quantity=1, selected_tier="2x", discount_percent=0)
    )
    assert "Precio unitario $ 100" in pdf_lines(result.content)


def test_e4_quote(db, e4):  # AC-QTE-31
    job_id, *_ = e4
    request = QuoteRequest(quantity=4, selected_tier="3x", discount_percent=10)
    lines = pdf_lines(generate_quote_pdf(db, job_id, request).content)
    for row in ("Precio unitario $ 2.800", "Subtotal $ 11.200", "Total $ 10.080"):
        assert row in lines
    assert "Descuento (10 %) −$ 1.120" in lines


def test_e9_every_bound_at_its_maximum(db, engine, monkeypatch):  # AC-PRC-24, AC-PRC-03
    # E9 (D29, D30): R 500.000.000 with L 1 h, margin 100 %, both labour items at
    # 1.000.000/h x 20160 min; stored and read back through `BigInteger`.
    set_kwh(10000)
    set_margin(100)
    printer = printer_service.create_printer(
        db,
        PrinterCreate(
            name="Max", power_watts=10000, spare_parts_cost=500_000_000, useful_life_hours=1
        ),
    )
    filaments = [make_filament(db, color=f"C{i}", price=2_000_000) for i in range(16)]
    supplies = [make_supply(db, name=f"S{i}", unit_cost=1_000_000) for i in range(10)]
    labour = {"mode": "hourly", "rate": 1_000_000, "minutes": 20160}
    job = job_service.create_job(
        db,
        job_input(
            printer,
            [(f, 5000) for f in filaments],
            [catalog(s, 100) for s in supplies],
            print_time_minutes=20160,
            design=labour,
            postprocess=labour,
        ),
    )
    production, supplies_cost, total, *_ = costs_of(engine, job.id)
    assert (production, supplies_cost, total) == (
        336_387_200_000, 1_000_000_000, 338_059_200_000
    )
    with Session(engine) as session:
        stored = session.get(PrintJob, job.id)
        assert stored.labour_cost == 672_000_000
        assert stored.price_5x == 1_683_608_000_000
        assert type(stored.price_5x) is int


# --- Checks (§3.2) ------------------------------------------------------------------


def test_unknown_supply_names_its_line(db, monkeypatch):
    set_kwh(150)
    printer, negro = make_printer(db), make_filament(db)
    with pytest.raises(NotFoundError) as exc:
        job_service.create_job(
            db, job_input(printer, [(negro, 1)], [otro("Caja", 1, 1), catalog(999, 1)])
        )
    assert (exc.value.resource, exc.value.loc, exc.value.index) == ("supply", "supply_id", 1)


def test_inactive_and_duplicate_supply(db, engine, e4):  # AC-JOB-63, AC-ERR-04
    job_id, printer, negro, iman = e4
    supply_service.deactivate_supply(db, iman.id)
    # Create with the inactive supply: `inactive_supply` on its line.
    with pytest.raises(DomainError) as exc:
        job_service.create_job(
            db, job_input(printer, [(negro, 1)], [otro("Caja", 1, 1), catalog(iman, 1)])
        )
    assert (exc.value.code, exc.value.field, exc.value.index) == (
        ErrorCode.INACTIVE_SUPPLY,
        "supply_id",
        1,
    )
    # The job that already has it may change its quantity.
    job_service.update_job(
        db, job_id, PrintJobUpdate(supplies=[catalog(iman, 3), otro("Caja", 1, 500)])
    )
    assert supply_rows(engine, job_id)[0][4] == 3
    # The same supply twice: `duplicate_supply` on the second line.
    tornillo = make_supply(db, name="Tornillo", unit_cost=5)
    with pytest.raises(DomainError) as exc:
        job_service.create_job(
            db, job_input(printer, [(negro, 1)], [catalog(tornillo, 1), catalog(tornillo, 2)])
        )
    assert (exc.value.code, exc.value.field, exc.value.index) == (
        ErrorCode.DUPLICATE_SUPPLY,
        "supply_id",
        1,
    )
    # Two Otro lines named `Caja` save fine.
    job = job_service.create_job(
        db, job_input(printer, [(negro, 1)], [otro("Caja", 1, 10), otro("Caja", 2, 10)])
    )
    assert [row[3] for row in supply_rows(engine, job.id)] == ["Caja", "Caja"]


def test_filament_checks_run_before_supply_checks(db, monkeypatch):  # AC-JOB-70
    set_kwh(150)
    printer, negro = make_printer(db), make_filament(db)
    inactive = make_supply(db)
    supply_service.deactivate_supply(db, inactive.id)
    with pytest.raises(DomainError) as exc:
        job_service.create_job(
            db, job_input(printer, [(negro, 1), (negro, 2)], [catalog(inactive, 1)])
        )
    assert (exc.value.code, exc.value.index) == (ErrorCode.DUPLICATE_FILAMENT, 1)


def test_supply_checks_run_before_printed_at(db, monkeypatch):
    set_kwh(150)
    printer, negro = make_printer(db), make_filament(db)
    with pytest.raises(NotFoundError):
        job_service.create_job(
            db,
            job_input(printer, [(negro, 1)], [catalog(999, 1)], printed_at=LATER + timedelta(1)),
        )


# --- Snapshot rules (§4.2) and in-place writing (§3.1) -------------------------------


def test_patch_without_supplies_keeps_them(db, engine, e4):  # AC-JOB-64
    job_id, printer, negro, iman = e4
    supply_service.update_supply(db, iman.id, SupplyUpdate(unit_cost=999))
    before = supply_rows(engine, job_id)
    db.expire_all()
    loaded = LoadedJob.from_model(job_service.get_job(db, job_id))
    form = form_from_job(loaded, "America/Argentina/Mendoza").with_values(minutes="60")
    variables = current_variables()
    preview = preview_costs(
        form,
        loaded,
        [PrinterOption.from_model(printer)],
        [FilamentOption.from_model(db.get(Filament, negro.id))],
        variables,
    )
    job_service.update_job(db, job_id, PrintJobUpdate(part_name="Otro nombre", print_time_minutes=60))
    assert supply_rows(engine, job_id) == before
    saved = costs_of(engine, job_id)
    assert saved[1] == 800
    assert preview is not None
    assert saved == tuple(getattr(preview, name) for name in COSTS)


def test_quantity_edit_keeps_the_snapshot_and_production_group(db, engine, monkeypatch, e4):
    # AC-PRC-27
    job_id, printer, negro, iman = e4
    supply_service.update_supply(db, iman.id, SupplyUpdate(unit_cost=200))
    filament_service.update_filament(db, negro.id, FilamentUpdate(price_per_kg=30000))
    job_service.update_job(
        db, job_id, PrintJobUpdate(supplies=[catalog(iman, 3), otro("Caja", 1, 500)])
    )
    assert costs_of(engine, job_id)[:3] == (659, 950, 1609)
    assert supply_rows(engine, job_id)[0][4:] == (3, 150)
    # A new catalog line takes the current cost; the production group stays.
    tornillo = make_supply(db, name="Tornillo", unit_cost=30)
    job_service.update_job(
        db,
        job_id,
        PrintJobUpdate(supplies=[catalog(iman, 3), otro("Caja", 1, 500), catalog(tornillo, 2)]),
    )
    assert supply_rows(engine, job_id)[2][2:] == (tornillo.id, "Tornillo", 2, 30)
    assert costs_of(engine, job_id)[:2] == (659, 1010)
    with Session(engine) as session:
        assert session.get(PrintJob, job_id).filament_lines[0].filament_price_kg_snapshot == 20000


def test_catalog_supply_changes_never_touch_the_job(db, engine, monkeypatch, e4):  # AC-PRC-28
    job_id, _, _, iman = e4
    before = (costs_of(engine, job_id), supply_rows(engine, job_id), updated_at(engine, job_id))
    set_clock(monkeypatch, LATER)
    supply_service.update_supply(db, iman.id, SupplyUpdate(name="Imán grande", unit_cost=999))
    supply_service.deactivate_supply(db, iman.id)
    after = (costs_of(engine, job_id), supply_rows(engine, job_id), updated_at(engine, job_id))
    assert after == before


def change_catalog_e7(db, monkeypatch, printer, negro, iman) -> None:
    """AC-PRC-06's catalog changes and `Imán 10 mm` -> 200 (E7)."""
    printer_service.update_printer(
        db, printer.id, PrinterUpdate(name="A1 mod", power_watts=300, spare_parts_cost=1000000, useful_life_hours=5000)
    )
    filament_service.update_filament(db, negro.id, FilamentUpdate(color="Gris", price_per_kg=30000))
    supply_service.update_supply(db, iman.id, SupplyUpdate(unit_cost=200))
    set_kwh(200)


E7 = (1059, 900, 1959, 3100, 4100, 5200)


def test_e7_row_refresh(db, engine, monkeypatch, e4):  # AC-PRC-22, AC-DSH-69 (service)
    job_id, printer, negro, iman = e4
    ids = [row[0] for row in supply_rows(engine, job_id)]
    change_catalog_e7(db, monkeypatch, printer, negro, iman)
    set_clock(monkeypatch, LATER)
    job_service.update_job(db, job_id, PrintJobUpdate(), refresh_snapshots=True)
    assert costs_of(engine, job_id) == E7
    rows = supply_rows(engine, job_id)
    assert [row[3:] for row in rows] == [("Imán 10 mm", 2, 200), ("Caja", 1, 500)]
    assert [row[0] for row in rows] == ids
    assert updated_at(engine, job_id) == LATER


def test_e7_refresh_of_an_inactive_supply(db, engine, monkeypatch, e4):  # AC-PRC-22
    job_id, printer, negro, iman = e4
    change_catalog_e7(db, monkeypatch, printer, negro, iman)
    supply_service.deactivate_supply(db, iman.id)
    job_service.update_job(db, job_id, PrintJobUpdate(), refresh_snapshots=True)
    assert costs_of(engine, job_id) == E7


def test_e7_bulk_recalculation(db, engine, monkeypatch, e4):  # AC-PRC-22, AC-DSH-69 (service)
    job_id, printer, negro, iman = e4
    # A FAILED job with the same supplies: recalculated too, tiers stay `None`.
    failed = job_service.create_job(
        db,
        job_input(
            printer,
            [(negro, 27.19)],
            [catalog(iman, 2), otro("Caja", 1, 500)],
            status="FAILED",
            failure_reason="x",
        ),
    )
    change_catalog_e7(db, monkeypatch, printer, negro, iman)
    assert job_service.recalculate_jobs(db, job_service.JobFilter(status="OK")) == 1
    assert costs_of(engine, job_id) == E7
    assert job_service.recalculate_jobs(db) == 1
    assert costs_of(engine, failed.id) == (1059, 900, 1959, None, None, None)
    assert job_service.recalculate_jobs(db) == 0


def test_bulk_reads_each_supply_once(db, engine, monkeypatch, e4):  # §4.2 *Bulk transaction*
    job_id, printer, negro, iman = e4
    job_service.create_job(db, job_input(printer, [(negro, 1)], [catalog(iman, 1)]))
    supply_service.update_supply(db, iman.id, SupplyUpdate(unit_cost=200))
    calls = []
    real = job_service.get_supply

    def counting(session, supply_id):
        calls.append(supply_id)
        return real(session, supply_id)

    monkeypatch.setattr(job_service, "get_supply", counting)
    assert job_service.recalculate_jobs(db) == 2
    assert calls == [iman.id]


def test_refresh_no_op_compares_supply_lines(db, engine, monkeypatch, e4):
    job_id, _, _, iman = e4
    set_clock(monkeypatch, LATER)
    assert job_service.recalculate_jobs(db) == 0
    job_service.update_job(db, job_id, PrintJobUpdate(), refresh_snapshots=True)
    assert updated_at(engine, job_id) == NOW
    # Only a supply's name changed: the job is written.
    supply_service.update_supply(db, iman.id, SupplyUpdate(name="Imán chico"))
    assert job_service.recalculate_jobs(db) == 1
    assert supply_rows(engine, job_id)[0][3] == "Imán chico"
    assert updated_at(engine, job_id) == LATER


def test_same_supplies_sent_again_is_a_no_op(db, engine, monkeypatch, e4):
    job_id, _, _, iman = e4
    before = (supply_rows(engine, job_id), updated_at(engine, job_id))
    set_clock(monkeypatch, LATER)
    job_service.update_job(
        db, job_id, PrintJobUpdate(supplies=[catalog(iman, 2), otro("Caja", 1, 500)])
    )
    assert (supply_rows(engine, job_id), updated_at(engine, job_id)) == before


@pytest.fixture
def e5(db, monkeypatch):
    """E5: two filament lines and two supply lines."""
    set_kwh(150)
    printer = make_printer(db)
    negro, glow = make_filament(db), make_filament(db, color="Glow", price=35000)
    iman = make_supply(db)
    job = job_service.create_job(
        db,
        job_input(
            printer, [(negro, 27.19), (glow, 10.5)], [catalog(iman, 2), otro("Caja", 1, 500)]
        ),
    )
    return job.id, negro, glow, iman


def test_swapping_two_supply_lines_keeps_their_ids(db, engine, e5):  # AC-PRC-30
    job_id, negro, glow, iman = e5
    before = supply_rows(engine, job_id)
    costs = costs_of(engine, job_id)
    job_service.update_job(
        db, job_id, PrintJobUpdate(supplies=[otro("Caja", 1, 500), catalog(iman, 2)])
    )
    after = supply_rows(engine, job_id)
    assert [row[:2] for row in after] == [(before[1][0], 0), (before[0][0], 1)]
    assert [row[2:] for row in after] == [before[1][2:], before[0][2:]]
    assert costs_of(engine, job_id) == costs
    # The filament lines swap too (they may get new ids).
    filaments = [
        {"filament_id": glow.id, "grams_used": 10.5},
        {"filament_id": negro.id, "grams_used": 27.2},
    ]
    job_service.update_job(db, job_id, PrintJobUpdate(filaments=filaments))
    assert costs_of(engine, job_id) == costs
    assert supply_rows(engine, job_id) == after


def test_quantity_only_change_keeps_the_ids(db, engine, e5):  # AC-PRC-30
    job_id, _, _, iman = e5
    before = supply_rows(engine, job_id)
    job_service.update_job(
        db, job_id, PrintJobUpdate(supplies=[catalog(iman, 5), otro("Caja", 1, 500)])
    )
    after = supply_rows(engine, job_id)
    assert [row[0] for row in after] == [row[0] for row in before]
    assert after[0][4] == 5
    assert costs_of(engine, job_id)[1] == 1250


def test_removing_the_first_otro_line_reuses_the_first_stored_row(db, engine, monkeypatch):
    # AC-PRC-30: the k-th sent Otro line matches the k-th stored Otro line.
    set_kwh(150)
    printer, negro, iman = make_printer(db), make_filament(db), make_supply(db)
    job = job_service.create_job(
        db,
        job_input(
            printer,
            [(negro, 1)],
            [otro("Caja", 1, 500), catalog(iman, 1), otro("Bolsa", 2, 20)],
        ),
    )
    caja_id, iman_id, _ = (row[0] for row in supply_rows(engine, job.id))
    job_service.update_job(
        db, job.id, PrintJobUpdate(supplies=[catalog(iman, 1), otro("Bolsa", 2, 20)])
    )
    rows = supply_rows(engine, job.id)
    assert rows == [
        (iman_id, 0, iman.id, "Imán 10 mm", 1, 150),
        (caja_id, 1, None, "Bolsa", 2, 20),
    ]
    assert count_supply_lines(db) == 2
    # Adding and removing lines in one edit: new rows get new ids.
    job_service.update_job(
        db,
        job.id,
        PrintJobUpdate(supplies=[otro("Bolsa", 2, 20), otro("Cinta", 1, 7), catalog(iman, 4)]),
    )
    rows = supply_rows(engine, job.id)
    assert [row[0] for row in rows][::2] == [caja_id, iman_id]
    assert rows[1][0] not in (caja_id, iman_id)
    assert [row[1] for row in rows] == [0, 1, 2]


def test_removing_every_supply_line(db, engine, e4):
    job_id, *_ = e4
    job_service.update_job(db, job_id, PrintJobUpdate(supplies=[]))
    assert supply_rows(engine, job_id) == []
    assert costs_of(engine, job_id) == (659, 0, 659, 1400, 2000, 2700)


def test_failed_flush_rolls_back(db, engine, monkeypatch, e4):
    job_id, _, _, iman = e4
    before = (costs_of(engine, job_id), supply_rows(engine, job_id))

    def fail():
        raise RuntimeError("disk full")

    monkeypatch.setattr(db, "flush", fail)
    with pytest.raises(RuntimeError):
        job_service.update_job(db, job_id, PrintJobUpdate(supplies=[catalog(iman, 9)]))
    monkeypatch.undo()
    assert not db.new and not db.dirty and not db.deleted
    assert (costs_of(engine, job_id), supply_rows(engine, job_id)) == before


def test_delete_job_removes_its_supply_lines(db, e4):  # AC-DB-13 (supply part)
    job_id, *_ = e4
    assert count_supply_lines(db) == 2
    job_service.delete_job(db, job_id)
    assert count_supply_lines(db) == 0
    assert len(supply_service.list_supplies(db)) == 1


def test_no_supply_name_in_logs(db, monkeypatch, caplog):  # AC-LOG-01
    set_kwh(150)
    caplog.set_level(logging.DEBUG)
    printer, negro = make_printer(db), make_filament(db)
    supply = make_supply(db, name="MARCADOR-INSUMO")
    job = job_service.create_job(
        db,
        job_input(printer, [(negro, 1)], [catalog(supply, 1), otro("MARCADOR-OTRO", 1, 5)]),
    )
    job_service.update_job(
        db, job.id, PrintJobUpdate(supplies=[otro("MARCADOR-OTRO-2", 2, 5), catalog(supply, 1)])
    )
    job_service.update_job(db, job.id, PrintJobUpdate(), refresh_snapshots=True)
    job_service.recalculate_jobs(db)
    assert caplog.records
    assert_no_markers(caplog, ["MARCADOR-INSUMO", "MARCADOR-OTRO"])
