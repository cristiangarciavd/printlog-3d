"""`/calculator`'s print time as `Horas` + `Minutos` (spec §5 *Print time input*, D33, #160).

AC-CALC-31 to 35, on the F19 preamble's catalog (`tests/ui/test_calculator.py`)
with no stored print-time mode for `ana` (split).
"""

import pytest
from nicegui import app as nicegui_app
from nicegui.testing import User

from printlog.ui import messages
from printlog.ui.calculator import CALCULATOR_PATH
from printlog.ui.print_time import STORAGE_KEY
from tests.ui.test_calculator import _el, _open, _set, _text
from tests.ui.test_calculator import catalog as catalog  # noqa: PLC0414 - the fixture
from tests.ui.test_job_modal import _new as new_job

pytestmark = pytest.mark.asyncio

RETRIES = 50
DASH = messages.NO_VALUE
MAX_H = messages.PRINT_TIME_HOURS_MAX
MAX_M = messages.PRINT_TIME_MINUTES_MAX
HINT = messages.CALC_PRODUCTION_HINT


@pytest.fixture
def split(catalog, ana):
    """No stored mode (the `catalog` fixture stores minutes mode for the pre-D33 cases)."""
    nicegui_app.storage.general[STORAGE_KEY] = {}
    return catalog


def _stored(user_id: int):
    return nicegui_app.storage.general.get(STORAGE_KEY, {}).get(str(user_id))


def _time(user: User, hours: str, minutes: str) -> None:
    _set(user, "calc-time-hours", hours)
    _set(user, "calc-time-minutes", minutes)


def _split(user: User) -> tuple[str, str]:
    return _el(user, "calc-time-hours").value, _el(user, "calc-time-minutes").value


def _errors(user: User) -> tuple[str | None, str | None]:
    return _el(user, "calc-time-hours").error, _el(user, "calc-time-minutes").error


def _enter_e13_without_time(user: User) -> None:
    for marker, value in (
        ("calc-grams-0", "50"), ("calc-price-0", "32.000"), ("calc-power", "120"),
        ("calc-spare-parts", "300.000"), ("calc-useful-life", "5.000"), ("calc-kwh", "460"),
        ("calc-margin", "15"),
    ):
        _set(user, marker, value)


async def test_opens_in_split_mode(user: User, split):  # AC-CALC-31
    await _open(user)
    await user.should_see(messages.PRINT_TIME)
    await user.should_see(messages.PRINT_TIME_MINUTES_ONLY)
    assert _el(user, "calc-time-mode").value is False
    assert _split(user) == ("", "")
    assert not _el(user, "calc-minutes").visible
    assert _text(user, "calc-minutes-helper") == ""
    assert _errors(user) == (None, None)


async def test_split_results(user: User, split):  # AC-CALC-32
    await _open(user)
    for marker, value in (
        ("calc-grams-0", "27,2"), ("calc-price-0", "20.000"), ("calc-power", "150"),
        ("calc-spare-parts", "500.000"), ("calc-useful-life", "5.000"), ("calc-kwh", "150"),
        ("calc-margin", "15"),
    ):
        _set(user, marker, value)
    _time(user, "0", "56")
    assert _text(user, "calc-minutes-helper") == "= 56 min"
    assert _text(user, "calc-total") == "$ 758"
    assert [_text(user, f"calc-tier-{k}-price") for k in (2, 3, 4, 5)] == [
        "$ 1.600", "$ 2.300", "$ 3.100", "$ 3.800"
    ]
    _enter_e13_without_time(user)
    _time(user, "2", "30")
    assert _text(user, "calc-minutes-helper") == "= 2 h 30 min"
    assert _text(user, "calc-total") == "$ 2.172"


async def test_split_errors_live(user: User, split):  # AC-CALC-33
    await _open(user)
    _enter_e13_without_time(user)
    for hours, minutes, expected in (
        ("2", "60", (None, MAX_M)),
        ("337", "30", (MAX_H, None)),
        ("336", "1", (MAX_H, None)),
        ("0", "0", (messages.AT_LEAST.format(ge=1), None)),
        ("1,5", "30", (messages.INVALID_NUMBER, None)),
        ("2", "-1", (None, messages.NOT_NEGATIVE)),
        ("", "", (messages.REQUIRED, None)),
    ):
        _time(user, "2", "30")
        assert _errors(user) == (None, None)
        assert _text(user, "calc-total") == "$ 2.172"
        _time(user, hours, minutes)
        assert _errors(user) == expected, (hours, minutes)
        assert _text(user, "calc-minutes-helper") == ""
        assert _text(user, "calc-total") == DASH
        assert _text(user, "calc-hint") == HINT and _el(user, "calc-hint").visible
    _time(user, "336", "1")
    _set(user, "calc-time-minutes", "")
    assert _errors(user) == (None, None)
    assert _text(user, "calc-minutes-helper") == "= 336 h"


async def test_switching_converts(user: User, split, ana):  # AC-CALC-34
    await _open(user)
    _enter_e13_without_time(user)
    _time(user, "2", "30")
    assert _text(user, "calc-total") == "$ 2.172"
    _set(user, "calc-time-mode", True)
    assert _el(user, "calc-minutes").value == "150"
    assert _text(user, "calc-minutes-helper") == "= 2 h 30 min"
    assert _text(user, "calc-total") == "$ 2.172"
    assert _stored(ana.id) == "minutes"
    _set(user, "calc-minutes", "90")
    _set(user, "calc-time-mode", False)
    assert _split(user) == ("1", "30")
    _set(user, "calc-time-mode", True)
    _set(user, "calc-minutes", "abc")
    _set(user, "calc-time-mode", False)
    assert _el(user, "calc-time-mode").value is True
    assert _el(user, "calc-minutes").visible
    assert _el(user, "calc-minutes").error == messages.INVALID_NUMBER
    assert _stored(ana.id) == "minutes"
    _set(user, "calc-minutes", "30000")
    _set(user, "calc-time-mode", False)
    assert _split(user) == ("500", "0")
    assert _errors(user) == (MAX_H, None)
    assert _text(user, "calc-total") == DASH


async def test_untouched_conversion_shows_no_error(user: User, split):  # §5 *Switching converts*
    await _open(user)
    _set(user, "calc-time-mode", True)
    _set(user, "calc-time-mode", False)
    assert _errors(user) == (None, None)
    assert _el(user, "calc-minutes").error is None


async def test_clear_keeps_the_mode(user: User, split, ana):  # AC-CALC-35
    await _open(user)
    _enter_e13_without_time(user)
    _set(user, "calc-time-mode", True)
    _set(user, "calc-minutes", "150")
    assert _text(user, "calc-total") == "$ 2.172"
    user.find(marker="calc-clear").click()
    assert _el(user, "calc-time-mode").value is True
    assert _el(user, "calc-minutes").value == "" and _el(user, "calc-minutes").error is None
    await user.open(CALCULATOR_PATH)
    await user.should_see(messages.CALC_HINT, retries=RETRIES)
    assert _el(user, "calc-time-mode").value is True
    _set(user, "calc-time-mode", False)
    _enter_e13_without_time(user)
    _time(user, "2", "30")
    user.find(marker="calc-clear").click()
    assert _el(user, "calc-time-mode").value is False
    assert _split(user) == ("", "") and _errors(user) == (None, None)
    await user.open(CALCULATOR_PATH)
    await user.should_see(messages.CALC_HINT, retries=RETRIES)
    assert _el(user, "calc-time-mode").value is False
    await user.open("/")
    await user.should_see(marker="status-filter")
    await new_job(user)
    assert _el(user, "job-time-mode").value is False
    assert _stored(ana.id) == "split"
