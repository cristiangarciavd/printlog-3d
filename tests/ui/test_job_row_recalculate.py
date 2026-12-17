"""The row action **Recalcular con precios actuales** on `/` (D23, #70).

AC-DSH-27 to AC-DSH-36. Each row's icon `job-{id}-recalculate` recalculates
that one job in one click, with no confirmation.
"""

import asyncio
import logging
import threading
from datetime import timedelta

import pytest
from nicegui import ui
from nicegui.testing import User

from printlog.models import Filament, Printer, PrintJob
from printlog.schemas.filament import FilamentCreate, FilamentUpdate
from printlog.schemas.print_job import PrintJobCreate
from printlog.schemas.printer import PrinterCreate, PrinterUpdate
from printlog.services import clock
from printlog.services import filament as filament_service
from printlog.services import print_job as job_service
from printlog.services import printer as printer_service
from printlog.ui import dashboard, messages
from printlog.ui.formatting import format_ars
from tests.helpers import ANA_PASSWORD, log_in, set_kwh

pytestmark = pytest.mark.asyncio

RETRIES = 50
COSTS = ("production_cost", "price_2x", "price_3x", "price_4x")
UPDATED = "Precios actualizados."
CURRENT = "Ya tenía los precios actuales."


def _catalogs(db) -> tuple[Printer, Filament]:
    printer = printer_service.create_printer(
        db, PrinterCreate(name="Bambu Lab A1", power_watts=150, spare_parts_cost=500000, useful_life_hours=5000)
    )
    filament = filament_service.create_filament(
        db, FilamentCreate(brand="Grilon3", material="PLA", color="Negro", price_per_kg=20000)
    )
    return printer, filament


def _create(db, printer, filament, **overrides) -> PrintJob:
    """The official example job (§4.3: `659` / `1400` / `2000` / `2700` / `3300` at margin 0)."""
    data = {
        "part_name": "Engranaje",
        "printer_id": printer.id,
        "filaments": [{"filament_id": filament.id, "grams_used": 27.19}],
        "print_time_minutes": 56,
        "status": "OK",
    } | overrides
    return job_service.create_job(db, PrintJobCreate(**data))


def _failed(db, printer, filament) -> PrintJob:
    return _create(db, printer, filament, status="FAILED", failure_reason="Se despegó")


def _raise_price(db, filament: Filament, price: int = 30000) -> None:
    filament_service.update_filament(db, filament.id, FilamentUpdate(price_per_kg=price))


def _job(db, job_id: int) -> PrintJob:
    db.expire_all()
    return job_service.get_job(db, job_id)


def _costs(db, job_id: int) -> tuple:
    job = _job(db, job_id)
    return tuple(getattr(job, f) for f in COSTS)


def _el(user: User, marker: str):
    """The element with `marker`, visible or not (`user.find` skips hidden ones)."""
    (element,) = [e for e in user.current_layout.descendants() if marker in e._markers]
    return element


def _has(user: User, marker: str) -> bool:
    return any(marker in e._markers for e in user.current_layout.descendants())


def _row_texts(user: User, job_id: int) -> list[str]:
    row = _el(user, f"job-{job_id}")
    return [e.text for e in row.descendants() if hasattr(e, "text")]


async def _open(user: User) -> None:
    await log_in(user, "ana", ANA_PASSWORD)
    await user.open("/")
    await user.should_see(marker="status-filter")


def _click(user: User, job_id: int) -> None:
    user.find(marker=f"job-{job_id}-recalculate").click()


async def _notified(user: User, text: str) -> None:
    await user.should_see(text, retries=RETRIES)


def _spy_reload(monkeypatch) -> list:
    reloads = []
    real_reload = dashboard.Dashboard.reload

    def counting(self):
        reloads.append(self)
        return real_reload(self)

    monkeypatch.setattr(dashboard.Dashboard, "reload", counting)
    return reloads


@pytest.mark.filterwarnings("ignore::pytest.PytestWarning")
def test_texts():
    assert messages.JOB_PRICES_UPDATED == UPDATED
    assert messages.JOB_ALREADY_CURRENT == CURRENT
    assert messages.RECALCULATE_ALL == "Recalcular con precios actuales"


async def test_every_row_has_the_action(user: User, db, ana):
    # AC-DSH-27
    printer, filament = _catalogs(db)
    ok = _create(db, printer, filament)
    failed = _failed(db, printer, filament)
    await _open(user)
    for job in (ok, failed):
        button = _el(user, f"job-{job.id}-recalculate")
        assert button.enabled
        assert button.props["icon"] == "autorenew"
        assert button.props["aria-label"] == messages.RECALCULATE_ALL
        actions = button.parent_slot.parent
        tooltips = [
            e.text
            for e in actions.descendants()
            if isinstance(e, ui.tooltip) and e.props.get("target") == f"#{button.html_id}"
        ]
        assert tooltips == [messages.RECALCULATE_ALL]
        names = [m for b in actions.default_slot.children for m in b._markers]
        assert names == [f"job-{job.id}-{n}" for n in ("edit", "delete", "quote", "recalculate")]


async def test_official_example_then_already_current(user: User, db, ana):
    # AC-DSH-28
    printer, filament = _catalogs(db)
    job = _create(db, printer, filament)
    _raise_price(db, filament)
    await _open(user)
    assert format_ars(659) in _row_texts(user, job.id)
    _click(user, job.id)  # no confirmation
    await _notified(user, UPDATED)
    assert not _el(user, "recalculate-dialog").value
    # 27.2 g at $ 30.000/kg = 816; + 21 + 93.33 = 930.33 -> 931
    assert _costs(db, job.id) == (931, 1900, 2800, 3800)
    texts = _row_texts(user, job.id)
    for value in (931, 1900, 2800, 3800):
        assert format_ars(value) in texts
    assert format_ars(659) not in texts
    updated_at = _job(db, job.id).updated_at
    user.notify.messages.clear()
    _click(user, job.id)
    await _notified(user, CURRENT)
    assert UPDATED not in user.notify.messages
    assert _job(db, job.id).updated_at == updated_at


async def test_failed_job(user: User, db, ana, monkeypatch):
    # AC-DSH-29 (AC-PRC-09 through the row action)
    printer, filament = _catalogs(db)
    job = _failed(db, printer, filament)
    printer_service.update_printer(
        db, printer.id, PrinterUpdate(power_watts=300, spare_parts_cost=1000000, useful_life_hours=5000)
    )
    _raise_price(db, filament)
    set_kwh(200)
    await _open(user)
    _click(user, job.id)
    await _notified(user, UPDATED)
    assert _costs(db, job.id) == (1059, None, None, None)
    assert _job(db, job.id).failure_reason == "Se despegó"
    texts = _row_texts(user, job.id)
    assert format_ars(1059) in texts
    assert _job(db, job.id).price_5x is None
    assert texts.count(dashboard.NO_PRICE) == 5  # the four tiers and `Insumos` (no supply line, D27)


@pytest.mark.parametrize("inactive", ["printer", "filament"])
async def test_inactive_item(user: User, db, ana, inactive):
    # AC-DSH-30 (AC-PRC-08)
    printer, filament = _catalogs(db)
    job = _create(db, printer, filament)
    _raise_price(db, filament)
    if inactive == "printer":
        printer_service.deactivate_printer(db, printer.id)
    else:
        filament_service.deactivate_filament(db, filament.id)
    await _open(user)
    _click(user, job.id)
    await _notified(user, UPDATED)
    assert _costs(db, job.id) == (931, 1900, 2800, 3800)


async def test_filter_kept_and_only_clicked_job_changes(user: User, db, ana):
    # AC-DSH-31 / AC-DSH-32
    printer, filament = _catalogs(db)
    ok = _create(db, printer, filament)
    first, second = _failed(db, printer, filament), _failed(db, printer, filament)
    _raise_price(db, filament)
    before = {j.id: (_costs(db, j.id), _job(db, j.id).updated_at) for j in (ok, second)}
    await _open(user)
    _el(user, "status-filter").value = "FAILED"
    await user.should_not_see(marker=f"job-{ok.id}")
    _click(user, first.id)
    await _notified(user, UPDATED)
    assert _el(user, "status-filter").value == "FAILED"
    assert not _has(user, f"job-{ok.id}")
    assert _has(user, f"job-{first.id}") and _has(user, f"job-{second.id}")
    assert _costs(db, first.id)[0] == 931
    after = {j.id: (_costs(db, j.id), _job(db, j.id).updated_at) for j in (ok, second)}
    assert after == before


async def test_job_deleted_in_another_tab(user: User, db, ana):
    # AC-DSH-33
    printer, filament = _catalogs(db)
    job = _create(db, printer, filament)
    await _open(user)
    job_service.delete_job(db, job.id)
    _click(user, job.id)
    await _notified(user, messages.NOT_FOUND)
    assert not _has(user, f"job-{job.id}")
    await user.should_see(messages.NO_JOBS)
    assert UPDATED not in user.notify.messages


async def test_service_error(user: User, db, ana, monkeypatch, caplog):
    # AC-DSH-34
    printer, filament = _catalogs(db)
    job = _create(db, printer, filament, part_name="PIEZA-MARCADOR-1")
    _raise_price(db, filament)
    before = (_costs(db, job.id), _job(db, job.id).updated_at)

    def boom(*args, **kwargs):
        raise RuntimeError("PIEZA-MARCADOR-1")

    monkeypatch.setattr(dashboard.job_service, "update_job", boom)
    await _open(user)
    reloads = _spy_reload(monkeypatch)
    _click(user, job.id)
    await _notified(user, messages.UNEXPECTED_ERROR)
    assert reloads == []
    assert (_costs(db, job.id), _job(db, job.id).updated_at) == before
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert len(errors) == 1
    assert errors[0].getMessage() == f"Recalculating print job {job.id} failed: RuntimeError"
    assert all("PIEZA-MARCADOR-1" not in r.getMessage() for r in caplog.records)
    caplog.clear()  # the `user` fixture fails on unexpected ERROR logs


async def test_expired_session_recalculates_nothing(user: User, db, ana, monkeypatch):
    # AC-DSH-35
    printer, filament = _catalogs(db)
    job = _create(db, printer, filament)
    _raise_price(db, filament)
    await _open(user)
    later = clock.now() + timedelta(days=2)
    monkeypatch.setattr(clock, "now", lambda: later)
    _click(user, job.id)
    await _notified(user, messages.SESSION_EXPIRED)
    await user.should_see(messages.LOGIN_BUTTON, retries=RETRIES)
    assert _costs(db, job.id)[0] == 659


async def test_disabled_while_in_flight_and_runs_once(user: User, db, ana, monkeypatch):
    # AC-DSH-36
    printer, filament = _catalogs(db)
    job = _create(db, printer, filament)
    other = _create(db, printer, filament, part_name="Otra")
    _raise_price(db, filament)
    started, release = threading.Event(), threading.Event()
    calls = []
    real = dashboard._recalculate_job

    def slow(job_id):
        calls.append(job_id)
        started.set()
        release.wait(5)
        return real(job_id)

    monkeypatch.setattr(dashboard, "_recalculate_job", slow)
    await _open(user)
    button = user.find(marker=f"job-{job.id}-recalculate")
    button.click()
    for _ in range(RETRIES):
        if started.is_set():
            break
        await asyncio.sleep(0.05)
    assert started.is_set()
    assert not _el(user, f"job-{job.id}-recalculate").enabled
    assert _el(user, f"job-{other.id}-recalculate").enabled  # one guard per row
    # A re-render while in flight (a filter change) keeps the new button disabled
    _el(user, "status-filter").value = "OK"
    assert not _el(user, f"job-{job.id}-recalculate").enabled
    assert _el(user, f"job-{other.id}-recalculate").enabled
    _click(user, job.id)  # ignored: the button is disabled
    release.set()
    await _notified(user, UPDATED)
    await asyncio.sleep(0.2)
    assert calls == [job.id]
    assert user.notify.messages.count(UPDATED) == 1
    assert _el(user, f"job-{job.id}-recalculate").enabled


async def test_multi_line_job_line_change_is_detected(user: User, db, ana):
    # AC-DSH-69 (filament part): a change on line 2 only (a new label, same cost) is a write.
    printer, filament = _catalogs(db)
    glow = filament_service.create_filament(
        db, FilamentCreate(brand="Grilon3", material="PLA", color="Glow", price_per_kg=35000)
    )
    filaments = [
        {"filament_id": filament.id, "grams_used": 27.19},
        {"filament_id": glow.id, "grams_used": 10.5},
    ]
    job = _create(db, printer, filament, filaments=filaments)
    assert _costs(db, job.id) == (1026, 2100, 3100, 4200)
    filament_service.update_filament(db, glow.id, FilamentUpdate(color="Brillo"))
    await _open(user)
    _click(user, job.id)
    await _notified(user, UPDATED)
    labels = [line.filament_label_snapshot for line in _job(db, job.id).filament_lines]
    assert labels == ["PLA Negro (Grilon3)", "PLA Brillo (Grilon3)"]
    assert _costs(db, job.id) == (1026, 2100, 3100, 4200)
    user.notify.messages.clear()
    _click(user, job.id)
    await _notified(user, CURRENT)
