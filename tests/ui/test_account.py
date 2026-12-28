"""The `/account` page under the `User` fixture (D25).

AC-USR-01 to 13 (UI part); the service part is in `tests/unit/test_user_account.py`.
"""

import asyncio
import logging
from datetime import timedelta

import pytest
from nicegui import app as nicegui_app
from nicegui import storage
from nicegui.testing import User
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from printlog.models import User as UserRow
from printlog.services import auth, clock, user as user_service
from printlog.ui import account, auth_guard, messages
from tests.helpers import ANA_PASSWORD, assert_no_markers, log_in

pytestmark = pytest.mark.asyncio

RETRIES = 50  # argon2 runs in a thread; give it time without sleeping on purpose
NEW_PASSWORD = "nueva-clave-de-ana"


def _stored(user: User) -> dict:
    storage.request_contextvar.set(user.client.request)
    return dict(nicegui_app.storage.user)


def _el(user: User, marker: str):
    (element,) = user.find(marker=marker).elements
    return element


def _row(db, user_id: int) -> UserRow:
    db.expire_all()
    return db.get(UserRow, user_id)


async def _open(user: User) -> None:
    await log_in(user, "ana", ANA_PASSWORD)
    await user.open(account.ACCOUNT_PATH)
    await user.should_see(messages.CHANGE_PASSWORD)


async def _wait_for(user: User, condition) -> None:
    for _ in range(RETRIES):
        if condition():
            return
        await asyncio.sleep(0.05)
    raise AssertionError("condition not met")


async def _notified(user: User, text: str) -> None:
    await _wait_for(user, lambda: text in user.notify.messages)


def _rename(user: User, text: str) -> None:
    _el(user, "account-username").value = text
    user.find(marker="account-save-username").click()


def _fill_passwords(user: User, current: str, new: str, repeat: str) -> None:
    _el(user, "account-current-password").value = current
    _el(user, "account-new-password").value = new
    _el(user, "account-repeat-password").value = repeat


def _change(user: User, current: str, new: str, repeat: str | None = None) -> None:
    _fill_passwords(user, current, new, new if repeat is None else repeat)
    user.find(marker="account-change-password").click()


async def test_header_links_to_account(user: User, ana):
    # AC-USR-01 (the header order itself is AC-CALC-11, tests/ui/test_calculator.py)
    await log_in(user, "ana", ANA_PASSWORD)
    user.find(messages.NAV_ACCOUNT).click()
    await user.should_see(messages.CHANGE_PASSWORD, retries=RETRIES)


async def test_account_without_session_goes_to_login(user: User):
    # AC-USR-01
    await user.open(account.ACCOUNT_PATH)
    await user.should_see(messages.LOGIN_BUTTON, retries=RETRIES)
    await user.should_not_see(messages.CHANGE_PASSWORD)


async def test_page_shows_username_and_both_forms(user: User, ana):
    # AC-USR-02
    await _open(user)
    await user.should_see(messages.ACCOUNT_CURRENT_USER.format(username="ana"))
    assert _el(user, "account-username").value == "ana"
    for text in (
        messages.NAV_ACCOUNT,
        messages.ACCOUNT_USERNAME_SECTION,
        messages.ACCOUNT_USERNAME,
        messages.SAVE_USERNAME,
        messages.ACCOUNT_PASSWORD_SECTION,
        messages.CURRENT_PASSWORD,
        messages.NEW_PASSWORD,
        messages.REPEAT_PASSWORD,
        messages.CHANGE_PASSWORD,
    ):
        await user.should_see(text)


async def test_rename(user: User, db, ana):
    # AC-USR-03
    await _open(user)
    _rename(user, "Ana.Perez2")
    await _notified(user, messages.USERNAME_SAVED)
    await user.should_see(messages.ACCOUNT_CURRENT_USER.format(username="ana.perez2"))
    assert _el(user, "account-username").value == "ana.perez2"
    assert _row(db, ana.id).username == "ana.perez2"
    # Still logged in: the next page load is not sent to `/login`.
    await user.open("/")
    await user.should_see(messages.NAV_LOGOUT)
    assert auth.authenticate(db, "ana.perez2", ANA_PASSWORD) is not None
    assert auth.authenticate(db, "ana", ANA_PASSWORD) is None


@pytest.mark.parametrize("text", ["ab", "ana perez", "a" * 51])
async def test_invalid_username(user: User, db, ana, text):
    # AC-USR-04
    await _open(user)
    _rename(user, text)
    await _wait_for(user, lambda: _el(user, "account-username").error == messages.INVALID_USERNAME)
    assert _row(db, ana.id).username == "ana"
    assert messages.USERNAME_SAVED not in user.notify.messages


@pytest.mark.parametrize("text", ["bob", "BOB"])
async def test_taken_username(user: User, db, ana, text):
    # AC-USR-05
    user_service.create_user(db, "bob", ANA_PASSWORD)
    await _open(user)
    _rename(user, text)
    await _wait_for(user, lambda: _el(user, "account-username").error == messages.USERNAME_TAKEN)
    assert _row(db, ana.id).username == "ana"


async def test_taken_username_under_a_race(user: User, db, ana, monkeypatch):
    # AC-USR-05: the unique constraint is mapped to the same message
    user_service.create_user(db, "bob", ANA_PASSWORD)
    await _open(user)
    monkeypatch.setattr(user_service, "get_by_username", lambda *_: None)
    _rename(user, "bob")
    await _wait_for(user, lambda: _el(user, "account-username").error == messages.USERNAME_TAKEN)
    assert _row(db, ana.id).username == "ana"


@pytest.mark.parametrize("text", ["ana", "ANA", " Ana "])
async def test_same_username_writes_nothing(user: User, db, ana, text, monkeypatch):
    # AC-USR-06
    calls = []
    monkeypatch.setattr(account, "_rename", lambda *args: calls.append(args))
    await _open(user)
    _rename(user, text)
    await asyncio.sleep(0.2)
    assert calls == []
    assert messages.USERNAME_SAVED not in user.notify.messages
    assert _el(user, "account-username").error is None


async def test_change_password(user: User, db, ana):
    # AC-USR-07
    await _open(user)
    other_session = _stored(user)  # what another browser of `ana` would hold
    _change(user, ANA_PASSWORD, NEW_PASSWORD)
    await _notified(user, messages.PASSWORD_CHANGED)
    row = _row(db, ana.id)
    assert row.token_version == 1
    assert auth.authenticate(db, "ana", NEW_PASSWORD) is not None
    for marker in ("account-current-password", "account-new-password", "account-repeat-password"):
        assert _el(user, marker).value == ""
    # This tab keeps its session; the other one is revoked.
    assert _stored(user)["token_version"] == 1
    assert auth_guard.check_session(_stored(user)) is not None
    assert auth_guard.check_session(other_session) is None
    await user.open("/")
    await user.should_see(messages.NAV_LOGOUT)


async def test_change_password_logs_out_another_session(user: User, db, ana):
    # AC-USR-07: another session of the same user goes to `/login` on its next page load
    await _open(user)
    _change(user, ANA_PASSWORD, NEW_PASSWORD)
    await _notified(user, messages.PASSWORD_CHANGED)
    storage.request_contextvar.set(user.client.request)
    nicegui_app.storage.user["token_version"] = 0  # the other session's stored value
    await user.open("/")
    await user.should_see(messages.LOGIN_BUTTON, retries=RETRIES)


async def test_wrong_current_password(user: User, db, ana):
    # AC-USR-08
    await _open(user)
    _change(user, "wrong-password", NEW_PASSWORD)
    current = _el(user, "account-current-password")
    await _wait_for(user, lambda: current.error == messages.WRONG_CURRENT_PASSWORD)
    row = _row(db, ana.id)
    assert row.token_version == 0
    assert auth.authenticate(db, "ana", ANA_PASSWORD) is not None
    assert messages.PASSWORD_CHANGED not in user.notify.messages


@pytest.mark.parametrize(
    "new, repeat, marker, text",
    [
        ("x" * 9, "x" * 9, "account-new-password", messages.PASSWORD_TOO_SHORT),
        (NEW_PASSWORD, NEW_PASSWORD + "x", "account-repeat-password", messages.PASSWORDS_DIFFER),
        (NEW_PASSWORD, NEW_PASSWORD + " ", "account-repeat-password", messages.PASSWORDS_DIFFER),
    ],
    ids=["short", "differ", "not-trimmed"],
)
async def test_new_password_errors(user: User, db, ana, new, repeat, marker, text):
    # AC-USR-09
    await _open(user)
    _change(user, ANA_PASSWORD, new, repeat)
    await _wait_for(user, lambda: _el(user, marker).error == text)
    assert _row(db, ana.id).token_version == 0


async def test_new_password_keeps_spaces(user: User, db, ana):
    # AC-USR-09
    await _open(user)
    _change(user, ANA_PASSWORD, "  " + NEW_PASSWORD)
    await _notified(user, messages.PASSWORD_CHANGED)
    assert auth.authenticate(db, "ana", "  " + NEW_PASSWORD) is not None
    assert auth.authenticate(db, "ana", NEW_PASSWORD) is None


async def test_new_password_equal_to_current(user: User, db, ana):
    # AC-USR-10
    await _open(user)
    _change(user, ANA_PASSWORD, ANA_PASSWORD)
    await _notified(user, messages.PASSWORD_CHANGED)
    assert _row(db, ana.id).token_version == 1


@pytest.mark.parametrize("form", ["username", "password"])
async def test_expired_session_changes_nothing(user: User, db, ana, monkeypatch, form):
    # AC-USR-11
    await _open(user)
    later = clock.now() + timedelta(days=2)
    monkeypatch.setattr(clock, "now", lambda: later)
    if form == "username":
        _rename(user, "ana.perez2")
    else:
        _change(user, ANA_PASSWORD, NEW_PASSWORD)
    await _notified(user, messages.SESSION_EXPIRED)
    await user.should_see(messages.LOGIN_BUTTON, retries=RETRIES)
    row = _row(db, ana.id)
    assert (row.username, row.token_version) == ("ana", 0)


async def test_double_click_renames_once(user: User, db, ana, monkeypatch):
    # AC-USR-12
    calls = []
    real = account._rename

    def counting(*args):
        calls.append(args)
        return real(*args)

    monkeypatch.setattr(account, "_rename", counting)
    await _open(user)
    _el(user, "account-username").value = "ana.perez2"
    button = user.find(marker="account-save-username")
    button.click()
    button.click()
    await _notified(user, messages.USERNAME_SAVED)
    await asyncio.sleep(0.2)
    assert len(calls) == 1
    assert user.notify.messages.count(messages.USERNAME_SAVED) == 1


async def test_double_click_changes_password_once(user: User, db, ana):
    # AC-USR-12: a second change would leave `token_version` at 2
    await _open(user)
    _fill_passwords(user, ANA_PASSWORD, NEW_PASSWORD, NEW_PASSWORD)
    button = user.find(marker="account-change-password")
    button.click()
    button.click()
    await _notified(user, messages.PASSWORD_CHANGED)
    await asyncio.sleep(0.3)
    assert _row(db, ana.id).token_version == 1
    assert user.notify.messages.count(messages.PASSWORD_CHANGED) == 1


async def test_service_calls_run_off_the_loop(user: User, db, ana, monkeypatch):
    # AC-USR-12: argon2 hash / verify and the rename run in `run.io_bound`
    offloaded = []
    real = account.run.io_bound

    async def recording(func, *args, **kwargs):
        offloaded.append(func)
        return await real(func, *args, **kwargs)

    await _open(user)  # after the login, which also uses `run.io_bound`
    monkeypatch.setattr(account.run, "io_bound", recording)
    _rename(user, "ana.perez2")
    await _notified(user, messages.USERNAME_SAVED)
    _change(user, ANA_PASSWORD, NEW_PASSWORD)
    await _notified(user, messages.PASSWORD_CHANGED)
    assert offloaded == [account._rename, account._change_password]


async def test_logs_carry_no_username_or_password(user: User, db, ana, caplog):
    # AC-USR-13
    caplog.set_level(logging.DEBUG)
    await _open(user)
    _change(user, "wrong-password", NEW_PASSWORD)
    current = _el(user, "account-current-password")
    await _wait_for(user, lambda: current.error == messages.WRONG_CURRENT_PASSWORD)
    _change(user, ANA_PASSWORD, NEW_PASSWORD)
    await _notified(user, messages.PASSWORD_CHANGED)
    _rename(user, "zoe.renamed")
    await _notified(user, messages.USERNAME_SAVED)
    texts = [r.getMessage() for r in caplog.records]
    assert f"Renamed user {ana.id}" in texts
    assert f"Changed password of user {ana.id}" in texts
    assert_no_markers(caplog, ["zoe.renamed", ANA_PASSWORD, NEW_PASSWORD, "wrong-password"])



async def test_rename_database_error_logs_no_username(user: User, db, ana, monkeypatch, caplog):
    # #84: a real failing statement with the new username bound; the traceback
    # is logged, but the engine hides the bound value (`hide_parameters=True`).
    marker = "marker.username.84"

    def failing_rename(user_id: int, new_username: str) -> bool:
        with account.db_session() as session:
            session.execute(text("INSERT INTO missing_table (username) VALUES (:u)"), {"u": new_username})
        return True

    monkeypatch.setattr(account, "_rename", failing_rename)
    caplog.set_level(logging.DEBUG)
    await _open(user)
    _rename(user, marker)
    await _notified(user, messages.UNEXPECTED_ERROR)
    (record,) = [r for r in caplog.records if r.levelname == "ERROR"]
    assert isinstance(record.exc_info[1], OperationalError)
    assert_no_markers(caplog, [marker])
    caplog.clear()  # the `user` fixture fails on unexpected ERROR logs
