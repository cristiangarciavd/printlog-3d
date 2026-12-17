"""The **Variables** section of `/catalogs` under the `User` fixture (spec §5, D30, #121).

AC-CAT-37, AC-CAT-41, AC-CAT-42 (UI part: expired session). Inputs are
marked `variables-<field>`, the button `variables-save`.
"""

import asyncio
import threading
from datetime import UTC, datetime, timedelta

import pytest
from nicegui import ui
from nicegui.testing import User

from printlog.models import CostVariablesRow
from printlog.schemas.cost_variables import CostVariablesUpdate
from printlog.schemas.filament import FilamentCreate
from printlog.schemas.print_job import PrintJobCreate
from printlog.schemas.printer import PrinterCreate
from printlog.services import clock
from printlog.services import filament as filament_service
from printlog.services import print_job as job_service
from printlog.services import printer as printer_service
from printlog.services.variables import VARIABLES_ID, update_variables
from printlog.ui import catalogs, messages, variables_section
from printlog.ui.parsing import NumberParseError, parse_int
from printlog.ui.variables_section import percent_helper
from tests.helpers import ANA_PASSWORD, log_in

pytestmark = pytest.mark.asyncio

RETRIES = 50
KWH, MARGIN, RATE = "kwh_cost", "error_margin_percent", "labour_rate_per_hour"
OLD = datetime(2026, 1, 1, tzinfo=UTC)
JOB_COSTS = ("production_cost", "price_2x", "price_3x", "price_4x", "error_margin_percent_snapshot")


@pytest.fixture
def stored(db) -> CostVariablesRow:
    """Variables `150 / 15 / 5000` (AC-CAT-41), with a known `updated_at`."""
    update_variables(db, CostVariablesUpdate(kwh_cost=150, error_margin_percent=15, labour_rate_per_hour=5000))
    row = db.get(CostVariablesRow, VARIABLES_ID)
    row.updated_at = OLD
    db.commit()
    return row


def _row(db) -> CostVariablesRow:
    db.expire_all()
    return db.get(CostVariablesRow, VARIABLES_ID)


async def _open(user: User) -> None:
    await log_in(user, "ana", ANA_PASSWORD)
    await user.open(catalogs.CATALOGS_PATH)
    await user.should_see(messages.VARIABLES_HINT)


def _input(user: User, field: str) -> ui.input:
    (element,) = user.find(marker=f"variables-{field}").elements
    return element


def _type(user: User, field: str, text: str) -> None:
    user.find(marker=f"variables-{field}").clear().type(text)


def _helper(user: User, field: str) -> str:
    (element,) = user.find(marker=f"variables-{field}-helper").elements
    return element.text


def _save_enabled(user: User) -> bool:
    (button,) = user.find(marker="variables-save").elements
    return button.enabled


async def _until(predicate) -> None:
    for _ in range(RETRIES):
        if predicate():
            return
        await asyncio.sleep(0.02)
    assert predicate()


async def test_page_title_header_and_section_order(user: User, ana, stored):  # AC-CAT-37
    await _open(user)
    await user.should_see(kind=ui.link, content=messages.CATALOGS_AND_VARIABLES)
    await user.should_see(kind=ui.label, content=messages.CATALOGS_AND_VARIABLES)
    links = [e.text for e in user.current_layout.descendants() if isinstance(e, ui.link)]
    assert messages.NAV_CATALOGS not in links
    for text in (messages.VARIABLES_KWH, messages.VARIABLES_MARGIN, messages.VARIABLES_LABOUR_RATE):
        await user.should_see(text)
    assert [_input(user, f).value for f in (KWH, MARGIN, RATE)] == ["150", "15", "5.000"]
    assert [_helper(user, f) for f in (KWH, MARGIN, RATE)] == ["= $ 150", "= 15 %", "= $ 5.000"]
    assert not _save_enabled(user)
    titles = [
        e.text
        for e in user.current_layout.descendants()
        if isinstance(e, ui.label)
        and e.text
        in (messages.VARIABLES_TITLE, messages.PRINTERS_TITLE, messages.FILAMENTS_TITLE, messages.SUPPLIES_TITLE)
    ]
    assert titles == [
        messages.VARIABLES_TITLE,
        messages.PRINTERS_TITLE,
        messages.FILAMENTS_TITLE,
        messages.SUPPLIES_TITLE,
    ]


async def test_header_link_on_other_pages(user: User, ana):  # AC-CAT-37 (header)
    await log_in(user, "ana", ANA_PASSWORD)
    await user.should_see(kind=ui.link, content=messages.CATALOGS_AND_VARIABLES)
    user.find(kind=ui.link, content=messages.CATALOGS_AND_VARIABLES).click()
    await user.should_see(messages.VARIABLES_HINT, retries=RETRIES)


async def test_save_follows_changes(user: User, ana, stored):  # AC-CAT-41
    await _open(user)
    _type(user, MARGIN, "20")
    assert _save_enabled(user)
    assert _helper(user, MARGIN) == "= 20 %"
    _type(user, MARGIN, "15")
    assert not _save_enabled(user)


async def test_save_writes_and_disables_again(user: User, db, ana, stored):  # AC-CAT-41
    printer = printer_service.create_printer(
        db, PrinterCreate(name="A1", power_watts=150, spare_parts_cost=500000, useful_life_hours=5000)
    )
    filament = filament_service.create_filament(
        db, FilamentCreate(brand="Grilon3", material="PLA", color="Negro", price_per_kg=20000)
    )
    job = job_service.create_job(
        db,
        PrintJobCreate(
            part_name="Engranaje",
            printer_id=printer.id,
            filaments=[{"filament_id": filament.id, "grams_used": 27.19}],
            print_time_minutes=56,
            status="OK",
        ),
    )
    before = tuple(getattr(job, f) for f in JOB_COSTS)
    await _open(user)
    _type(user, MARGIN, "20")
    user.find(marker="variables-save").click()
    await user.should_see(messages.VARIABLES_SAVED, retries=RETRIES)
    row = _row(db)
    assert (row.kwh_cost, row.error_margin_percent, row.labour_rate_per_hour) == (150, 20, 5000)
    assert row.updated_at != OLD
    assert not _save_enabled(user)
    db.expire_all()
    assert tuple(getattr(job_service.get_job(db, job.id), f) for f in JOB_COSTS) == before
    _type(user, MARGIN, "15")  # the saved text is the new loaded text
    assert _save_enabled(user)
    _type(user, MARGIN, "20")
    assert not _save_enabled(user)


async def test_sends_only_changed_fields(user: User, ana, stored, monkeypatch):
    sent = []
    real = variables_section._save
    monkeypatch.setattr(variables_section, "_save", lambda payload: sent.append(payload) or real(payload))
    await _open(user)
    _type(user, RATE, "6.000")
    user.find(marker="variables-save").click()
    await user.should_see(messages.VARIABLES_SAVED, retries=RETRIES)
    assert [p.model_dump(exclude_unset=True) for p in sent] == [{RATE: 6000}]


@pytest.mark.parametrize(
    ("field", "text", "message"),
    [
        (MARGIN, "101", messages.AT_MOST.format(le=100)),
        (KWH, "", messages.REQUIRED),
        (KWH, "10.001", messages.AT_MOST.format(le="$ 10.000")),
        (RATE, "-1", messages.NOT_NEGATIVE),
    ],
)
async def test_errors_save_nothing(user: User, db, ana, stored, field, text, message):  # AC-CAT-41
    await _open(user)
    _type(user, field, text)
    user.find(marker="variables-save").click()
    await _until(lambda: _input(user, field).error)
    assert _input(user, field).error == message
    row = _row(db)
    assert (row.kwh_cost, row.error_margin_percent, row.labour_rate_per_hour) == (150, 15, 5000)
    assert row.updated_at == OLD
    assert _save_enabled(user)  # re-synced after the guarded call (D20)
    _type(user, field, "1")
    assert _input(user, field).error is None


async def test_comma_margin_uses_the_parse_int_message(user: User, ana, stored):  # AC-CAT-41
    with pytest.raises(NumberParseError) as exc:
        parse_int("12,5")
    await _open(user)
    _type(user, MARGIN, "12,5")
    user.find(marker="variables-save").click()
    await _until(lambda: _input(user, MARGIN).error)
    assert _input(user, MARGIN).error == exc.value.message


async def test_every_error_at_once(user: User, db, ana, stored):
    await _open(user)
    _type(user, KWH, "")
    _type(user, MARGIN, "101")
    _type(user, RATE, "abc")
    user.find(marker="variables-save").click()
    await _until(lambda: _input(user, RATE).error)
    assert [_input(user, f).error for f in (KWH, MARGIN, RATE)] == [
        messages.REQUIRED,
        messages.AT_MOST.format(le=100),
        messages.INVALID_NUMBER,
    ]


async def test_expired_session_redirects_and_writes_nothing(user: User, db, ana, stored, monkeypatch):
    # AC-CAT-42 (UI part)
    await _open(user)
    _type(user, MARGIN, "20")
    later = clock.now() + timedelta(days=2)
    monkeypatch.setattr(clock, "now", lambda: later)
    user.find(marker="variables-save").click()
    await user.should_see(messages.LOGIN_BUTTON, retries=RETRIES)
    row = _row(db)
    assert row.error_margin_percent == 15 and row.updated_at == OLD


async def test_save_disabled_while_in_flight(user: User, db, ana, stored, monkeypatch):
    started, release = threading.Event(), threading.Event()
    calls = []
    real = variables_section._save

    def slow(payload):
        calls.append(payload)
        started.set()
        release.wait(5)
        return real(payload)

    monkeypatch.setattr(variables_section, "_save", slow)
    await _open(user)
    _type(user, MARGIN, "20")
    user.find(marker="variables-save").click()
    await _until(started.is_set)
    assert not _save_enabled(user)
    user.find(marker="variables-save").click()  # a second click does nothing
    _type(user, KWH, "200")
    assert not _save_enabled(user)
    release.set()
    await user.should_see(messages.VARIABLES_SAVED, retries=RETRIES)
    assert len(calls) == 1
    await _until(lambda: _save_enabled(user))  # the kWh text still differs from the saved texts


async def test_unexpected_error_keeps_text_and_button(user: User, ana, stored, monkeypatch, caplog):
    def boom(payload):
        raise RuntimeError("disk on fire")

    monkeypatch.setattr(variables_section, "_save", boom)
    await _open(user)
    _type(user, MARGIN, "20")
    user.find(marker="variables-save").click()
    await user.should_see(messages.UNEXPECTED_ERROR, retries=RETRIES)
    assert _input(user, MARGIN).value == "20" and _save_enabled(user)
    caplog.clear()  # the `user` fixture fails on unexpected ERROR logs


async def test_percent_helper():
    assert [percent_helper(t) for t in ("15", "1.000", "", "abc", "-1", "12,5")] == [
        "= 15 %",
        "= 1.000 %",
        "",
        "",
        "",
        "",
    ]
