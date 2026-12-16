"""The job list with supply costs (decision D27, #96).

AC-PRC-21 / AC-DSH-63 (`Costo` part): `Costo` shows `total_cost`; a `FAILED`
job shows its total and `—` tiers. AC-DSH-69: the row and bulk
**Recalcular con precios actuales** refresh the catalog supply lines, keep
the **Otro** ones, and notify as before. The `Insumos` column is #98.
"""

import pytest
from nicegui.testing import User

from printlog import config
from printlog.models import PrintJob
from printlog.schemas.filament import FilamentCreate, FilamentUpdate
from printlog.schemas.print_job import PrintJobCreate
from printlog.schemas.printer import PrinterCreate, PrinterUpdate
from printlog.schemas.supply import SupplyCreate, SupplyUpdate
from printlog.services import filament as filament_service
from printlog.services import print_job as job_service
from printlog.services import printer as printer_service
from printlog.services import supply as supply_service
from tests.helpers import ANA_PASSWORD, log_in

pytestmark = pytest.mark.asyncio

RETRIES = 50
COSTS = ("production_cost", "supplies_cost", "total_cost", "price_2x", "price_3x", "price_4x")


@pytest.fixture
def e4_catalog(db, monkeypatch):
    monkeypatch.setenv("DEFAULT_KWH_COST", "150")
    config.get_settings.cache_clear()
    printer = printer_service.create_printer(
        db, PrinterCreate(name="Bambu Lab A1", power_watts=150, wear_cost_per_hour=100)
    )
    filament = filament_service.create_filament(
        db, FilamentCreate(brand="Grilon3", material="PLA", color="Negro", price_per_kg=20000)
    )
    iman = supply_service.create_supply(db, SupplyCreate(name="Imán 10 mm", unit_cost=150))
    return printer, filament, iman


def _e4(db, printer, filament, iman, **overrides) -> PrintJob:
    data = {
        "part_name": "Engranaje",
        "printer_id": printer.id,
        "filaments": [{"filament_id": filament.id, "grams_used": 27.19}],
        "supplies": [
            {"supply_id": iman.id, "quantity": 2},
            {"supply_id": None, "quantity": 1, "name": "Caja", "unit_cost": 500},
        ],
        "print_time_minutes": 56,
        "status": "OK",
    } | overrides
    return job_service.create_job(db, PrintJobCreate(**data))


def _change_catalog(db, monkeypatch, printer, filament, iman) -> None:
    """E7: AC-PRC-06's catalog changes and `Imán 10 mm` -> 200."""
    printer_service.update_printer(
        db, printer.id, PrinterUpdate(name="A1 mod", power_watts=300, wear_cost_per_hour=200)
    )
    filament_service.update_filament(
        db, filament.id, FilamentUpdate(color="Gris", price_per_kg=30000)
    )
    supply_service.update_supply(db, iman.id, SupplyUpdate(unit_cost=200))
    monkeypatch.setenv("DEFAULT_KWH_COST", "200")
    config.get_settings.cache_clear()


def _costs(db, job_id: int) -> tuple:
    db.expire_all()
    job = job_service.get_job(db, job_id)
    return tuple(getattr(job, f) for f in COSTS)


def _otro_cost(db, job_id: int) -> int:
    db.expire_all()
    (line,) = [x for x in job_service.get_job(db, job_id).supply_lines if x.supply_id is None]
    return line.unit_cost_snapshot


def _row(user: User, job_id: int) -> list[str]:
    (row,) = user.find(marker=f"job-{job_id}").elements
    return [t for e in row.descendants() if (t := getattr(e, "text", None))]


async def _open(user: User) -> None:
    await log_in(user, "ana", ANA_PASSWORD)
    await user.open("/")
    await user.should_see(marker="status-filter")


async def test_costo_shows_the_total_cost(user: User, db, ana, e4_catalog):
    # AC-PRC-21, AC-DSH-63 (`Costo` part)
    printer, filament, iman = e4_catalog
    ok = _e4(db, printer, filament, iman)
    failed = _e4(db, printer, filament, iman, status="FAILED", failure_reason="Se despegó")
    await _open(user)
    ok_row = _row(user, ok.id)
    for text in ("$ 1.459", "$ 2.118", "$ 2.777", "$ 3.436"):
        assert text in ok_row
    assert "$ 659" not in ok_row
    failed_row = _row(user, failed.id)
    assert "$ 1.459" in failed_row
    assert "$ 659" not in failed_row
    assert failed_row.count("—") == 3


async def test_row_recalculation_with_supplies(user: User, db, ana, e4_catalog, monkeypatch):
    # AC-DSH-69 (row): catalog supply recaptured, Otro kept, the usual notify.
    printer, filament, iman = e4_catalog
    job = _e4(db, printer, filament, iman)
    _change_catalog(db, monkeypatch, printer, filament, iman)
    await _open(user)
    user.find(marker=f"job-{job.id}-recalculate").click()
    await user.should_see("Precios actualizados.", retries=RETRIES)
    assert _costs(db, job.id) == (1059, 900, 1959, 3018, 4077, 5136)
    assert _otro_cost(db, job.id) == 500
    assert "$ 1.959" in _row(user, job.id)


async def test_bulk_recalculation_with_supplies(user: User, db, ana, e4_catalog, monkeypatch):
    # AC-DSH-69 (bulk): the OK and the FAILED job; the usual notify.
    printer, filament, iman = e4_catalog
    ok = _e4(db, printer, filament, iman)
    failed = _e4(db, printer, filament, iman, status="FAILED", failure_reason="x")
    _change_catalog(db, monkeypatch, printer, filament, iman)
    await _open(user)
    user.find(marker="recalculate-all").click()
    await user.should_see(marker="recalculate-confirm")
    user.find(marker="recalculate-confirm").click()
    await user.should_see("Se recalcularon 2 trabajos.", retries=RETRIES)
    assert _costs(db, ok.id) == (1059, 900, 1959, 3018, 4077, 5136)
    assert _costs(db, failed.id) == (1059, 900, 1959, None, None, None)
    assert _otro_cost(db, ok.id) == _otro_cost(db, failed.id) == 500
