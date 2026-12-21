"""**Recalcular con precios actuales** on `/` under the `User` fixture (D15, #51).

AC-DSH-18 to AC-DSH-23. The button is marked `recalculate-all`; the
confirmation is the one dialog marked `recalculate-dialog`, with its title
`recalculate-title` and its buttons `recalculate-cancel` / `recalculate-confirm`.
"""

import asyncio
import logging
from datetime import timedelta

import pytest
from nicegui.testing import User

from printlog.models import Filament, Printer, PrintJob
from printlog.schemas.filament import FilamentCreate, FilamentUpdate
from printlog.schemas.print_job import PrintJobCreate
from printlog.schemas.printer import PrinterCreate
from printlog.services import clock
from printlog.services import filament as filament_service
from printlog.services import print_job as job_service
from printlog.services import printer as printer_service
from printlog.ui import dashboard, messages
from printlog.ui.formatting import format_ars
from tests.helpers import ANA_PASSWORD, log_in

pytestmark = pytest.mark.asyncio

RETRIES = 50
COSTS = ("production_cost", "price_2x", "price_3x", "price_4x")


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


def _costs(db) -> dict[int, tuple]:
    db.expire_all()
    return {j.id: tuple(getattr(j, f) for f in COSTS) for j in job_service.list_jobs(db, page_size=50).items}


def _el(user: User, marker: str):
    """The element with `marker`, visible or not (`user.find` skips hidden ones)."""
    (element,) = [e for e in user.current_layout.descendants() if marker in e._markers]
    return element


def _confirm_open(user: User) -> bool:
    return _el(user, "recalculate-dialog").value


def _enabled(user: User) -> bool:
    return _el(user, "recalculate-all").enabled


def _row_texts(user: User, job_id: int) -> list[str]:
    row = _el(user, f"job-{job_id}")
    return [e.text for e in row.descendants() if hasattr(e, "text")]


async def _open(user: User) -> None:
    await log_in(user, "ana", ANA_PASSWORD)
    await user.open("/")
    await user.should_see(marker="status-filter")


def _filter(user: User, value: str) -> None:
    _el(user, "status-filter").value = value


async def _ask(user: User) -> None:
    user.find(marker="recalculate-all").click()
    await user.should_see(marker="recalculate-confirm")
    assert _confirm_open(user)


async def _notified(user: User, text: str) -> None:
    await user.should_see(text, retries=RETRIES)


async def _closed(user: User) -> None:
    for _ in range(RETRIES):
        if not _confirm_open(user):
            return
        await asyncio.sleep(0.05)
    raise AssertionError("the recalculation confirmation is still open")


async def test_official_example_recalculated(user: User, db, ana):
    printer, filament = _catalogs(db)
    job = _create(db, printer, filament)
    assert _costs(db)[job.id] == (659, 1400, 2000, 2700)
    _raise_price(db, filament)
    await _open(user)
    assert format_ars(659) in _row_texts(user, job.id)
    await _ask(user)
    assert _el(user, "recalculate-title").text == "¿Recalcular 1 trabajo con los precios actuales?"
    await user.should_see(messages.RECALCULATE_TEXT)
    assert _el(user, "recalculate-text").text == (  # AC-DSH-74
        "Se actualizan el costo y los precios sugeridos con los valores actuales de los "
        "catálogos y de las variables (kWh y margen de error). La mano de obra no cambia. "
        "No se puede deshacer."
    )
    user.find(marker="recalculate-confirm").click()
    await _notified(user, "Se recalculó 1 trabajo.")
    assert not _confirm_open(user)
    # 27.2 g at $ 30.000/kg = 816; + 21 + 93.33 = 930.33 -> 931
    assert _costs(db)[job.id] == (931, 1900, 2800, 3800)
    texts = _row_texts(user, job.id)
    for value in (931, 1900, 2800, 3800):
        assert format_ars(value) in texts
    assert format_ars(659) not in texts


async def test_filter_failed_only(user: User, db, ana):
    # AC-DSH-19 / AC-DSH-20
    printer, filament = _catalogs(db)
    failed = [_failed(db, printer, filament) for _ in range(3)]
    ok = [_create(db, printer, filament) for _ in range(2)]
    before = _costs(db)
    _raise_price(db, filament)
    await _open(user)
    _filter(user, "FAILED")
    await user.should_not_see(marker=f"job-{ok[0].id}")
    await _ask(user)
    assert _el(user, "recalculate-title").text == "¿Recalcular 3 trabajos con los precios actuales?"
    await user.should_see(messages.CANCEL)
    await user.should_see(messages.RECALCULATE)
    user.find(marker="recalculate-confirm").click()
    await _notified(user, "Se recalcularon 3 trabajos.")
    assert not _confirm_open(user)
    assert _el(user, "status-filter").value == "FAILED"
    await user.should_not_see(marker=f"job-{ok[0].id}")
    after = _costs(db)
    for job in failed:
        assert after[job.id] != before[job.id]
        assert after[job.id][0] == 931
    for job in ok:
        assert after[job.id] == before[job.id]
    # run again: nothing left to change
    await _ask(user)
    user.find(marker="recalculate-confirm").click()
    await _notified(user, messages.JOBS_ALREADY_CURRENT)
    assert _costs(db) == after


@pytest.mark.parametrize("close", ["cancel", "outside"])
async def test_cancel_changes_nothing(user: User, db, ana, close, monkeypatch):
    # AC-DSH-19 (cancel part): **Cancelar**, Esc or an outside click
    printer, filament = _catalogs(db)
    _create(db, printer, filament)
    _raise_price(db, filament)
    before = _costs(db)
    calls = []
    monkeypatch.setattr(dashboard, "_recalculate_jobs", lambda *args: calls.append(args))
    await _open(user)
    await _ask(user)
    if close == "cancel":
        cancel = _el(user, "recalculate-cancel")
        assert cancel.props.get("flat") is True
        user.find(marker="recalculate-cancel").click()
    else:  # what Quasar sends for Esc / an outside click on a non-persistent dialog
        _el(user, "recalculate-dialog").value = False
    await _closed(user)
    assert not _el(user, "recalculate-dialog").props.get("persistent")
    assert calls == []
    assert _costs(db) == before


async def test_second_click_opens_no_second_confirmation(user: User, db, ana, monkeypatch):
    printer, filament = _catalogs(db)
    _create(db, printer, filament)
    await _open(user)
    reads = []
    real = job_service.count_jobs

    def counting(db, filters=None):
        reads.append(filters.status)
        return real(db, filters)

    monkeypatch.setattr(dashboard.job_service, "count_jobs", counting)
    button = user.find(marker="recalculate-all")
    button.click()
    button.click()
    await user.should_see(marker="recalculate-confirm")
    assert reads == [None]
    assert _confirm_open(user)


async def test_button_disabled_without_matching_jobs(user: User, db, ana):
    # AC-DSH-18
    printer, filament = _catalogs(db)
    await _open(user)
    assert not _enabled(user)  # no jobs at all
    _create(db, printer, filament)  # only an OK job
    _filter(user, "FAILED")
    await user.should_see(messages.NO_FILTERED_JOBS)
    assert not _enabled(user)
    _filter(user, "OK")
    await user.should_not_see(messages.NO_FILTERED_JOBS)
    assert _enabled(user)
    _filter(user, "FAILED")
    await user.should_see(messages.NO_FILTERED_JOBS)
    assert not _enabled(user)
    _filter(user, dashboard.ALL)
    await user.should_not_see(messages.NO_FILTERED_JOBS)
    assert _enabled(user)


async def test_jobs_gone_since_render_disables_button(user: User, db, ana):
    printer, filament = _catalogs(db)
    job = _create(db, printer, filament)
    await _open(user)
    assert _enabled(user)
    job_service.delete_job(db, job.id)  # e.g. in another tab
    user.find(marker="recalculate-all").click()
    await user.should_see(messages.NO_JOBS)
    assert not _confirm_open(user)
    assert not _enabled(user)


async def test_more_than_one_page(user: User, db, ana):
    # AC-DSH-21, D31: every matching job on every page, not only the page shown
    printer, filament = _catalogs(db)
    for _ in range(12):
        _create(db, printer, filament)
    _raise_price(db, filament)
    await _open(user)
    await user.should_see("1–10 de 12")
    await _ask(user)
    assert _el(user, "recalculate-title").text == "¿Recalcular 12 trabajos con los precios actuales?"
    user.find(marker="recalculate-confirm").click()
    await _notified(user, "Se recalcularon 12 trabajos.")
    assert {c[0] for c in _costs(db).values()} == {931}


async def test_thousands_in_title(user: User, db, ana, monkeypatch):
    # AC-DSH-21: 1234 through a patched `count_jobs`
    printer, filament = _catalogs(db)
    _create(db, printer, filament)
    await _open(user)
    monkeypatch.setattr(dashboard.job_service, "count_jobs", lambda db, filters=None: 1234)
    await _ask(user)
    assert _el(user, "recalculate-title").text == "¿Recalcular 1.234 trabajos con los precios actuales?"


async def test_service_error(user: User, db, ana, monkeypatch, caplog):
    # AC-DSH-23
    printer, filament = _catalogs(db)
    _create(db, printer, filament, part_name="PIEZA-MARCADOR-1")
    _raise_price(db, filament)
    before = _costs(db)

    def boom(db, filters=None):
        raise RuntimeError("PIEZA-MARCADOR-1")

    monkeypatch.setattr(dashboard.job_service, "recalculate_jobs", boom)
    await _open(user)
    await _ask(user)
    reloads = []
    real_reload = dashboard.Dashboard.reload

    def counting(self):
        reloads.append(self)
        return real_reload(self)

    monkeypatch.setattr(dashboard.Dashboard, "reload", counting)
    user.find(marker="recalculate-confirm").click()
    await _notified(user, messages.UNEXPECTED_ERROR)
    await _closed(user)
    assert reloads == []
    assert _costs(db) == before
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert len(errors) == 1 and errors[0].getMessage().endswith("RuntimeError")
    assert all("PIEZA-MARCADOR-1" not in r.getMessage() for r in caplog.records)
    caplog.clear()  # the `user` fixture fails on unexpected ERROR logs


async def test_reload_failure_shows_generic_notify(user: User, db, ana, monkeypatch, caplog):
    printer, filament = _catalogs(db)
    job = _create(db, printer, filament)
    _raise_price(db, filament)
    await _open(user)
    await _ask(user)

    def broken_load(self):
        raise RuntimeError("db gone")

    monkeypatch.setattr(dashboard.Dashboard, "load", broken_load)
    user.find(marker="recalculate-confirm").click()
    await _notified(user, messages.UNEXPECTED_ERROR)
    assert "Se recalculó 1 trabajo." not in user.notify.messages
    assert not _confirm_open(user)
    assert _costs(db)[job.id][0] == 931
    caplog.clear()  # the reload failure is logged with its traceback


async def test_expired_session_recalculates_nothing(user: User, db, ana, monkeypatch):
    # AC-DSH-22
    printer, filament = _catalogs(db)
    _create(db, printer, filament)
    _raise_price(db, filament)
    before = _costs(db)
    await _open(user)
    await _ask(user)
    later = clock.now() + timedelta(days=2)
    monkeypatch.setattr(clock, "now", lambda: later)
    user.find(marker="recalculate-confirm").click()
    await _notified(user, messages.SESSION_EXPIRED)
    await user.should_see(messages.LOGIN_BUTTON, retries=RETRIES)
    assert _costs(db) == before


async def test_double_click_recalculates_once(user: User, db, ana, monkeypatch):
    printer, filament = _catalogs(db)
    _create(db, printer, filament)
    _raise_price(db, filament)
    calls = []
    real = dashboard._recalculate_jobs

    def counting(filters):
        calls.append(filters)
        return real(filters)

    monkeypatch.setattr(dashboard, "_recalculate_jobs", counting)
    await _open(user)
    await _ask(user)
    confirm = user.find(marker="recalculate-confirm")
    confirm.click()
    confirm.click()
    await _notified(user, "Se recalculó 1 trabajo.")
    await asyncio.sleep(0.2)
    assert calls == [job_service.JobFilter()]
    assert user.notify.messages.count("Se recalculó 1 trabajo.") == 1
