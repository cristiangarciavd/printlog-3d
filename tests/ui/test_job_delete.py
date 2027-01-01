"""**Eliminar** on `/` under the `User` fixture (spec §5 *Row Actions*, #37).

AC-JOB-24, AC-JOB-26 (delete part), AC-ERR-07 (delete part).

The confirmation is the one dialog marked `delete-dialog`, with its title
`delete-title` and its buttons `delete-cancel` / `delete-confirm`.
"""

import asyncio
import io
import logging
from datetime import timedelta

import pytest
from nicegui.testing import User
from PIL import Image

from printlog.models import Filament, Printer, PrintJob
from printlog.schemas.filament import FilamentCreate
from printlog.schemas.print_job import PrintJobCreate
from printlog.schemas.printer import PrinterCreate
from printlog.services import clock
from printlog.services import filament as filament_service
from printlog.services import print_job as job_service
from printlog.services import printer as printer_service
from printlog.ui import dashboard, messages
from tests.helpers import ANA_PASSWORD, assert_no_markers, log_in

pytestmark = pytest.mark.asyncio

RETRIES = 50


def _png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (40, 30), (200, 10, 10)).save(out, format="PNG")
    return out.getvalue()


def _catalogs(db) -> tuple[Printer, Filament]:
    printer = printer_service.create_printer(
        db, PrinterCreate(name="Bambu Lab A1", power_watts=150, spare_parts_cost=500000, useful_life_hours=5000)
    )
    filament = filament_service.create_filament(
        db, FilamentCreate(brand="Grilon3", material="PLA", color="Negro", price_per_kg=20000)
    )
    return printer, filament


def _create(db, printer, filament, image: bytes | None = None, **overrides) -> PrintJob:
    data = {
        "part_name": "Engranaje",
        "printer_id": printer.id,
        "filaments": [{"filament_id": filament.id, "grams_used": 27.19}],
        "print_time_minutes": 56,
        "status": "OK",
    } | overrides
    if image is None:
        return job_service.create_job(db, PrintJobCreate(**data))
    return job_service.create_job(db, PrintJobCreate(**data), "replace", image)


def _jobs(db) -> list[PrintJob]:
    db.expire_all()
    return job_service.list_jobs(db, page_size=50).items


def _uploads(settings) -> list[str]:
    folder = settings.upload_dir
    return sorted(p.name for p in folder.iterdir()) if folder.exists() else []


def _el(user: User, marker: str):
    """The element with `marker`, visible or not (`user.find` skips hidden ones)."""
    (element,) = [e for e in user.current_layout.descendants() if marker in e._markers]
    return element


def _has(user: User, marker: str) -> bool:
    return any(marker in e._markers for e in user.current_layout.descendants())


def _confirm_open(user: User) -> bool:
    return _el(user, "delete-dialog").value


async def _open(user: User) -> None:
    await log_in(user, "ana", ANA_PASSWORD)
    await user.open("/")
    await user.should_see(marker="status-filter")


async def _ask(user: User, job_id: int) -> None:
    user.find(marker=f"job-{job_id}-delete").click()
    await user.should_see(marker="delete-confirm")
    assert _confirm_open(user)


async def _notified(user: User, text: str) -> None:
    await user.should_see(text, retries=RETRIES)


async def _closed(user: User) -> None:
    for _ in range(RETRIES):
        if not _confirm_open(user):
            return
        await asyncio.sleep(0.05)
    raise AssertionError("the delete confirmation is still open")


async def test_confirm_deletes_job_and_image(user: User, db, ana, settings):
    # AC-JOB-24
    printer, filament = _catalogs(db)
    job = _create(db, printer, filament, image=_png())
    assert _uploads(settings) == [job.image_path]
    await _open(user)
    await _ask(user, job.id)
    assert _el(user, "delete-title").text == "¿Eliminar «Engranaje»?"
    await user.should_see(messages.DELETE_JOB_TEXT)
    user.find(marker="delete-confirm").click()
    await _notified(user, messages.JOB_DELETED)
    assert not _confirm_open(user)
    assert not _has(user, f"job-{job.id}")
    await user.should_see(messages.NO_JOBS)
    assert _jobs(db) == []
    assert _uploads(settings) == []


@pytest.mark.parametrize("close", ["cancel", "outside"])
async def test_cancel_changes_nothing(user: User, db, ana, settings, close, monkeypatch):
    # AC-JOB-24 (cancel part): **Cancelar**, Esc or an outside click
    printer, filament = _catalogs(db)
    job = _create(db, printer, filament, image=_png())
    calls = []
    monkeypatch.setattr(dashboard, "_delete_job", lambda *args: calls.append(args))
    await _open(user)
    await _ask(user, job.id)
    if close == "cancel":
        user.find(marker="delete-cancel").click()
    else:  # what Quasar sends for Esc / an outside click on a non-persistent dialog
        _el(user, "delete-dialog").value = False
    await _closed(user)
    assert not _el(user, "delete-dialog").props.get("persistent")
    assert calls == []
    assert [j.id for j in _jobs(db)] == [job.id]
    assert _uploads(settings) == [job.image_path]
    assert _has(user, f"job-{job.id}")


async def test_long_part_name_title(user: User, db, ana):
    printer, filament = _catalogs(db)
    name = "P" * 150
    job = _create(db, printer, filament, part_name=name)
    await _open(user)
    await _ask(user, job.id)
    title = _el(user, "delete-title")
    assert title.text == f"¿Eliminar «{name}»?"
    assert title._style.get("overflow-wrap") == "anywhere"  # the long name wraps


async def test_filter_kept_after_delete(user: User, db, ana):
    printer, filament = _catalogs(db)
    failed = _create(db, printer, filament, status="FAILED", failure_reason="Se despegó")
    ok = _create(db, printer, filament)
    await _open(user)
    _el(user, "status-filter").value = "FAILED"
    await user.should_not_see(marker=f"job-{ok.id}")
    await _ask(user, failed.id)
    user.find(marker="delete-confirm").click()
    await _notified(user, messages.JOB_DELETED)
    assert _el(user, "status-filter").value == "FAILED"
    await user.should_see(messages.NO_FILTERED_JOBS)
    assert not _has(user, f"job-{ok.id}")
    assert [j.id for j in _jobs(db)] == [ok.id]


async def test_deleted_in_another_tab(user: User, db, ana):
    # AC-JOB-26 (delete part)
    printer, filament = _catalogs(db)
    gone = _create(db, printer, filament, part_name="Borrada")
    kept = _create(db, printer, filament, part_name="Queda")
    await _open(user)
    await _ask(user, gone.id)
    job_service.delete_job(db, gone.id)
    user.find(marker="delete-confirm").click()
    await _notified(user, messages.NOT_FOUND)
    assert not _confirm_open(user)
    assert messages.JOB_DELETED not in user.notify.messages
    assert not _has(user, f"job-{gone.id}")
    assert _has(user, f"job-{kept.id}")


async def test_unexpected_error_keeps_confirmation(user: User, db, ana, monkeypatch, caplog):
    printer, filament = _catalogs(db)
    job = _create(db, printer, filament, part_name="PIEZA-MARCADOR-1")

    def boom(job_id):
        raise RuntimeError("disk on fire")

    monkeypatch.setattr(dashboard, "_delete_job", boom)
    await _open(user)
    await _ask(user, job.id)
    user.find(marker="delete-confirm").click()
    await _notified(user, messages.UNEXPECTED_ERROR)
    assert _confirm_open(user)
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert len(errors) == 1 and "RuntimeError" in errors[0].getMessage()
    assert_no_markers(caplog, ["PIEZA-MARCADOR-1"])
    assert [j.id for j in _jobs(db)] == [job.id]
    caplog.clear()  # the `user` fixture fails on unexpected ERROR logs


async def test_reload_failure_shows_generic_notify(user: User, db, ana, monkeypatch, caplog):
    printer, filament = _catalogs(db)
    job = _create(db, printer, filament)
    await _open(user)
    await _ask(user, job.id)

    def broken_load(self):
        raise RuntimeError("db gone")

    monkeypatch.setattr(dashboard.Dashboard, "load", broken_load)
    user.find(marker="delete-confirm").click()
    await _notified(user, messages.UNEXPECTED_ERROR)
    assert messages.JOB_DELETED not in user.notify.messages
    assert not _confirm_open(user)
    assert _jobs(db) == []
    caplog.clear()  # the reload failure is logged with its traceback


async def test_expired_session_deletes_nothing(user: User, db, ana, monkeypatch):
    printer, filament = _catalogs(db)
    job = _create(db, printer, filament)
    await _open(user)
    await _ask(user, job.id)
    later = clock.now() + timedelta(days=2)
    monkeypatch.setattr(clock, "now", lambda: later)
    user.find(marker="delete-confirm").click()
    await _notified(user, messages.SESSION_EXPIRED)
    await user.should_see(messages.LOGIN_BUTTON, retries=RETRIES)
    assert [j.id for j in _jobs(db)] == [job.id]


async def test_double_click_deletes_once(user: User, db, ana, monkeypatch):
    printer, filament = _catalogs(db)
    job = _create(db, printer, filament)
    calls = []
    real = dashboard._delete_job

    def counting(job_id):
        calls.append(job_id)
        real(job_id)

    monkeypatch.setattr(dashboard, "_delete_job", counting)
    await _open(user)
    await _ask(user, job.id)
    confirm = user.find(marker="delete-confirm")
    confirm.click()
    confirm.click()
    await _notified(user, messages.JOB_DELETED)
    await asyncio.sleep(0.2)
    assert calls == [job.id]
    assert user.notify.messages.count(messages.JOB_DELETED) == 1


async def test_edit_then_delete(user: User, db, ana):
    # AC-ERR-07: edit and save a change, then delete
    printer, filament = _catalogs(db)
    job = _create(db, printer, filament)
    await _open(user)
    user.find(marker=f"job-{job.id}-edit").click()
    await user.should_see(messages.EDIT_JOB)
    user.find(marker="job-time-hours").clear().type("1")  # 56 min -> 1 h 56 min (D33 split)
    user.find(marker="job-save").click()
    await _notified(user, messages.JOB_SAVED)
    await _ask(user, job.id)
    user.find(marker="delete-confirm").click()
    await _notified(user, messages.JOB_DELETED)
    assert _jobs(db) == []
