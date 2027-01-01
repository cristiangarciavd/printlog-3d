"""Shared test helpers, imported as `tests.helpers` (spec §7)."""

import logging

import pytest
from nicegui.testing import User

from printlog.database import db_session
from printlog.schemas.cost_variables import CostVariablesUpdate
from printlog.services.variables import CostVariables, get_variables, update_variables
from printlog.ui import messages

ANA_PASSWORD = "secreto-de-ana"


def _record_text(record: logging.LogRecord) -> str:
    parts = [record.getMessage(), repr(record.args)]
    if record.exc_info:
        parts.append(logging.Formatter().formatException(record.exc_info))
    if record.stack_info:
        parts.append(record.stack_info)
    return "\n".join(parts)


def assert_no_markers(caplog: pytest.LogCaptureFixture, markers: list[str]) -> None:
    """Fail if any captured record (message, args, traceback) contains a marker."""
    for record in caplog.records:
        text = _record_text(record)
        found = [marker for marker in markers if marker in text]
        assert not found, f"{record.name} logged {found!r}"


async def log_in(user: User, username: str, password: str) -> None:
    """Fill `/login` and click **Ingresar**; ends on `/` with the header.

    Waits for the home page content, not only the header, so a click right
    after it cannot race the redirect started by `ui.navigate.to` (#113).
    """
    await user.open("/login")
    user.find(messages.LOGIN_USERNAME).type(username)
    user.find(messages.LOGIN_PASSWORD).type(password)
    user.find(messages.LOGIN_BUTTON).click()
    await user.should_see(messages.NAV_LOGOUT, retries=50)
    await user.should_see(messages.NEW_JOB, retries=50)


def set_kwh(value: int) -> None:
    """Set the kWh variable (D30) and commit, in its own session.

    `DEFAULT_KWH_COST` only seeds the variable, so a test that drives a job's
    kWh sets the variable instead (acceptance-cases.md, *Cost inputs after
    D29 / D30*).
    """
    with db_session() as db:
        update_variables(db, CostVariablesUpdate(kwh_cost=value))


def set_margin(value: int) -> None:
    """Set the error margin variable (D30) and commit, in its own session.

    The `db` fixture sets it to `0` (the acceptance-case default); the
    official example (§4.3, E10) uses the seeded `15`.
    """
    with db_session() as db:
        update_variables(db, CostVariablesUpdate(error_margin_percent=value))


def current_variables() -> CostVariables:
    """The stored `cost_variables` row, read in its own session."""
    with db_session() as db:
        return get_variables(db)


def set_print_time_mode(user_id: int, mode: str) -> None:
    """Store a user's print-time mode (D33: `"split"` or `"minutes"`) in `app.storage.general`.

    Tests written before D33 type `Tiempo de impresión (min)`: they store
    `"minutes"` for their user before opening the modal or `/calculator`.
    """
    from printlog.ui import print_time

    print_time.save_mode(user_id, mode)
