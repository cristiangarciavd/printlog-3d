"""The job create / edit modal under the `User` fixture (spec §5, §7 *UI tests* 3 and 4).

AC-UIT-04 (extended), AC-UIT-05; AC-JOB-15 (UI part), 26 (edit part), 29,
30, 34, 36, 38, 40, 41, 43, 44, 50, 55 to 61, 65 to 69, 70 (modal part), 71;
AC-PRS-02 (grams); AC-ERR-02, 05, 06, 07 (edit part); AC-DSH-13; AC-CAT-08 /
18 / 33 (selector part); D22 (date only); D27 (supply lines).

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
from printlog.database import db_session
from printlog.models import CostVariablesRow, Filament, Printer, PrintJob, Supply
from printlog.schemas.filament import FilamentUpdate
from printlog.schemas.supply import SupplyUpdate
from printlog.schemas.cost_variables import CostVariablesUpdate
from printlog.schemas.print_job import PrintJobCreate, PrintJobUpdate
from printlog.services import clock
from printlog.services import filament as filament_service
from printlog.services import print_job as job_service
from printlog.services import printer as printer_service
from printlog.services import supply as supply_service
from printlog.services.variables import update_variables
from printlog.services.errors import DomainError, ErrorCode
from printlog.ui import job_modal, messages
from tests.helpers import (
    ANA_PASSWORD,
    assert_no_markers,
    log_in,
    set_kwh,
    set_margin,
    set_print_time_mode,
)

pytestmark = pytest.mark.asyncio

RETRIES = 50


@pytest.fixture(autouse=True)
def _minutes_mode(user, ana):
    """These cases type `Tiempo de impresión (min)` (D33 minutes mode; split: `test_job_print_time.py`)."""
    set_print_time_mode(ana.id, "minutes")


def _printer(db, name="Bambu Lab A1", watts=150, wear=100, active=True) -> Printer:
    printer = Printer(
        name=name, power_watts=watts, spare_parts_cost=wear * 5000, useful_life_hours=5000, is_active=active, created_at=clock.now()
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
    return job_service.list_jobs(db, page_size=50).items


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
    _type(user, "grams-0", grams)
    if _el(user, "job-time-mode").value:  # minutes mode (D33)
        _type(user, "minutes", minutes)
    else:  # split mode, for modules that import `_fill`
        total = int(minutes)
        _type(user, "time-hours", str(total // 60))
        _type(user, "time-minutes", str(total % 60))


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
    assert _preview(user) == ["$ 659", "$ 1.400", "$ 2.000", "$ 2.700"]
    assert not _el(user, "job-preview-hint").visible
    _save(user)
    await _notified(user, messages.JOB_CREATED)
    assert not _dialog_open(user)
    (job,) = _jobs(db)
    assert (job.filament_lines[0].grams_used, job.production_cost) == (Decimal("27.2"), 659)
    await user.should_see("$ 659")
    row = _el(user, f"job-{job.id}")
    assert "$ 659" in [getattr(e, "text", None) for e in row.descendants()]


async def test_preview_and_save_use_the_kwh_variable(user: User, db, ana):
    # D30 (#119): the kWh comes from `cost_variables`, not `DEFAULT_KWH_COST`
    _printer(db)
    _filament(db)
    set_kwh(300)
    await _open_page(user)
    await _new(user)
    _fill(user)
    await user.should_see("= 56 min")
    # 27.2 g x 20000 / 1000 + 150 W x 56 min x 300 / 60000 + 56 / 60 x 100 = 679.33
    assert _preview(user) == ["$ 680", "$ 1.400", "$ 2.100", "$ 2.800"]
    _save(user)
    await _notified(user, messages.JOB_CREATED)
    (job,) = _jobs(db)
    assert (job.kwh_cost_snapshot, job.production_cost) == (300, 680)


async def test_missing_variables_row_shows_the_unexpected_error(user: User, db, ana, caplog):
    # Spec §3.1 `cost_variables` *Read*: a missing row raises; the modal does not open
    _printer(db)
    _filament(db)
    db.execute(CostVariablesRow.__table__.delete())
    db.commit()
    await _open_page(user)
    user.find(marker=next(iter(_new_job_button(user)._markers))).click()
    await _notified(user, messages.UNEXPECTED_ERROR)
    assert not _dialog_open(user)
    caplog.clear()  # the `user` fixture fails on unexpected ERROR logs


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
    assert _el(user, "job-filament_id-0").value is None
    assert _el(user, "job-filament_id-0").props["display-value"] == messages.CHOOSE_FILAMENT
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
    assert _el(user, "job-filament_id-0").error == messages.REQUIRED_CHOICE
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
    assert _el(user, "job-grams-0").error == messages.DECIMAL_COMMA
    assert _jobs(db) == []
    _type(user, "grams-0", "1.234")  # a change clears the error
    assert _el(user, "job-grams-0").error is None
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
    assert _el(user, "job-grams-0").error == messages.INVALID_NUMBER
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
    assert _el(user, "job-preview-5x").text == "—"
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
    assert _el(user, "job-grams-0").value == "27,2"
    assert _el(user, "job-minutes").value == "56"
    assert not _save_enabled(user)  # D20: nothing changed, nothing to save
    _save(user)  # ignored: the button is disabled
    await asyncio.sleep(0.1)
    assert _dialog_open(user)
    _type(user, "grams-0", "27,20")  # another text, the same value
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
    _type(user, "grams-0", "30")
    _save(user)
    await _notified(user, messages.JOB_SAVED)
    (line,) = _jobs(db)[0].filament_lines
    assert line.grams_used == Decimal("30.0")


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
    _type(user, "grams-0", "27.32")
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
        for f in ("part_name", "printer_id", "filament_id-0", "grams-0", "minutes", "date",
                  "status", "failure_reason", "notes")
    }
    changes = {
        "part_name": "Otra pieza",
        "printer_id": other_printer.id,
        "filament_id-0": other_filament.id,
        "grams-0": "30",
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
    _type(user, "grams-0", "27.32")
    _save(user)
    await user.should_see(messages.DECIMAL_COMMA)
    assert _dialog_open(user) and _save_enabled(user)

    def inactive(*args):
        raise DomainError(ErrorCode.INACTIVE_PRINTER, "printer_id")

    monkeypatch.setattr(job_modal, "_save_job", inactive)
    _type(user, "grams-0", "30")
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
    _type(user, "grams-0", "30")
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
    # A no-op save (same value, other text; `060` minutes compares by total, D33)
    await _edit(user, first.id)
    _type(user, "part_name", _el(user, "job-part_name").value + " ")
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


# --- No per-job recalculation in the modal (D23: it is a row action, #70) ---


async def test_edit_modal_has_no_refresh_checkbox(user: User, db, ana):
    # D23 (AC-JOB-45 to 49 superseded): no checkbox, the preview keeps the snapshots
    _printer(db)
    filament = _filament(db)
    await _open_page(user)
    await _create_via_modal(user)
    filament_service.update_filament(db, filament.id, FilamentUpdate(price_per_kg=30000))
    (job,) = _jobs(db)
    await _edit(user, job.id)
    markers = {m for e in user.current_layout.descendants() for m in e._markers}
    assert not markers & {"job-refresh-slot", "job-refresh", "job-refresh-hint"}
    # The modal has no checkbox (the job list's column picker, D24, has its own).
    (dialog,) = user.find(marker="job-dialog").elements
    assert not any(isinstance(e, ui.checkbox) for e in dialog.descendants())
    assert not hasattr(messages, "JOB_REFRESH") and not hasattr(messages, "JOB_REFRESH_HINT")
    assert _preview(user) == ["$ 659", "$ 1.400", "$ 2.000", "$ 2.700"]
    assert not _save_enabled(user)  # AC-JOB-50


# --- Filament lines (D26) ---


def _line_count(user: User) -> int:
    markers = {m for e in user.current_layout.descendants() for m in e._markers}
    return len({m for m in markers if m.startswith("job-filament_id-")})


def _remove_visible(user: User, index: int) -> bool:
    return _el(user, f"job-filament-remove-{index}").visible


def _add_line(user: User) -> None:
    user.find(marker="job-filament-add").click()


def _remove_line(user: User, index: int) -> None:
    user.find(marker=f"job-filament-remove-{index}").click()


def _two_line_job(db, printer, first, second, grams=(27.19, 10)) -> PrintJob:
    data = PrintJobCreate(
        part_name="Soporte doble",
        printer_id=printer.id,
        filaments=[
            {"filament_id": first.id, "grams_used": grams[0]},
            {"filament_id": second.id, "grams_used": grams[1]},
        ],
        print_time_minutes=56,
        status="OK",
    )
    return job_service.create_job(db, data)


async def test_add_and_remove_lines(user: User, db, ana):
    # AC-JOB-55
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _new(user)
    await user.should_see(messages.JOB_FILAMENTS)
    assert _line_count(user) == 1
    assert not _remove_visible(user, 0)
    _add_line(user)
    assert _line_count(user) == 2
    assert _remove_visible(user, 0) and _remove_visible(user, 1)
    assert _el(user, "job-filament_id-1").value is None  # a line added later starts empty
    remove = _el(user, "job-filament-remove-1")
    assert remove.props["aria-label"] == messages.REMOVE_FILAMENT
    _remove_line(user, 1)
    assert _line_count(user) == 1
    assert not _remove_visible(user, 0)


async def test_removing_a_middle_line_renumbers_the_others(user: User, db, ana):
    _printer(db)
    filaments = [_filament(db, color=color) for color in ("Negro", "Blanco", "Rojo")]
    await _open_page(user)
    await _new(user)
    _add_line(user)
    _add_line(user)
    for index, (filament, grams) in enumerate(zip(filaments, ("1", "2", "3"))):
        _set(user, f"filament_id-{index}", filament.id)
        _type(user, f"grams-{index}", grams)
    _remove_line(user, 1)
    assert _line_count(user) == 2
    assert [_el(user, f"job-filament_id-{i}").value for i in (0, 1)] == [
        filaments[0].id, filaments[2].id
    ]
    assert [_el(user, f"job-grams-{i}").value for i in (0, 1)] == ["1", "3"]
    assert _el(user, "job-grams-helper-1").text == "= 3,0 g"


async def test_e2_preview_equals_saved(user: User, db, ana):
    # AC-JOB-56
    _printer(db)
    negro = _filament(db)
    glow = _filament(db, color="Glow", price=35000)
    await _open_page(user)
    await _new(user)
    _type(user, "part_name", "Soporte")
    _set(user, "filament_id-0", negro.id)
    _type(user, "grams-0", "27,19")
    _add_line(user)
    _set(user, "filament_id-1", glow.id)
    _type(user, "grams-1", "10,5")
    _type(user, "minutes", "56")
    assert _preview(user) == ["$ 1.026", "$ 2.100", "$ 3.100", "$ 4.200"]
    assert _el(user, "job-preview-5x").text == "$ 5.200"
    _save(user)
    await _notified(user, messages.JOB_CREATED)
    (job,) = _jobs(db)
    assert (job.production_cost, job.price_2x, job.price_3x, job.price_4x) == (
        1026, 2100, 3100, 4200
    )
    assert [(line.filament_id, line.grams_used) for line in job.filament_lines] == [
        (negro.id, Decimal("27.2")), (glow.id, Decimal("10.5"))
    ]


async def test_sixteen_lines_disable_add(user: User, db, ana):
    # AC-JOB-57 (the 1280 x 720 layout is the owner's manual check)
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _new(user)
    for _ in range(15):
        _add_line(user)
    assert _line_count(user) == 16
    assert not _el(user, "job-filament-add").enabled
    _add_line(user)  # ignored: the button is disabled
    assert _line_count(user) == 16
    _remove_line(user, 15)
    assert _el(user, "job-filament-add").enabled
    # The lines sit in the scrolling body; Cancelar / Guardar stay outside it
    body = _el(user, "job-body")
    assert "overflow-y: auto" in str(body.style) or body.style.get("overflow-y") == "auto"
    inside = {m for e in body.descendants() for m in e._markers}
    assert "job-filament_id-14" in inside
    assert not inside & {"job-cancel", "job-save"}


async def test_empty_grams_on_line_two(user: User, db, ana):
    # AC-JOB-58
    _printer(db)
    negro = _filament(db)
    glow = _filament(db, color="Glow", price=35000)
    await _open_page(user)
    await _new(user)
    _set(user, "filament_id-0", negro.id)
    _fill(user)
    assert _preview(user)[0] == "$ 659"
    _add_line(user)
    _set(user, "filament_id-1", glow.id)
    assert _preview(user) == ["—"] * 4
    assert _el(user, "job-preview-hint").visible
    _save(user)
    await user.should_see(messages.INVALID_NUMBER)
    assert _el(user, "job-grams-1").error == messages.INVALID_NUMBER
    assert _el(user, "job-grams-0").error is None
    assert _el(user, "job-filament_id-0").error is None
    assert _el(user, "job-filament_id-1").error is None
    assert _jobs(db) == []


async def test_same_filament_on_two_lines(user: User, db, ana):
    # AC-JOB-59
    _printer(db)
    negro = _filament(db)
    _filament(db, color="Glow")
    await _open_page(user)
    await _new(user)
    _set(user, "filament_id-0", negro.id)
    _fill(user)
    _add_line(user)
    _set(user, "filament_id-1", negro.id)
    _type(user, "grams-1", "10")
    assert _preview(user) == ["—"] * 4
    _save(user)
    message = "Ese filamento ya está en otra línea."
    assert messages.ERROR_MESSAGES[ErrorCode.DUPLICATE_FILAMENT] == message
    await user.should_see(message, retries=RETRIES)
    assert _el(user, "job-filament_id-1").error == message
    assert _el(user, "job-filament_id-0").error is None
    assert _dialog_open(user)
    assert _jobs(db) == []


async def test_edit_a_two_line_job(user: User, db, ana, monkeypatch):
    # AC-JOB-60 (first job): lines in order, Guardar disabled, line 2's grams only
    printer = _printer(db)
    first = _filament(db)
    second = _filament(db, material="PETG", color="Rojo", price=30000)
    job = _two_line_job(db, printer, first, second)
    filament_service.update_filament(db, first.id, FilamentUpdate(price_per_kg=45000))
    await _open_page(user)
    await _edit(user, job.id)
    assert _line_count(user) == 2
    assert [_el(user, f"job-filament_id-{i}").value for i in (0, 1)] == [first.id, second.id]
    assert [_el(user, f"job-grams-{i}").value for i in (0, 1)] == ["27,2", "10,0"]
    # 32.640.000 + 10 x 30000 x 60 + 1.260.000 + 5.600.000 = 57.500.000 -> 958,33 -> 959
    assert _preview(user)[0] == "$ 959"
    assert not _save_enabled(user)
    sent = []
    real_save = job_modal._save_job
    monkeypatch.setattr(
        job_modal, "_save_job", lambda *args: (sent.append(args[1]), real_save(*args))
    )
    _type(user, "grams-1", "12")
    assert _save_enabled(user)
    _save(user)
    await _notified(user, messages.JOB_SAVED)
    (payload,) = sent
    assert payload.model_fields_set == {"filaments"}
    assert [(line.filament_id, line.grams_used) for line in payload.filaments] == [
        (first.id, Decimal("27.2")), (second.id, Decimal("12.0"))
    ]
    db.expire_all()
    lines = _jobs(db)[0].filament_lines
    assert [(line.filament_id, line.grams_used) for line in lines] == [
        (first.id, Decimal("27.2")), (second.id, Decimal("12.0"))
    ]
    # Every snapshot kept: the old PLA price, not the new 45.000
    assert [line.filament_price_kg_snapshot for line in lines] == [20000, 30000]


async def test_edit_with_an_inactive_line_filament(user: User, db, ana):
    # AC-JOB-60 (second job): `(inactivo)`, saves with a grams edit; a new line offers active only
    printer = _printer(db)
    old = _filament(db, color="Viejo")
    other = _filament(db, material="PETG", color="Rojo", price=30000)
    spare = _filament(db, color="Blanco")
    job = _two_line_job(db, printer, old, other)
    filament_service.deactivate_filament(db, old.id)
    await _open_page(user)
    await _edit(user, job.id)
    line0 = _el(user, "job-filament_id-0")
    assert line0.value == old.id
    assert line0.options[old.id] == "PLA Viejo (Grilon3) (inactivo)"
    assert old.id not in _el(user, "job-filament_id-1").options
    assert not _save_enabled(user)
    _add_line(user)
    assert set(_el(user, "job-filament_id-2").options) == {other.id, spare.id}
    _remove_line(user, 2)
    _type(user, "grams-0", "30")
    _save(user)
    await _notified(user, messages.JOB_SAVED)
    db.expire_all()
    lines = _jobs(db)[0].filament_lines
    assert [(line.filament_id, line.grams_used) for line in lines] == [
        (old.id, Decimal("30.0")), (other.id, Decimal("10.0"))
    ]


@pytest.mark.parametrize("close", ["shake", "cancel"])
async def test_lines_and_the_discard_guard(user: User, db, ana, close):
    # AC-JOB-61
    printer = _printer(db)
    first = _filament(db)
    second = _filament(db, color="Glow")

    def attempt() -> None:
        if close == "shake":
            user.find(marker="job-dialog").trigger("shake")
        else:
            user.find(marker="job-cancel").click()

    await _open_page(user)
    await _new(user)
    _add_line(user)
    attempt()
    await user.should_see(messages.DISCARD_TITLE)
    assert _dialog_open(user)
    user.find(marker="job-discard-discard").click()
    await _closed(user)

    await _new(user)
    assert _line_count(user) == 1  # reopening starts again with one line
    _add_line(user)
    _remove_line(user, 1)  # an empty line added and removed: no change
    attempt()
    await _closed(user)
    assert not _el(user, "job-discard").value

    # Removing a stored line is a change
    job = _two_line_job(db, printer, first, second)
    await user.open("/")
    await user.should_see(marker=f"job-{job.id}-edit")
    await _edit(user, job.id)
    assert not _save_enabled(user)
    _remove_line(user, 1)
    assert _save_enabled(user)
    attempt()
    await user.should_see(messages.DISCARD_TITLE)
    assert _dialog_open(user)


async def test_list_errors_show_under_the_section_title(user: User, db, ana, monkeypatch):
    # AC-JOB-70 (modal part): a 17-line `too_long` through the error mapping
    _printer(db)
    _filament(db)

    def too_long(*args):
        PrintJobCreate.model_validate({
            "part_name": "x", "printer_id": 1, "print_time_minutes": 1, "status": "OK",
            "filaments": [{"filament_id": i, "grams_used": 1} for i in range(1, 18)],
        })

    monkeypatch.setattr(job_modal, "_save_job", too_long)
    await _open_page(user)
    await _new(user)
    assert not _el(user, "job-filaments-error").visible
    _fill(user)
    _save(user)
    await user.should_see("Máximo 16 filamentos.", retries=RETRIES)
    error = _el(user, "job-filaments-error")
    assert error.visible and error.text == "Máximo 16 filamentos."
    assert _el(user, "job-filament_id-0").error is None
    assert _el(user, "job-grams-0").error is None
    assert _dialog_open(user)
    _add_line(user)  # a line change clears the list error
    assert not _el(user, "job-filaments-error").visible


async def test_line_service_errors_under_their_line(user: User, db, ana, monkeypatch):
    # §1.1 *Line-indexed errors*: `inactive_filament` and `not_found` on line 2
    _printer(db)
    negro = _filament(db)
    glow = _filament(db, color="Glow")
    await _open_page(user)
    await _new(user)
    _set(user, "filament_id-0", negro.id)
    _fill(user)
    _add_line(user)
    _set(user, "filament_id-1", glow.id)
    _type(user, "grams-1", "10")
    filament_service.deactivate_filament(db, glow.id)
    _save(user)
    message = messages.ERROR_MESSAGES[ErrorCode.INACTIVE_FILAMENT]
    await user.should_see(message, retries=RETRIES)
    assert _el(user, "job-filament_id-1").error == message
    assert _el(user, "job-filament_id-0").error is None

    def gone(*args):
        raise job_service.NotFoundError("filament", "filament_id", index=1)

    monkeypatch.setattr(job_modal, "_save_job", gone)
    _save(user)
    await user.should_see(messages.NOT_FOUND, retries=RETRIES)
    assert _el(user, "job-filament_id-1").error == messages.NOT_FOUND
    assert _dialog_open(user)


# --- Supply lines (D27) ---


def _supply(db, name="Imán 10 mm", unit_cost=150, active=True) -> Supply:
    supply = Supply(name=name, unit_cost=unit_cost, is_active=active, created_at=clock.now())
    db.add(supply)
    db.commit()
    return supply


def _supply_count(user: User) -> int:
    markers = {m for e in user.current_layout.descendants() for m in e._markers}
    return len({m for m in markers if m.startswith("job-supply_id-")})


def _add_supply(user: User) -> None:
    user.find(marker="job-supply-add").click()


def _remove_supply(user: User, index: int) -> None:
    user.find(marker=f"job-supply-remove-{index}").click()


def _shown(user: User, marker: str) -> bool:
    """The element and every ancestor are visible."""
    element = _el(user, marker)
    while element is not None:
        if not element.visible:
            return False
        slot = element.parent_slot
        element = slot.parent if slot is not None else None
    return True


def _full_preview(user: User) -> list[str]:
    keys = ("cost", "supplies", "total", "2x", "3x", "4x")
    return [_el(user, f"job-preview-{k}").text for k in keys]


def _hint(user: User) -> str | None:
    hint = _el(user, "job-preview-hint")
    return hint.text if hint.visible else None


def _supply_line(user: User, index: int, supply_id, quantity: str, name=None, cost=None) -> None:
    _set(user, f"supply_id-{index}", supply_id)
    _type(user, f"supply-quantity-{index}", quantity)
    if name is not None:
        _type(user, f"supply-name-{index}", name)
    if cost is not None:
        _type(user, f"supply-unit_cost-{index}", cost)


def _e4_job(db, printer, filament, iman) -> PrintJob:
    data = PrintJobCreate(
        part_name="Soporte con imanes",
        printer_id=printer.id,
        filaments=[{"filament_id": filament.id, "grams_used": 27.19}],
        supplies=[
            {"supply_id": iman.id, "quantity": 2},
            {"supply_id": None, "quantity": 1, "name": "Caja", "unit_cost": 500},
        ],
        print_time_minutes=56,
        status="OK",
    )
    return job_service.create_job(db, data)


def _saved_supplies(db) -> list[tuple]:
    (job,) = _jobs(db)
    return [
        (line.supply_id, line.quantity, line.name_snapshot, line.unit_cost_snapshot)
        for line in job.supply_lines
    ]


async def test_e4_preview_equals_saved(user: User, db, ana):
    # AC-JOB-65
    _printer(db)
    _filament(db)
    iman = _supply(db)
    await _open_page(user)
    await _new(user)
    await user.should_see(messages.JOB_SUPPLIES)
    _fill(user)
    _add_supply(user)
    _supply_line(user, 0, iman.id, "2")
    _add_supply(user)
    _supply_line(user, 1, job_modal.OTRO, "1", "Caja", "500")
    assert _el(user, "job-supply-total-0").text == "= $ 300"
    assert _el(user, "job-supply-total-1").text == "= $ 500"
    assert _labour_preview(user) == [
        "$ 659", "$ 800", "$ 0", "$ 1.459", "$ 2.200", "$ 2.800", "$ 3.500", "$ 4.100"
    ]
    assert _hint(user) is None
    _save(user)
    await _notified(user, messages.JOB_CREATED)
    (job,) = _jobs(db)
    assert (
        job.production_cost, job.supplies_cost, job.total_cost, job.price_2x, job.price_3x,
        job.price_4x,
    ) == (659, 800, 1459, 2200, 2800, 3500)
    assert _saved_supplies(db) == [(iman.id, 2, "Imán 10 mm", 150), (None, 1, "Caja", 500)]


async def test_supply_lines_add_remove_and_limit(user: User, db, ana):
    # AC-JOB-66
    _printer(db)
    _filament(db)
    _supply(db)
    await _open_page(user)
    await _new(user)
    assert _supply_count(user) == 0  # no line on create
    _fill(user)
    assert _full_preview(user)[:3] == ["$ 659", "$ 0", "$ 659"]
    for _ in range(10):
        _add_supply(user)
    assert _supply_count(user) == 10
    assert not _el(user, "job-supply-add").enabled
    _add_supply(user)  # ignored: the button is disabled
    assert _supply_count(user) == 10
    remove = _el(user, "job-supply-remove-9")
    assert remove.props["aria-label"] == messages.REMOVE_SUPPLY == "Quitar insumo"
    assert _shown(user, "job-supply-remove-0")
    _remove_supply(user, 9)
    assert _el(user, "job-supply-add").enabled
    for index in range(8, -1, -1):
        _remove_supply(user, index)
    assert _supply_count(user) == 0
    _save(user)
    await _notified(user, messages.JOB_CREATED)
    (job,) = _jobs(db)
    assert (job.supplies_cost, job.total_cost, job.supply_lines) == (0, 659, [])


async def test_full_modal_scrolls_with_the_buttons_outside(user: User, db, ana):
    # 16 filament lines and 10 supply lines: the body scrolls, Cancelar / Guardar stay
    # outside it (the 1280 x 720 look is the owner's manual check)
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _new(user)
    for _ in range(15):
        _add_line(user)
    for _ in range(10):
        _add_supply(user)
    _set(user, "design-mode", "hourly")
    _set(user, "postprocess-mode", "fixed")
    body = _el(user, "job-body")
    assert "overflow-y: auto" in str(body.style) or body.style.get("overflow-y") == "auto"
    inside = {m for e in body.descendants() for m in e._markers}
    assert {
        "job-filament_id-15", "job-supply_id-9", "job-design-rate", "job-postprocess-amount",
        "job-preview-5x",
    } <= inside
    assert not inside & {"job-cancel", "job-save"}


async def test_otro_fields(user: User, db, ana, monkeypatch):
    # AC-JOB-67
    _printer(db)
    _filament(db)
    iman = _supply(db)
    await _open_page(user)
    await _new(user)
    _fill(user)
    _add_supply(user)
    assert not _shown(user, "job-supply-name-0")
    _supply_line(user, 0, job_modal.OTRO, "1", "Caja")
    assert _shown(user, "job-supply-name-0") and _shown(user, "job-supply-unit_cost-0")
    assert _el(user, "job-supply-name-0").props["label"] == messages.SUPPLY_NAME
    assert _el(user, "job-supply-unit_cost-0").props["label"] == "Costo unitario ($)"
    assert _full_preview(user) == ["—"] * 6
    assert _hint(user) == messages.PREVIEW_SUPPLIES_HINT
    _save(user)
    await user.should_see(messages.REQUIRED, retries=RETRIES)
    assert _el(user, "job-supply-unit_cost-0").error == messages.REQUIRED
    assert _jobs(db) == []
    _type(user, "supply-unit_cost-0", "500")
    await user.should_see("= $ 500")
    assert _el(user, "job-supply-unit_cost-0").error is None
    assert _full_preview(user)[1] == "$ 500"
    # Switching to a catalog supply hides the Otro inputs and keeps their text
    _set(user, "supply_id-0", iman.id)
    assert not _shown(user, "job-supply-name-0")
    assert _el(user, "job-supply-name-0").value == "Caja"
    assert _full_preview(user)[1] == "$ 150"
    sent = []
    real_save = job_modal._save_job
    monkeypatch.setattr(
        job_modal, "_save_job", lambda *args: (sent.append(args[1]), real_save(*args))
    )
    _save(user)
    await _notified(user, messages.JOB_CREATED)
    (payload,) = sent
    (line,) = payload.supplies
    assert line.model_fields_set == {"supply_id", "quantity"}
    assert _saved_supplies(db) == [(iman.id, 1, "Imán 10 mm", 150)]


async def test_duplicate_supply_and_quantity_messages(user: User, db, ana):
    # AC-JOB-68
    _printer(db)
    _filament(db)
    iman = _supply(db)
    await _open_page(user)
    await _new(user)
    _fill(user)
    _add_supply(user)
    _supply_line(user, 0, iman.id, "1")
    _add_supply(user)
    _supply_line(user, 1, iman.id, "2")
    assert _full_preview(user) == ["—"] * 6
    _save(user)
    message = "Ese insumo ya está en otra línea."
    assert messages.ERROR_MESSAGES[ErrorCode.DUPLICATE_SUPPLY] == message
    await user.should_see(message, retries=RETRIES)
    assert _el(user, "job-supply_id-1").error == message
    assert _el(user, "job-supply_id-0").error is None
    assert _jobs(db) == []
    _remove_supply(user, 1)
    for text, expected in (
        ("1,5", messages.INVALID_NUMBER),
        ("0", "Tiene que ser al menos 1."),
        ("101", "El máximo es 100."),
    ):
        _type(user, "supply-quantity-0", text)
        _save(user)
        await user.should_see(expected, retries=RETRIES)
        assert _el(user, "job-supply-quantity-0").error == expected
    # Two Otro lines with the same name save fine
    _supply_line(user, 0, job_modal.OTRO, "1", "Caja", "500")
    _add_supply(user)
    _supply_line(user, 1, job_modal.OTRO, "2", "Caja", "100")
    _save(user)
    await _notified(user, messages.JOB_CREATED)
    assert _saved_supplies(db) == [(None, 1, "Caja", 500), (None, 2, "Caja", 100)]


async def test_edit_with_an_inactive_stored_supply(user: User, db, ana, monkeypatch):
    # AC-JOB-69
    printer = _printer(db)
    filament = _filament(db)
    iman = _supply(db)
    spare = _supply(db, name="Tornillo", unit_cost=30)
    job = _e4_job(db, printer, filament, iman)
    supply_service.update_supply(db, iman.id, SupplyUpdate(unit_cost=200))
    supply_service.deactivate_supply(db, iman.id)
    await _open_page(user)
    await _edit(user, job.id)
    assert _supply_count(user) == 2
    line0 = _el(user, "job-supply_id-0")
    assert line0.value == iman.id
    assert line0.options[iman.id] == "Imán 10 mm (inactivo)"
    assert _el(user, "job-supply_id-1").value == job_modal.OTRO
    assert [_el(user, f"job-supply-{f}-1").value for f in ("name", "unit_cost")] == ["Caja", "500"]
    assert _el(user, "job-supply-total-0").text == "= $ 300"  # the snapshot, not 200
    assert _full_preview(user)[:3] == ["$ 659", "$ 800", "$ 1.459"]
    assert not _save_enabled(user)
    # A line added later offers only active supplies and Otro
    _add_supply(user)
    assert list(_el(user, "job-supply_id-2").options) == [spare.id, job_modal.OTRO]
    assert _save_enabled(user)
    _remove_supply(user, 2)
    assert not _save_enabled(user)
    sent = []
    real_save = job_modal._save_job
    monkeypatch.setattr(
        job_modal, "_save_job", lambda *args: (sent.append(args[1]), real_save(*args))
    )
    _type(user, "supply-quantity-0", "3")
    assert _full_preview(user)[1] == "$ 950"
    _save(user)
    await _notified(user, messages.JOB_SAVED)
    (payload,) = sent
    assert payload.model_fields_set == {"supplies"}
    assert _saved_supplies(db) == [(iman.id, 3, "Imán 10 mm", 150), (None, 1, "Caja", 500)]
    (saved,) = _jobs(db)
    assert (saved.supplies_cost, saved.total_cost) == (950, 1609)


@pytest.mark.parametrize("close", ["shake", "cancel"])
async def test_supply_lines_and_the_discard_guard(user: User, db, ana, close):
    # AC-JOB-69 (D17): removing a stored line enables Guardar; Esc after adding a line asks
    printer = _printer(db)
    filament = _filament(db)
    iman = _supply(db)
    job = _e4_job(db, printer, filament, iman)

    def attempt() -> None:
        if close == "shake":
            user.find(marker="job-dialog").trigger("shake")
        else:
            user.find(marker="job-cancel").click()

    await _open_page(user)
    await _edit(user, job.id)
    _remove_supply(user, 1)
    assert _save_enabled(user)
    attempt()
    await user.should_see(messages.DISCARD_TITLE)
    user.find(marker="job-discard-discard").click()
    await _closed(user)

    await _edit(user, job.id)
    assert _supply_count(user) == 2  # reopening shows the stored lines again
    _add_supply(user)
    attempt()
    await user.should_see(messages.DISCARD_TITLE)
    assert _dialog_open(user)
    user.find(marker="job-discard-discard").click()
    await _closed(user)

    # An empty line added and removed is no change
    await _edit(user, job.id)
    _add_supply(user)
    _remove_supply(user, 2)
    attempt()
    await _closed(user)


async def test_hidden_otro_text_is_not_a_change(user: User, db, ana):
    # §5 *Unsaved changes*: the text kept after leaving Otro is not compared
    printer = _printer(db)
    filament = _filament(db)
    iman = _supply(db)
    job = _e4_job(db, printer, filament, iman)
    await _open_page(user)
    await _edit(user, job.id)
    _set(user, "supply_id-0", job_modal.OTRO)
    assert _save_enabled(user)
    _type(user, "supply-name-0", "Bolsa")
    _set(user, "supply_id-0", iman.id)
    assert not _save_enabled(user)
    assert _el(user, "job-supply-name-0").value == "Bolsa"


async def test_supply_and_production_hints(user: User, db, ana):
    # AC-JOB-71
    _printer(db)
    _filament(db)
    iman = _supply(db)
    await _open_page(user)
    await _new(user)
    _fill(user)
    assert _hint(user) is None
    _add_supply(user)
    _set(user, "supply_id-0", iman.id)
    assert _full_preview(user) == ["—"] * 6
    assert _hint(user) == "Completá los datos de los insumos para ver el costo."
    _type(user, "grams-0", "")
    assert _hint(user) == messages.PREVIEW_HINT
    _type(user, "grams-0", "27,19")
    _type(user, "supply-quantity-0", "2")
    assert _hint(user) is None
    _set(user, "status", "FAILED")
    assert _full_preview(user) == ["$ 659", "$ 300", "$ 959", "—", "—", "—"]


async def test_filament_errors_come_before_supply_errors(user: User, db, ana):
    # AC-JOB-70 (modal part): a duplicate filament on line 1 and an inactive supply on line 0
    _printer(db)
    negro = _filament(db)
    iman = _supply(db)
    await _open_page(user)
    await _new(user)
    _set(user, "filament_id-0", negro.id)
    _fill(user)
    _add_line(user)
    _set(user, "filament_id-1", negro.id)
    _type(user, "grams-1", "10")
    _add_supply(user)
    _supply_line(user, 0, iman.id, "2")
    supply_service.deactivate_supply(db, iman.id)
    _save(user)
    message = messages.ERROR_MESSAGES[ErrorCode.DUPLICATE_FILAMENT]
    await user.should_see(message, retries=RETRIES)
    assert _el(user, "job-filament_id-1").error == message
    assert _el(user, "job-supply_id-0").error is None
    # With the filament fixed, the supply error shows under its line
    _set(user, "filament_id-1", None)
    _remove_line(user, 1)
    _save(user)
    message = messages.ERROR_MESSAGES[ErrorCode.INACTIVE_SUPPLY]
    await user.should_see(message, retries=RETRIES)
    assert _el(user, "job-supply_id-0").error == message
    assert _jobs(db) == []


async def test_supply_list_error_shows_under_the_section_title(user: User, db, ana, monkeypatch):
    # AC-JOB-70 (modal part): an 11-line `too_long` through the error mapping
    _printer(db)
    _filament(db)

    def too_long(*args):
        PrintJobCreate.model_validate({
            "part_name": "x", "printer_id": 1, "print_time_minutes": 1, "status": "OK",
            "filaments": [{"filament_id": 1, "grams_used": 1}],
            "supplies": [
                {"supply_id": None, "quantity": 1, "name": "Caja", "unit_cost": 1}
                for _ in range(11)
            ],
        })

    monkeypatch.setattr(job_modal, "_save_job", too_long)
    await _open_page(user)
    await _new(user)
    assert not _el(user, "job-supplies-error").visible
    _fill(user)
    _save(user)
    await user.should_see("Máximo 10 insumos.", retries=RETRIES)
    error = _el(user, "job-supplies-error")
    assert error.visible and error.text == "Máximo 10 insumos."
    assert _dialog_open(user)
    _add_supply(user)  # a line change clears the list error
    assert not _el(user, "job-supplies-error").visible


async def test_supply_not_found_under_its_line(user: User, db, ana, monkeypatch):
    # §1.1 *Line-indexed errors*: `not_found` on a supply line
    _printer(db)
    _filament(db)
    iman = _supply(db)
    await _open_page(user)
    await _new(user)
    _fill(user)
    _add_supply(user)
    _supply_line(user, 0, iman.id, "1")

    def gone(*args):
        raise job_service.NotFoundError("supply", "supply_id", index=0)

    monkeypatch.setattr(job_modal, "_save_job", gone)
    _save(user)
    await user.should_see(messages.NOT_FOUND, retries=RETRIES)
    assert _el(user, "job-supply_id-0").error == messages.NOT_FOUND
    assert _dialog_open(user)


async def test_supply_select_options(user: User, db, ana):
    # AC-CAT-33 (select half): duplicates get `(#id)`, `Otro` last, inactive ones left out
    _printer(db)
    _filament(db)
    iman1 = _supply(db, name="Iman")
    iman2 = _supply(db, name="imán")
    caja = _supply(db, name="Caja")
    _supply(db, name="Viejo", active=False)
    await _open_page(user)
    await _new(user)
    _add_supply(user)
    select = _el(user, "job-supply_id-0")
    assert select.value is None
    assert select.props["display-value"] == messages.CHOOSE_SUPPLY == "Elegí un insumo"
    assert list(select.options.items()) == [
        (caja.id, "Caja"),
        (iman1.id, "Iman (#1)"),
        (iman2.id, "imán (#2)"),
        (job_modal.OTRO, "Otro"),
    ]


# --- Mano de obra (D30, #122) ---


def _labour_preview(user: User) -> list[str]:
    keys = ("cost", "supplies", "labour", "total", "2x", "3x", "4x", "5x")
    return [_el(user, f"job-preview-{k}").text for k in keys]


def _set_labour_rate(value: int) -> None:
    with db_session() as db:
        update_variables(db, CostVariablesUpdate(labour_rate_per_hour=value))


async def test_labour_section_defaults_and_hourly_prefill(user: User, db, ana):
    # AC-JOB-74
    _printer(db)
    _filament(db)
    _set_labour_rate(5000)
    await _open_page(user)
    await _new(user)
    await user.should_see(messages.JOB_LABOUR)
    assert [_el(user, f"job-{i}-mode").value for i in ("design", "postprocess")] == ["no", "no"]
    assert not _shown(user, "job-design-amount") and not _shown(user, "job-design-rate")
    _fill(user)
    assert _labour_preview(user)[2] == "$ 0"
    _set(user, "postprocess-mode", "hourly")
    assert _shown(user, "job-postprocess-rate") and _shown(user, "job-postprocess-minutes")
    assert _el(user, "job-postprocess-rate").value == "5.000"
    assert _el(user, "job-postprocess-minutes").value == ""
    assert _labour_preview(user) == ["—"] * 8
    assert _hint(user) == messages.PREVIEW_LABOUR_HINT
    _type(user, "postprocess-minutes", "30")
    assert _el(user, "job-postprocess-minutes-helper").text == "= 30 min"
    assert _el(user, "job-postprocess-total").text == "= $ 2.500"
    assert _labour_preview(user)[2] == "$ 2.500"
    assert _hint(user) is None
    # The pre-fill happens once: a cleared rate stays empty after switching back
    _type(user, "postprocess-rate", "")
    _set(user, "postprocess-mode", "no")
    _set(user, "postprocess-mode", "hourly")
    assert _el(user, "job-postprocess-rate").value == ""


async def test_e11_preview_equals_saved(user: User, db, ana):
    # AC-JOB-75
    _printer(db)
    _filament(db)
    set_margin(15)
    _set_labour_rate(5000)
    await _open_page(user)
    await _new(user)
    _fill(user)
    _set(user, "design-mode", "fixed")
    _type(user, "design-amount", "3.000")
    assert _el(user, "job-design-amount-helper").text == "= $ 3.000"
    _set(user, "postprocess-mode", "hourly")
    _type(user, "postprocess-minutes", "30")
    assert _labour_preview(user) == [
        "$ 758", "$ 0", "$ 5.500", "$ 6.258", "$ 7.100", "$ 7.800", "$ 8.600", "$ 9.300"
    ]
    assert _el(user, "job-preview-margin").text == "Incluye 15 % de margen de error."
    _save(user)
    await _notified(user, messages.JOB_CREATED)
    (job,) = _jobs(db)
    assert (
        job.production_cost, job.supplies_cost, job.labour_cost, job.total_cost,
        job.price_2x, job.price_3x, job.price_4x, job.price_5x, job.error_margin_percent_snapshot,
    ) == (758, 0, 5500, 6258, 7100, 7800, 8600, 9300, 15)
    assert (job.design_mode, job.design_amount, job.design_rate) == ("fixed", 3000, None)
    assert (job.postprocess_mode, job.postprocess_rate, job.postprocess_minutes) == (
        "hourly", 5000, 30
    )


async def test_edit_labour_mode_switch_and_no(user: User, db, ana, monkeypatch):
    # AC-JOB-76
    printer = _printer(db)
    filament = _filament(db)
    job = job_service.create_job(db, PrintJobCreate(
        part_name="Soporte", printer_id=printer.id,
        filaments=[{"filament_id": filament.id, "grams_used": 27.19}],
        print_time_minutes=56, status="OK",
        design={"mode": "hourly", "rate": 7000, "minutes": 60},
    ))
    _set_labour_rate(5000)
    await _open_page(user)
    await _edit(user, job.id)
    assert _el(user, "job-design-mode").value == "hourly"
    assert (_el(user, "job-design-rate").value, _el(user, "job-design-minutes").value) == (
        "7.000", "60"
    )
    assert not _save_enabled(user)
    _set(user, "design-mode", "fixed")
    assert _save_enabled(user)
    _set(user, "design-mode", "hourly")
    assert _el(user, "job-design-rate").value == "7.000"  # never the variable
    assert not _save_enabled(user)
    payloads = []
    original = job_modal._save_job
    monkeypatch.setattr(
        job_modal, "_save_job", lambda *args: (payloads.append(args[1]), original(*args))
    )
    _set(user, "design-mode", "no")
    _save(user)
    await _notified(user, messages.JOB_SAVED)
    assert payloads[0].model_dump(exclude_unset=True) == {"design": None}
    saved = _jobs(db)[0]
    assert (saved.design_mode, saved.design_rate, saved.labour_cost) == (None, None, 0)


async def test_migrated_job_margin_line(user: User, db, ana):
    # AC-JOB-77: E15's job (margin 0) keeps 0 % until the production group is recaptured
    printer = _printer(db)
    twin = _printer(db, name="Bambu Lab A1 bis")
    filament = _filament(db)
    job = job_service.create_job(db, PrintJobCreate(
        part_name="Soporte", printer_id=printer.id,
        filaments=[{"filament_id": filament.id, "grams_used": 27.19}],
        print_time_minutes=56, status="OK",
    ))
    assert job.error_margin_percent_snapshot == 0
    set_margin(15)
    await _open_page(user)
    await _edit(user, job.id)
    assert _el(user, "job-preview-margin").text == "Incluye 0 % de margen de error."
    assert _el(user, "job-preview-cost").text == "$ 659"
    _set(user, "printer_id", twin.id)
    assert _el(user, "job-preview-margin").text == "Incluye 15 % de margen de error."
    assert _el(user, "job-preview-cost").text == "$ 758"


async def test_labour_amount_errors_and_discard(user: User, db, ana):
    # AC-JOB-78
    _printer(db)
    _filament(db)
    await _open_page(user)
    await _new(user)
    _fill(user)
    _set(user, "design-mode", "fixed")
    _save(user)
    await user.should_see(messages.REQUIRED, retries=RETRIES)
    assert _el(user, "job-design-amount").error == "Completá este campo."
    _type(user, "design-amount", "10.000.001")
    _save(user)
    await user.should_see("El máximo es $ 10.000.000.", retries=RETRIES)
    assert _el(user, "job-design-amount").error == "El máximo es $ 10.000.000."
    assert _jobs(db) == []
    user.find(marker="job-dialog").trigger("shake")
    await user.should_see(messages.DISCARD_TITLE)
    user.find(marker="job-discard-discard").click()
    assert not _dialog_open(user)
    # A labour mode change alone asks too
    await _new(user)
    _set(user, "postprocess-mode", "fixed")
    user.find(marker="job-dialog").trigger("shake")
    await user.should_see(messages.DISCARD_TITLE)
    assert _dialog_open(user)
    assert _jobs(db) == []
