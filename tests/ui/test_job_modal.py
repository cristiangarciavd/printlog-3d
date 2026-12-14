"""The job create / edit modal under the `User` fixture (spec §5, §7 *UI tests* 3 and 4).

AC-UIT-04 (extended), AC-UIT-05; AC-JOB-15 (UI part), 26 (edit part), 29,
30, 34, 36, 38, 40, 41, 43, 44, 45 to 49, 50; AC-PRS-02 (grams); AC-ERR-02, 05, 06, 07
(edit part); AC-DSH-13; AC-CAT-08 / 18 (selector part); D22 (date only).

Inputs are marked `job-{field}` (see `ui/job_modal.py`); selectors and the
status toggle are set through their `value`, like a user's pick.
"""

import asyncio
import logging
import threading
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from nicegui import ui
from nicegui.testing import User

from printlog.config import get_settings
from printlog.models import Filament, Printer, PrintJob
from printlog.schemas.filament import FilamentUpdate
from printlog.schemas.print_job import PrintJobUpdate
from printlog.services import clock
from printlog.services import filament as filament_service
from printlog.services import print_job as job_service
from printlog.services import printer as printer_service
from printlog.services.errors import DomainError, ErrorCode
from printlog.ui import dashboard, job_modal, messages
from printlog.ui.formatting import format_int
from tests.helpers import ANA_PASSWORD, assert_no_markers, log_in

pytestmark = pytest.mark.asyncio

RETRIES = 50


def _printer(db, name="Bambu Lab A1", watts=150, wear=100, active=True) -> Printer:
    printer = Printer(
        name=name, power_watts=watts, wear_cost_per_hour=wear, is_active=active, created_at=clock.now()
    )
    db.add(printer)
    db.commit()
    return printer


def _filament(db, material="PLA", color="Negro", brand="Grilon3", price=20000, active=True) -> Filament:
    filament = Filament(
        material=material, color=color, brand=brand, price_per_kg=price, is_active=active,
        created_at=clock.now(),
    )
    db.add(filament)
    db.commit()
    return filament


def _jobs(db) -> list[PrintJob]:
    db.expire_all()
    return job_service.list_jobs(db)


async def _open_page(user: User) -> None:
    await log_in(user, "ana", ANA_PASSWORD)
    await user.open("/")
    await user.should_see(marker="status-filter")


def _el(user: User, marker: str):
    """The element with `marker`, visible or not (`user.find` skips hidden ones)."""
    (element,) = [e for e in user.current_layout.descendants() if marker in e._markers]
    return element


def _type(user: User, field: str, text: str) -> None:
    user.find(marker=f"job-{field}").clear().type(text)


def _set(user: User, field: str, value) -> None:
    _el(user, f"job-{field}").value = value


def _dialog_open(user: User) -> bool:
    return _el(user, "job-dialog").value


async def _closed(user: User) -> None:
    """Wait until the job modal is closed (its content stays in the element tree)."""
    for _ in range(RETRIES):
        if not _dialog_open(user):
            return
        await asyncio.sleep(0.05)
    raise AssertionError("the job modal is still open")


def _preview(user: User) -> list[str]:
    return [_el(user, f"job-preview-{k}").text for k in ("cost", "2x", "3x", "4x")]


def _new_job_button(user: User):
    """The one visible **Nueva impresión** (the empty state's replaces the toolbar's)."""
    found = [
        e
        for marker in ("new-job", "new-job-empty")
        for e in user.current_layout.descendants()
        if marker in e._markers and e.visible
    ]
    (button,) = found
    return button


async def _new(user: User) -> None:
    user.find(marker=next(iter(_new_job_button(user)._markers))).click()
    await user.should_see(messages.JOB_GRAMS)
    assert _el(user, "job-dialog").value


def _fill(user: User, part="Soporte", grams="27,19", minutes="56") -> None:
    _type(user, "part_name", part)
    _type(user, "grams", grams)
    _type(user, "minutes", minutes)


async def _notified(user: User, text: str) -> None:
    await user.should_see(text, retries=RETRIES)


def _save(user: User) -> None:
    user.find(marker="job-save").click()


def _save_enabled(user: User) -> bool:
    """**Guardar**'s state (D20); `User.click()` ignores a disabled element."""
    return _el(user, "job-save").enabled


async def _create_via_modal(user: User) -> None:
    await _new(user)
    _fill(user)
    _save(user)
    await _notified(user, messages.JOB_CREATED)


# --- Create ---


async def test_official_example_preview_and_save(user: User, db, ana):
    # UI test 4 / AC-UIT-05 (one printer, one filament: both preselected)
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _new(user)
    await user.should_see(messages.NEW_JOB)
    assert _preview(user) == ["—"] * 4
    assert _el(user, "job-preview-hint").visible
    _fill(user)
    await user.should_see("= 27,2 g")
    await user.should_see("= 56 min")
    assert _preview(user) == ["$ 659", "$ 1.318", "$ 1.977", "$ 2.636"]
    assert not _el(user, "job-preview-hint").visible
    _save(user)
    await _notified(user, messages.JOB_CREATED)
    assert not _dialog_open(user)
    (job,) = _jobs(db)
    assert (job.grams_used, job.production_cost) == (Decimal("27.2"), 659)
    await user.should_see("$ 659")
    row = _el(user, f"job-{job.id}")
    assert "$ 659" in [getattr(e, "text", None) for e in row.descendants()]


async def test_new_job_enabled_with_active_items(user: User, db, ana):
    # UI test 3 extended / AC-UIT-04
    printer = _printer(db, active=False)
    _filament(db)
    await _open_page(user)
    assert not _new_job_button(user).enabled
    printer_service.reactivate_printer(db, printer.id)
    await user.open("/")
    await user.should_see(marker="new-job-empty")
    assert _el(user, "new-job-empty").enabled
    user.find(marker="new-job-empty").click()
    await user.should_see(messages.JOB_GRAMS)
    assert _dialog_open(user)


async def test_create_defaults(user: User, db, ana):
    # AC-JOB-38: one printer, two filaments
    printer = _printer(db)
    _filament(db)
    _filament(db, "PETG", "Rojo", "Printalot")
    await _open_page(user)
    before = clock.now().astimezone(ZoneInfo(get_settings().timezone))
    await _new(user)
    assert _el(user, "job-printer_id").value == printer.id
    assert _el(user, "job-filament_id").value is None
    assert _el(user, "job-filament_id").props["display-value"] == messages.CHOOSE_FILAMENT
    assert _el(user, "job-status").value == "OK"
    assert not _el(user, "job-failure_reason").visible
    assert _el(user, "job-date").value == before.strftime("%d/%m/%Y")
    # D22: date only, no time input
    markers = {m for e in user.current_layout.descendants() for m in e._markers}
    assert "job-time" not in markers
    assert not [e for e in user.current_layout.descendants() if isinstance(e, ui.time)]


async def test_empty_filament_is_required(user: User, db, ana):
    # AC-JOB-43
    _printer(db)
    _filament(db)
    _filament(db, "PETG", "Rojo", "Printalot")
    await _open_page(user)
    await _new(user)
    _fill(user)
    _save(user)
    await user.should_see(messages.REQUIRED_CHOICE)
    assert _el(user, "job-filament_id").error == messages.REQUIRED_CHOICE
    assert _dialog_open(user)
    assert _jobs(db) == []


async def test_dot_decimal_grams_and_hint(user: User, db, ana):
    # AC-PRS-02 (grams), AC-PRS-05, AC-ERR-02
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _new(user)
    _fill(user, grams="27.32")
    assert _preview(user) == ["—"] * 4
    _save(user)
    await user.should_see(messages.DECIMAL_COMMA)
    assert _el(user, "job-grams").error == messages.DECIMAL_COMMA
    assert _jobs(db) == []
    _type(user, "grams", "1.234")  # a change clears the error
    assert _el(user, "job-grams").error is None
    await user.should_see("¿Quisiste decir 1,234?")
    await user.should_see("= 1.234,0 g")


async def test_inline_errors_all_at_once(user: User, db, ana):
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _new(user)
    _type(user, "minutes", "0")
    _type(user, "date", "31/02/2026")
    _save(user)
    await user.should_see(messages.INVALID_DATE)
    assert _el(user, "job-part_name").error == messages.REQUIRED
    assert _el(user, "job-grams").error == messages.INVALID_NUMBER
    assert _el(user, "job-minutes").error == "Tiene que ser al menos 1."
    assert _el(user, "job-date").error == messages.INVALID_DATE
    assert _jobs(db) == []


async def test_failed_needs_a_reason_and_hides_tiers(user: User, db, ana):
    # AC-JOB-37 (UI), failure_reason_required under its field
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _new(user)
    _fill(user)
    _set(user, "status", "FAILED")
    assert _el(user, "job-failure_reason").visible
    assert _preview(user) == ["$ 659", "—", "—", "—"]
    _save(user)
    message = messages.ERROR_MESSAGES[job_service.ErrorCode.FAILURE_REASON_REQUIRED]
    await user.should_see(message, retries=RETRIES)
    assert _el(user, "job-failure_reason").error == message
    _type(user, "failure_reason", "Se despegó")
    _save(user)
    await _notified(user, messages.JOB_CREATED)
    (job,) = _jobs(db)
    assert (job.status, job.failure_reason, job.price_2x) == ("FAILED", "Se despegó", None)


async def test_printer_deactivated_while_open(user: User, db, ana):
    # AC-JOB-36
    printer = _printer(db)
    _filament(db)
    await _open_page(user)
    await _new(user)
    _fill(user)
    printer_service.deactivate_printer(db, printer.id)
    _save(user)
    message = messages.ERROR_MESSAGES[job_service.ErrorCode.INACTIVE_PRINTER]
    await user.should_see(message, retries=RETRIES)
    assert _el(user, "job-printer_id").error == message
    assert _dialog_open(user)
    assert _jobs(db) == []


# D22 clock: 14/12/2026 10:30 in Mendoza (UTC-3).
D22_NOW = datetime(2026, 12, 14, 13, 30, tzinfo=UTC)


async def test_printed_at_in_future(user: User, db, ana, monkeypatch):
    # AC-JOB-41 (D22): tomorrow's date shows the message under the date input
    monkeypatch.setattr(clock, "now", lambda: D22_NOW)
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _new(user)
    assert _el(user, "job-date").value == "14/12/2026"
    _fill(user)
    _type(user, "date", "15/12/2026")
    _save(user)
    message = messages.ERROR_MESSAGES[job_service.ErrorCode.PRINTED_AT_IN_FUTURE]
    assert message == "La fecha no puede ser posterior a hoy."
    await user.should_see(message, retries=RETRIES)
    assert _el(user, "job-date").error == message
    assert _dialog_open(user)
    assert _jobs(db) == []
    _type(user, "date", "14/12/2026")  # a change clears the error; today saves
    assert _el(user, "job-date").error is None
    _save(user)
    await _notified(user, messages.JOB_CREATED)
    (job,) = _jobs(db)
    assert job.printed_at == datetime(2026, 12, 14, 3, 0, tzinfo=UTC)  # D22: local 00:00


async def test_today_saves_at_local_midnight_exactly(user: User, db, ana, monkeypatch):
    # D22: clock 14/12/2026 00:00 local; 00:00 is not after now
    monkeypatch.setattr(clock, "now", lambda: datetime(2026, 12, 14, 3, 0, tzinfo=UTC))
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _new(user)
    assert _el(user, "job-date").value == "14/12/2026"
    _fill(user)
    _save(user)
    await _notified(user, messages.JOB_CREATED)
    (job,) = _jobs(db)
    assert job.printed_at == datetime(2026, 12, 14, 3, 0, tzinfo=UTC)


def _row_ids(user: User) -> list[int]:
    """Job ids in list order (row markers `job-{id}`)."""
    return [
        int(m.removeprefix("job-"))
        for e in user.current_layout.descendants()
        for m in e._markers
        if m.startswith("job-") and m.removeprefix("job-").isdigit()
    ]


async def test_same_date_lists_the_later_job_first(user: User, db, ana, monkeypatch):
    # D22: two jobs on 14/12/2026, both stored at 00:00; `id DESC` breaks the tie
    monkeypatch.setattr(clock, "now", lambda: D22_NOW)
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _create_via_modal(user)
    user.notify.messages.clear()
    await _create_via_modal(user)
    first, second = sorted(job.id for job in _jobs(db))
    await user.open("/")
    await user.should_see(marker=f"job-{second}")
    assert [i for i in _row_ids(user) if i in (first, second)] == [second, first]


async def test_printer_not_found_on_save(user: User, db, ana, monkeypatch):
    # AC-JOB-15 (UI part): `NotFoundError` with loc `printer_id`
    _printer(db)
    _filament(db)

    def gone(*args):
        raise job_service.NotFoundError("printer", "printer_id")

    monkeypatch.setattr(job_modal, "_save_job", gone)
    await _open_page(user)
    await _new(user)
    _fill(user)
    _save(user)
    await user.should_see(messages.NOT_FOUND, retries=RETRIES)
    assert _el(user, "job-printer_id").error == messages.NOT_FOUND
    assert _dialog_open(user)


async def test_double_click_creates_one_job(user: User, db, ana):
    # AC-JOB-29
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _new(user)
    _fill(user)
    _save(user)
    _save(user)
    await _notified(user, messages.JOB_CREATED)
    assert len(_jobs(db)) == 1
    assert not _dialog_open(user)


async def test_filter_is_kept_after_create(user: User, db, ana):
    # AC-DSH-13
    _printer(db)
    _filament(db)
    await _open_page(user)
    _el(user, "status-filter").value = "FAILED"
    await user.should_see(messages.NO_JOBS)
    user.find(marker="new-job-empty").click()
    await user.should_see(messages.JOB_GRAMS)
    _fill(user)
    _save(user)
    await _notified(user, messages.JOB_CREATED)
    assert _el(user, "status-filter").value == "FAILED"
    await user.should_see(messages.NO_FILTERED_JOBS)
    assert len(_jobs(db)) == 1


async def test_expired_session_on_save(user: User, db, ana, monkeypatch):
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _new(user)
    _fill(user)
    later = clock.now() + timedelta(days=2)
    monkeypatch.setattr(clock, "now", lambda: later)
    _save(user)
    await _notified(user, messages.SESSION_EXPIRED)
    await user.should_see(messages.LOGIN_BUTTON, retries=RETRIES)
    assert _jobs(db) == []


async def test_unexpected_error_keeps_values(user: User, db, ana, monkeypatch, caplog):
    # AC-ERR-05: logged with the exception type only, never customer text
    _printer(db)
    _filament(db)

    def boom(*args):
        raise RuntimeError("disk on fire")

    monkeypatch.setattr(job_modal, "_save_job", boom)
    await _open_page(user)
    await _new(user)
    _fill(user, part="PIEZA-MARCADOR-1")
    _type(user, "notes", "NOTA-MARCADOR-2")
    _save(user)
    await _notified(user, messages.UNEXPECTED_ERROR)
    assert _dialog_open(user)
    assert _el(user, "job-part_name").value == "PIEZA-MARCADOR-1"
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert len(errors) == 1 and "RuntimeError" in errors[0].getMessage()
    assert_no_markers(caplog, ["PIEZA-MARCADOR-1", "NOTA-MARCADOR-2"])
    caplog.clear()  # the `user` fixture fails on unexpected ERROR logs


# --- Edit ---


async def _edit(user: User, job_id: int) -> None:
    user.find(marker=f"job-{job_id}-edit").click()
    await user.should_see(messages.EDIT_JOB)


async def test_no_change_save_is_a_no_op(user: User, db, ana, monkeypatch):
    # AC-ERR-06, AC-JOB-34
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _create_via_modal(user)
    (job,) = _jobs(db)
    updated_at = job.updated_at
    calls = []
    monkeypatch.setattr(job_modal, "_save_job", lambda *args: calls.append(args))
    user.notify.messages.clear()
    await _edit(user, job.id)
    assert _el(user, "job-grams").value == "27,2"
    assert _el(user, "job-minutes").value == "56"
    assert not _save_enabled(user)  # D20: nothing changed, nothing to save
    _save(user)  # ignored: the button is disabled
    await asyncio.sleep(0.1)
    assert _dialog_open(user)
    _type(user, "grams", "27,20")  # another text, the same value
    assert _save_enabled(user)
    _save(user)
    await _closed(user)
    assert not _dialog_open(user)
    assert calls == []
    assert messages.JOB_SAVED not in user.notify.messages
    assert _jobs(db)[0].updated_at == updated_at


async def test_edit_keeps_the_stored_time_unless_the_date_changes(user: User, db, ana):
    # D22: stored 2026-03-01T02:30Z = 28/02/2026 23:30 in Mendoza
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _create_via_modal(user)
    (job,) = _jobs(db)
    stored = datetime(2026, 3, 1, 2, 30, tzinfo=UTC)
    job_service.update_job(db, job.id, PrintJobUpdate(printed_at=stored))
    await user.open("/")
    await user.should_see("28/02/2026")
    await _edit(user, job.id)
    assert _el(user, "job-date").value == "28/02/2026"
    assert not _save_enabled(user)  # D20
    _type(user, "notes", "otra")
    _save(user)
    await _notified(user, messages.JOB_SAVED)
    (job,) = _jobs(db)
    assert (job.notes, job.printed_at) == ("otra", stored)
    user.notify.messages.clear()
    await _edit(user, job.id)
    _type(user, "date", "27/02/2026")
    _save(user)
    await _notified(user, messages.JOB_SAVED)
    assert _jobs(db)[0].printed_at == datetime(2026, 2, 27, 3, 0, tzinfo=UTC)


async def test_edit_saves_a_change(user: User, db, ana):
    # AC-ERR-07 (edit part), AC-JOB-35 through the UI
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _create_via_modal(user)
    (job,) = _jobs(db)
    await _edit(user, job.id)
    _type(user, "grams", "30")
    _save(user)
    await _notified(user, messages.JOB_SAVED)
    assert _jobs(db)[0].grams_used == Decimal("30.0")


async def test_edit_back_to_ok_saves_ok(user: User, db, ana):
    # AC-JOB-40
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _create_via_modal(user)
    (job,) = _jobs(db)
    await _edit(user, job.id)
    _set(user, "status", "FAILED")
    _type(user, "failure_reason", "Se despegó")
    _set(user, "status", "OK")
    _save(user)
    await _closed(user)
    saved = _jobs(db)[0]
    assert (saved.status, saved.failure_reason) == ("OK", None)


async def test_edit_shows_inactive_current_printer(user: User, db, ana):
    # AC-JOB-30 / AC-CAT-18 / AC-CAT-08: inactive "Bambu" #1, active "Bambu" #2
    old = _printer(db, "Bambu")
    _printer(db, "Bambu")
    _printer(db, "Otra inactiva", active=False)
    _filament(db)
    await _open_page(user)
    await _new(user)
    new_options = _el(user, "job-printer_id").options
    assert list(new_options.values()) == ["Bambu (#1)", "Bambu (#2)"]
    _set(user, "printer_id", old.id)
    _fill(user)
    _save(user)
    await _notified(user, messages.JOB_CREATED)
    printer_service.deactivate_printer(db, old.id)
    (job,) = _jobs(db)
    await _edit(user, job.id)
    select = _el(user, "job-printer_id")
    assert select.value == old.id
    assert select.options == {2: "Bambu (#2)", 1: "Bambu (#1) (inactivo)"}
    assert not _save_enabled(user)  # D20: an inactive current item is no change
    # Saving without touching the inactive printer is allowed.
    _type(user, "minutes", "60")
    _save(user)
    await _notified(user, messages.JOB_SAVED)


async def test_job_deleted_before_save(user: User, db, ana):
    # AC-JOB-26 (edit part): the modal closes, NOT_FOUND, the list reloads
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _create_via_modal(user)
    (job,) = _jobs(db)
    await _edit(user, job.id)
    _type(user, "minutes", "60")
    job_service.delete_job(db, job.id)
    _save(user)
    await _notified(user, messages.NOT_FOUND)
    assert not _dialog_open(user)
    assert not _el(user, "job-discard").value
    await user.should_see(messages.NO_JOBS)


async def test_edit_on_a_deleted_job(user: User, db, ana):
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _create_via_modal(user)
    (job,) = _jobs(db)
    job_service.delete_job(db, job.id)
    user.find(marker=f"job-{job.id}-edit").click()
    await _notified(user, messages.NOT_FOUND)
    assert not _dialog_open(user)
    await user.should_see(messages.NO_JOBS)


# --- Unsaved changes (D17) ---


@pytest.mark.parametrize("close", ["shake", "cancel"])
async def test_discard_guard(user: User, db, ana, close):
    # AC-JOB-44
    _printer(db)
    _filament(db)
    await _open_page(user)

    def attempt() -> None:
        if close == "shake":
            user.find(marker="job-dialog").trigger("shake")
        else:
            user.find(marker="job-cancel").click()

    await _new(user)  # untouched (preselected items and now are the defaults)
    attempt()
    await _closed(user)
    assert not _el(user, "job-discard").value

    await _new(user)
    _type(user, "part_name", "x")
    _type(user, "part_name", "")  # typing and erasing back is no change
    attempt()
    assert not _dialog_open(user) and not _el(user, "job-discard").value

    await _new(user)
    _set(user, "status", "FAILED")
    attempt()
    await user.should_see(messages.DISCARD_TITLE)
    assert _dialog_open(user)
    user.find(marker="job-discard-keep").click()
    assert _dialog_open(user) and _el(user, "job-status").value == "FAILED"
    attempt()
    user.find(marker="job-discard-discard").click()
    assert not _dialog_open(user)
    assert _jobs(db) == []


async def test_errors_keep_changes_counted(user: User, db, ana):
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _new(user)
    _type(user, "grams", "27.32")
    _save(user)
    await user.should_see(messages.DECIMAL_COMMA)
    user.find(marker="job-cancel").click()
    await user.should_see(messages.DISCARD_TITLE)
    assert _dialog_open(user)


# --- Guardar disabled until something changes (D20) ---


def _picker(user: User, kind: type):
    """The `ui.date` picker bound to the job modal's date input."""
    (picker,) = [e for e in _el(user, "job-dialog").descendants() if isinstance(e, kind)]
    return picker


async def test_edit_save_follows_every_input(user: User, db, ana):
    # AC-JOB-50 (inputs): disabled on open, enabled by a change, disabled when reverted
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _create_via_modal(user)
    other_printer = _printer(db, "Otra")
    other_filament = _filament(db, color="Blanco")
    (job,) = _jobs(db)
    await _edit(user, job.id)
    assert not _save_enabled(user)
    opened = {
        f: _el(user, f"job-{f}").value
        for f in ("part_name", "printer_id", "filament_id", "grams", "minutes", "date",
                  "status", "failure_reason", "notes")
    }
    changes = {
        "part_name": "Otra pieza",
        "printer_id": other_printer.id,
        "filament_id": other_filament.id,
        "grams": "30",
        "minutes": "60",
        "date": "01/01/2025",
        "status": "FAILED",
        "failure_reason": "Se despegó",
        "notes": "Nota",
    }
    for field, value in changes.items():
        _set(user, field, value)
        assert _save_enabled(user), field
        _set(user, field, opened[field])
        assert not _save_enabled(user), field
    # Typing and erasing back is no change; an added space is a change (D17 rule)
    _type(user, "part_name", "x")
    assert _save_enabled(user)
    _type(user, "part_name", opened["part_name"])
    assert not _save_enabled(user)
    _type(user, "part_name", opened["part_name"] + " ")
    assert _save_enabled(user)
    _type(user, "part_name", opened["part_name"])
    # The date picker writes into its input
    _picker(user, ui.date).value = "01/01/2025"
    assert _save_enabled(user)
    _picker(user, ui.date).value = opened["date"]
    assert not _save_enabled(user)


async def test_create_save_is_always_enabled(user: User, db, ana):
    # AC-JOB-50 (create)
    _printer(db)
    _printer(db, "Otra")  # two printers: nothing preselected
    _filament(db)
    await _open_page(user)
    await _new(user)
    assert _save_enabled(user)
    _type(user, "part_name", "x")
    _type(user, "part_name", "")
    assert _save_enabled(user)
    _save(user)
    await user.should_see(messages.REQUIRED)
    assert _el(user, "job-printer_id").error
    assert _dialog_open(user) and _save_enabled(user)


async def test_edit_save_enabled_again_after_errors(user: User, db, ana, monkeypatch, caplog):
    # AC-JOB-50: inline errors, a DomainError and an unexpected error keep it enabled
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _create_via_modal(user)
    (job,) = _jobs(db)
    await _edit(user, job.id)
    _type(user, "grams", "27.32")
    _save(user)
    await user.should_see(messages.DECIMAL_COMMA)
    assert _dialog_open(user) and _save_enabled(user)

    def inactive(*args):
        raise DomainError(ErrorCode.INACTIVE_PRINTER, "printer_id")

    monkeypatch.setattr(job_modal, "_save_job", inactive)
    _type(user, "grams", "30")
    _save(user)
    message = messages.ERROR_MESSAGES[ErrorCode.INACTIVE_PRINTER]
    for _ in range(RETRIES):
        if _el(user, "job-printer_id").error == message:
            break
        await asyncio.sleep(0.05)
    assert _el(user, "job-printer_id").error == message
    assert _dialog_open(user) and _save_enabled(user)

    def boom(*args):
        raise RuntimeError("disk on fire")

    monkeypatch.setattr(job_modal, "_save_job", boom)
    _save(user)
    await _notified(user, messages.UNEXPECTED_ERROR)
    assert _dialog_open(user) and _save_enabled(user)
    caplog.clear()  # the `user` fixture fails on unexpected ERROR logs


async def test_edit_save_stays_disabled_while_in_flight(user: User, db, ana, monkeypatch):
    # AC-JOB-50: a change during the save does not enable it
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _create_via_modal(user)
    (job,) = _jobs(db)
    started, release = threading.Event(), threading.Event()
    real_save = job_modal._save_job

    def slow(*args):
        started.set()
        release.wait(5)
        real_save(*args)

    monkeypatch.setattr(job_modal, "_save_job", slow)
    await _edit(user, job.id)
    _type(user, "grams", "30")
    _save(user)
    for _ in range(RETRIES):
        if started.is_set():
            break
        await asyncio.sleep(0.05)
    assert started.is_set()
    assert not _save_enabled(user)
    _type(user, "notes", "durante el guardado")
    assert not _save_enabled(user)
    release.set()
    await _notified(user, messages.JOB_SAVED)


async def test_reopening_resets_the_save_button(user: User, db, ana, monkeypatch):
    # AC-JOB-50: after every kind of close, Editar opens disabled, Nueva enabled
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _create_via_modal(user)
    user.notify.messages.clear()
    await _new(user)
    _fill(user, part="Segunda")
    _save(user)
    await _notified(user, messages.JOB_CREATED)
    first, second = sorted(_jobs(db), key=lambda j: j.id)

    async def check_reopen() -> None:
        await _edit(user, first.id)
        assert not _save_enabled(user)
        user.find(marker="job-cancel").click()  # clean: closes at once
        await _closed(user)
        await _new(user)
        assert _save_enabled(user)
        user.find(marker="job-cancel").click()
        await _closed(user)

    # A successful save
    await _edit(user, first.id)
    _type(user, "minutes", "60")
    _save(user)
    await _notified(user, messages.JOB_SAVED)
    await _closed(user)
    await check_reopen()
    # A no-op save (same value, other text)
    await _edit(user, first.id)
    _type(user, "minutes", "060")
    _save(user)
    await _closed(user)
    await check_reopen()
    # Descartar
    await _edit(user, first.id)
    _type(user, "minutes", "61")
    user.find(marker="job-cancel").click()
    user.find(marker="job-discard-discard").click()
    await _closed(user)
    await check_reopen()
    # A `not_found` close
    await _edit(user, second.id)
    _type(user, "minutes", "61")
    job_service.delete_job(db, second.id)
    _save(user)
    await _notified(user, messages.NOT_FOUND)
    await _closed(user)
    await check_reopen()


# --- Recalcular con precios actuales (D15, D20) ---


def _refresh(user: User) -> None:
    """Toggle the checkbox the way a click does."""
    user.find(marker="job-refresh").click()


async def _official_job_with_new_price(user: User, db) -> PrintJob:
    """AC-PRC-01's job (`659`), then its filament price changed to `30000`."""
    _printer(db)
    filament = _filament(db)
    await _open_page(user)
    await _create_via_modal(user)
    filament_service.update_filament(db, filament.id, FilamentUpdate(price_per_kg=30000))
    (job,) = _jobs(db)
    return job


async def test_refresh_checkbox_edit_only(user: User, db, ana):
    # AC-JOB-45
    job = await _official_job_with_new_price(user, db)
    await _new(user)
    assert not _el(user, "job-refresh-slot").visible
    user.find(marker="job-cancel").click()
    await _closed(user)
    await _edit(user, job.id)
    assert _el(user, "job-refresh-slot").visible
    assert _el(user, "job-refresh").text == messages.JOB_REFRESH
    assert _el(user, "job-refresh-hint").text == messages.JOB_REFRESH_HINT
    assert _el(user, "job-refresh").value is False
    assert not _save_enabled(user)
    _refresh(user)
    assert _el(user, "job-refresh").value is True
    assert _save_enabled(user)
    _refresh(user)
    assert not _save_enabled(user)
    # Unchecked again after a discard ...
    _refresh(user)
    user.find(marker="job-cancel").click()
    user.find(marker="job-discard-discard").click()
    await _closed(user)
    await _edit(user, job.id)
    assert _el(user, "job-refresh").value is False and not _save_enabled(user)
    # ... and after a save
    _refresh(user)
    _save(user)
    await _notified(user, messages.JOB_SAVED)
    await _closed(user)
    await _edit(user, job.id)
    assert _el(user, "job-refresh").value is False and not _save_enabled(user)
    # The create modal after an edit with the box checked: still hidden
    _refresh(user)
    user.find(marker="job-cancel").click()
    user.find(marker="job-discard-discard").click()
    await _closed(user)
    await _new(user)
    assert not _el(user, "job-refresh-slot").visible
    assert _el(user, "job-refresh").value is False


async def test_refresh_preview(user: User, db, ana):
    # AC-JOB-46
    job = await _official_job_with_new_price(user, db)
    await _edit(user, job.id)
    assert _preview(user) == ["$ 659", "$ 1.318", "$ 1.977", "$ 2.636"]
    _refresh(user)
    assert _preview(user) == ["$ 931", "$ 1.862", "$ 2.793", "$ 3.724"]
    _refresh(user)
    assert _preview(user) == ["$ 659", "$ 1.318", "$ 1.977", "$ 2.636"]


async def test_refresh_save_writes_then_no_op(user: User, db, ana, monkeypatch):
    # AC-JOB-47
    reloads = []
    real_reload = dashboard.Dashboard.reload

    def spy(self):
        reloads.append(1)
        return real_reload(self)

    monkeypatch.setattr(dashboard.Dashboard, "reload", spy)
    calls = []
    real_save = job_modal._save_job

    def save(*args):
        calls.append(args)
        return real_save(*args)

    monkeypatch.setattr(job_modal, "_save_job", save)
    job = await _official_job_with_new_price(user, db)
    calls.clear()
    reloads.clear()
    user.notify.messages.clear()
    before = job.updated_at
    # Written: the snapshots move to the current values
    await _edit(user, job.id)
    _refresh(user)
    _save(user)
    await _notified(user, messages.JOB_SAVED)
    await _closed(user)
    ((job_id, payload, intent, data, refresh),) = calls
    assert (job_id, payload, intent, data, refresh) == (job.id, PrintJobUpdate(), "keep", None, True)
    saved = _jobs(db)[0]
    assert (saved.production_cost, saved.filament_price_kg_snapshot) == (931, 30000)
    assert saved.updated_at != before
    assert reloads
    await user.should_see("$ 931")
    # Nothing written: the values are already current
    calls.clear()
    reloads.clear()
    user.notify.messages.clear()
    await _edit(user, job.id)
    _refresh(user)
    assert _save_enabled(user)
    _save(user)
    await _closed(user)
    await asyncio.sleep(0.1)
    assert len(calls) == 1 and calls[0][4] is True
    assert reloads == []
    assert user.notify.messages == []
    assert _jobs(db)[0].updated_at == saved.updated_at


async def test_refresh_with_a_field_change(user: User, db, ana):
    # AC-JOB-48
    job = await _official_job_with_new_price(user, db)
    await _edit(user, job.id)
    _refresh(user)
    _type(user, "minutes", "112")
    preview = _preview(user)
    _save(user)
    await _notified(user, messages.JOB_SAVED)
    saved = _jobs(db)[0]
    assert (saved.print_time_minutes, saved.filament_price_kg_snapshot) == (112, 30000)
    assert preview[0] == f"$ {format_int(saved.production_cost)}"
    row = _el(user, f"job-{job.id}")
    assert preview[0] in [getattr(e, "text", None) for e in row.descendants()]


@pytest.mark.parametrize("close", ["shake", "cancel"])
async def test_refresh_counts_as_unsaved_change(user: User, db, ana, close):
    # AC-JOB-49 / D17
    job = await _official_job_with_new_price(user, db)

    def attempt() -> None:
        if close == "shake":
            user.find(marker="job-dialog").trigger("shake")
        else:
            user.find(marker="job-cancel").click()

    await _edit(user, job.id)
    _refresh(user)
    attempt()
    await user.should_see(messages.DISCARD_TITLE)
    assert _dialog_open(user)
    user.find(marker="job-discard-keep").click()
    assert _dialog_open(user) and _el(user, "job-refresh").value is True
    _refresh(user)  # unchecked again: no change
    attempt()
    await _closed(user)
    assert not _el(user, "job-discard").value
    assert _jobs(db)[0].filament_price_kg_snapshot == 20000


async def test_refresh_with_inline_errors(user: User, db, ana):
    job = await _official_job_with_new_price(user, db)
    await _edit(user, job.id)
    _refresh(user)
    _type(user, "grams", "")
    _save(user)
    for _ in range(RETRIES):
        if _el(user, "job-grams").error:
            break
        await asyncio.sleep(0.05)
    assert _el(user, "job-grams").error
    assert _dialog_open(user)
    assert _el(user, "job-refresh").value is True and _save_enabled(user)
    assert _jobs(db)[0].filament_price_kg_snapshot == 20000


async def test_refresh_on_inactive_items(user: User, db, ana):
    # AC-PRC-08 through the modal: the inactive items' current values are recaptured
    job = await _official_job_with_new_price(user, db)
    printer_service.deactivate_printer(db, job.printer_id)
    filament_service.deactivate_filament(db, job.filament_id)
    await _edit(user, job.id)
    assert not _save_enabled(user)
    _refresh(user)
    assert _preview(user)[0] == "$ 931"
    _save(user)
    await _notified(user, messages.JOB_SAVED)
    saved = _jobs(db)[0]
    assert (saved.production_cost, saved.filament_price_kg_snapshot) == (931, 30000)
