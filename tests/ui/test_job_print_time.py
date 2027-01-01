"""The job modal's print time as `Horas` + `Minutos` (spec §5 *Print time input*, D33, #160).

AC-JOB-79 to 87. The official job's other inputs (E10): one printer and one
filament (both preselected), `Soporte`, `27,19` g.
"""

import asyncio
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from nicegui import app as nicegui_app
from nicegui.testing import User

from printlog.database import db_session
from printlog.models import PrintJob
from printlog.schemas.print_job import PrintJobCreate
from printlog.services import print_job as job_service
from printlog.services import user as user_service
from printlog.ui import job_modal, messages
from printlog.ui.calculator import CALCULATOR_PATH
from printlog.ui.print_time import STORAGE_KEY
from tests.helpers import ANA_PASSWORD, log_in, set_print_time_mode
from tests.ui.test_job_modal import (
    _closed,
    _dialog_open,
    _edit,
    _el,
    _filament,
    _jobs,
    _new,
    _notified,
    _open_page,
    _preview,
    _printer,
    _save,
    _save_enabled,
    _type,
)

pytestmark = pytest.mark.asyncio

RETRIES = 50
DASH = ["—"] * 4
MAX_H = messages.PRINT_TIME_HOURS_MAX
MAX_M = messages.PRINT_TIME_MINUTES_MAX


def _time(user: User, hours: str, minutes: str) -> None:
    """Type both split fields (an empty text clears the field)."""
    for field, text in (("time-hours", hours), ("time-minutes", minutes)):
        element = user.find(marker=f"job-{field}").clear()
        if text:
            element.type(text)


def _mode(user: User, minutes_only: bool) -> None:
    _el(user, "job-time-mode").value = minutes_only


def _helper(user: User) -> str:
    return _el(user, "job-minutes-helper").text


def _errors(user: User) -> tuple[str | None, str | None]:
    return _el(user, "job-time-hours").error, _el(user, "job-time-minutes").error


async def _save_shows(user: User, marker: str, expected) -> None:
    """Click **Guardar** and wait until `marker`'s error is `expected` (the save is async)."""
    _save(user)
    for _ in range(RETRIES):
        if _el(user, marker).error == expected:
            return
        await asyncio.sleep(0.02)
    raise AssertionError(f"{marker}: {_el(user, marker).error!r} != {expected!r}")


def _stored(user_id: int):
    return nicegui_app.storage.general.get(STORAGE_KEY, {}).get(str(user_id))


def _official(db) -> None:
    _printer(db)
    _filament(db)


def _job(db, minutes: int) -> PrintJob:
    printer = _printer(db)
    filament = _filament(db)
    return job_service.create_job(
        db,
        PrintJobCreate(
            part_name="Soporte",
            printer_id=printer.id,
            filaments=[{"filament_id": filament.id, "grams_used": Decimal("27.2")}],
            print_time_minutes=minutes,
            status="OK",
            printed_at=datetime(2026, 1, 1, tzinfo=UTC),
        ),
    )


async def _new_official(user: User) -> None:
    await _new(user)
    _type(user, "part_name", "Soporte")
    _type(user, "grams-0", "27,19")


async def test_opens_in_split_mode(user: User, db, ana):  # AC-JOB-79
    _official(db)
    await _open_page(user)
    await _new(user)
    await user.should_see(messages.PRINT_TIME)
    await user.should_see(messages.PRINT_TIME_MINUTES_ONLY)
    assert _el(user, "job-time-mode").value is False
    assert _el(user, "job-time-hours").visible and _el(user, "job-time-minutes").visible
    assert not _el(user, "job-minutes").visible
    assert (_el(user, "job-time-hours").value, _el(user, "job-time-minutes").value) == ("", "")
    assert _helper(user) == ""
    assert _el(user, "job-preview-hint").text == (
        "Completá impresora, filamento, gramos y tiempo para ver el costo."
    )


async def test_split_saves_the_total(user: User, db, ana):  # AC-JOB-80, AC-PRS-06
    _official(db)
    await _open_page(user)
    await _new_official(user)
    _time(user, "2", "15")
    assert _helper(user) == "= 2 h 15 min"
    split_preview = _preview(user)
    assert split_preview != DASH
    _mode(user, True)
    assert _el(user, "job-minutes").value == "135"
    assert _helper(user) == "= 2 h 15 min"
    assert _preview(user) == split_preview
    _mode(user, False)
    _save(user)
    await _notified(user, messages.JOB_CREATED)
    (job,) = _jobs(db)
    assert job.print_time_minutes == 135
    await user.should_see("2 h 15 min")


@pytest.mark.parametrize(
    ("hours", "minutes", "helper", "saved"), [("7", "", "= 7 h", 420), ("", "45", "= 45 min", 45)]
)
async def test_one_empty_field_counts_as_zero(user: User, db, ana, hours, minutes, helper, saved):
    # AC-JOB-81
    _official(db)
    await _open_page(user)
    await _new_official(user)
    _time(user, hours, minutes)
    assert _helper(user) == helper
    _save(user)
    await _notified(user, messages.JOB_CREATED)
    assert [j.print_time_minutes for j in _jobs(db)] == [saved]


async def test_split_errors_on_save(user: User, db, ana):  # AC-JOB-82
    _official(db)
    await _open_page(user)
    await _new_official(user)
    for hours, minutes, expected in (
        ("", "60", (None, MAX_M)),
        ("337", "", (MAX_H, None)),
        ("336", "1", (MAX_H, None)),
        ("0", "0", (messages.AT_LEAST.format(ge=1), None)),
        ("1,5", "", (messages.INVALID_NUMBER, None)),
        ("-1", "", (messages.NOT_NEGATIVE, None)),
        ("", "abc", (None, messages.INVALID_NUMBER)),
        ("", "", (messages.REQUIRED, None)),
    ):
        _time(user, hours, minutes)
        assert _errors(user) == (None, None)
        marker = "job-time-hours" if expected[0] else "job-time-minutes"
        await _save_shows(user, marker, expected[0] or expected[1])
        assert _errors(user) == expected, (hours, minutes)
        assert _helper(user) == ""
        assert _preview(user) == DASH
        assert _dialog_open(user)
        assert _jobs(db) == []


async def test_any_split_edit_clears_both_errors(user: User, db, ana):  # §5 *Errors*
    _official(db)
    await _open_page(user)
    await _new_official(user)
    _time(user, "abc", "60")
    await _save_shows(user, "job-time-hours", messages.INVALID_NUMBER)
    assert _errors(user) == (messages.INVALID_NUMBER, MAX_M)
    _type(user, "time-minutes", "6")
    assert _errors(user) == (None, None)


async def test_minutes_mode_keeps_the_schema_errors(user: User, db, ana):  # AC-JOB-83
    _official(db)
    set_print_time_mode(ana.id, "minutes")
    await _open_page(user)
    await _new_official(user)
    assert _el(user, "job-time-mode").value is True
    _type(user, "minutes", "20161")
    await _save_shows(user, "job-minutes", "El máximo es 20.160 min.")
    _type(user, "minutes", "0")
    await _save_shows(user, "job-minutes", messages.AT_LEAST.format(ge=1))
    assert _jobs(db) == []


async def test_switching_converts(user: User, db, ana):  # AC-JOB-84
    _official(db)
    await _open_page(user)
    await _new(user)
    _mode(user, True)
    _type(user, "minutes", "135")
    assert _helper(user) == "= 2 h 15 min"
    _mode(user, False)
    assert (_el(user, "job-time-hours").value, _el(user, "job-time-minutes").value) == ("2", "15")
    assert _helper(user) == "= 2 h 15 min"
    _time(user, "1", "90")
    _mode(user, True)
    assert _el(user, "job-minutes").value == "150"
    _mode(user, False)
    _time(user, "", "")
    _mode(user, True)
    assert _el(user, "job-minutes").value == ""
    _mode(user, False)
    assert (_el(user, "job-time-hours").value, _el(user, "job-time-minutes").value) == ("", "")
    _time(user, "2", "")
    _mode(user, True)
    assert _el(user, "job-minutes").value == "120"
    _mode(user, False)
    assert _stored(ana.id) == "split"
    _time(user, "abc", "")
    _mode(user, True)
    assert _el(user, "job-time-mode").value is False
    assert _el(user, "job-time-hours").visible and not _el(user, "job-minutes").visible
    assert _el(user, "job-time-hours").error == messages.INVALID_NUMBER
    assert _stored(ana.id) == "split"


async def test_converted_out_of_range_shows_on_save(user: User, db, ana):  # §5 *Switching converts*
    _official(db)
    await _open_page(user)
    await _new_official(user)
    _mode(user, True)
    _type(user, "minutes", "30000")
    _mode(user, False)
    assert (_el(user, "job-time-hours").value, _el(user, "job-time-minutes").value) == ("500", "0")
    assert _errors(user) == (None, None)
    await _save_shows(user, "job-time-hours", MAX_H)
    assert _errors(user) == (MAX_H, None)
    assert _jobs(db) == []


def _updated_at(job_id: int):
    with db_session() as session:
        return session.get(PrintJob, job_id).updated_at


async def test_edit_opens_in_the_mode_and_a_toggle_is_no_change(user: User, db, ana):  # AC-JOB-85
    job = _job(db, 420)
    before = _updated_at(job.id)
    await _open_page(user)
    await _edit(user, job.id)
    assert (_el(user, "job-time-hours").value, _el(user, "job-time-minutes").value) == ("7", "0")
    assert _helper(user) == "= 7 h"
    _mode(user, True)
    assert _el(user, "job-minutes").value == "420"
    assert not _save_enabled(user)
    _mode(user, False)
    assert not _save_enabled(user)
    user.find(marker="job-dialog").trigger("shake")  # Esc
    await _closed(user)
    assert not _el(user, "job-discard").value
    assert _updated_at(job.id) == before
    # The last accepted toggle stored split; minutes mode opens with `420`
    set_print_time_mode(ana.id, "minutes")
    await _edit(user, job.id)
    assert _el(user, "job-minutes").value == "420" and _el(user, "job-time-mode").value is True
    user.find(marker="job-cancel").click()
    await _closed(user)
    set_print_time_mode(ana.id, "split")
    await _edit(user, job.id)
    _time(user, "6", "60")
    assert _save_enabled(user)
    await _save_shows(user, "job-time-minutes", MAX_M)
    assert _errors(user) == (None, MAX_M)
    assert _dialog_open(user)
    assert _updated_at(job.id) == before


async def test_edit_sends_only_the_total(user: User, db, ana, monkeypatch):  # AC-JOB-86
    job = _job(db, 420)
    await _open_page(user)
    await _edit(user, job.id)
    sent = []
    real_save = job_modal._save_job
    monkeypatch.setattr(
        job_modal, "_save_job", lambda *args: (sent.append(args[1]), real_save(*args))
    )
    _type(user, "time-minutes", "30")
    _save(user)
    await _notified(user, messages.JOB_SAVED)
    (payload,) = sent
    assert payload.model_fields_set == {"print_time_minutes"}
    assert payload.print_time_minutes == 450
    await user.should_see("7 h 30 min")


async def _logout(user: User) -> None:
    user.find(messages.NAV_LOGOUT).click()
    await user.should_see(messages.LOGIN_BUTTON, retries=RETRIES)


async def test_mode_is_remembered_per_user(user: User, db, ana):  # AC-JOB-87
    _official(db)
    bruno = user_service.create_user(db, "bruno", ANA_PASSWORD)
    with db_session() as session:
        rows_before = session.query(PrintJob).count()
    await _open_page(user)
    await _new(user)
    _mode(user, True)
    user.find(marker="job-cancel").click()
    await _closed(user)
    assert _stored(ana.id) == "minutes"
    await user.open("/")
    await _new(user)
    assert _el(user, "job-time-mode").value is True and _el(user, "job-minutes").visible
    user.find(marker="job-cancel").click()
    await user.open(CALCULATOR_PATH)
    await user.should_see(messages.CALC_HINT, retries=RETRIES)
    assert _el(user, "calc-time-mode").value is True
    await user.open("/")
    await user.should_see(marker="status-filter")
    await _logout(user)
    await log_in(user, "ana", ANA_PASSWORD)
    await _new(user)
    assert _el(user, "job-time-mode").value is True
    user.find(marker="job-cancel").click()
    await _logout(user)
    await log_in(user, "bruno", ANA_PASSWORD)
    await _new(user)
    assert _el(user, "job-time-mode").value is False
    assert _stored(bruno.id) is None
    user.find(marker="job-cancel").click()
    await _logout(user)
    nicegui_app.storage.general[STORAGE_KEY] = {
        **nicegui_app.storage.general[STORAGE_KEY], str(ana.id): "hours"
    }
    await log_in(user, "ana", ANA_PASSWORD)
    await _new(user)
    assert _el(user, "job-time-mode").value is False
    with db_session() as session:
        assert session.query(PrintJob).count() == rows_before
