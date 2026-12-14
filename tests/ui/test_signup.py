"""**Crear usuario** on `/login` and the public `/signup` page under the `User` fixture (D25).

AC-USR-15 to 22 (UI part); the form checks and the service race are in
`tests/unit/test_signup.py`.
"""

import asyncio
import logging

import pytest
from nicegui import app as nicegui_app
from nicegui import storage
from nicegui.testing import User
from sqlalchemy import select

from printlog import config
from printlog.models import User as UserRow
from printlog.services import auth, user as user_service
from printlog.ui import messages, signup
from tests.helpers import ANA_PASSWORD, assert_no_markers, log_in

pytestmark = pytest.mark.asyncio

RETRIES = 50  # argon2 runs in a thread; give it time without sleeping on purpose
PASSWORD = "clave-de-10"  # 11 characters
SHORT = "123456789"  # 9 characters


def _stored(user: User) -> dict:
    storage.request_contextvar.set(user.client.request)
    return dict(nicegui_app.storage.user)


def _el(user: User, marker: str):
    (element,) = user.find(marker=marker).elements
    return element


def _usernames(db) -> list[str]:
    db.expire_all()
    return list(db.scalars(select(UserRow.username).order_by(UserRow.id)))


async def _wait_for(condition) -> None:
    for _ in range(RETRIES):
        if condition():
            return
        await asyncio.sleep(0.05)
    raise AssertionError("condition not met")


def _fill(user: User, username: str, password: str, repeat: str | None = None) -> None:
    _el(user, "signup-username").value = username
    _el(user, "signup-password").value = password
    _el(user, "signup-repeat").value = password if repeat is None else repeat


def _submit(user: User, username: str, password: str, repeat: str | None = None) -> None:
    _fill(user, username, password, repeat)
    user.find(marker="signup-button").click()


async def _open(user: User) -> None:
    await user.open(signup.SIGNUP_PATH)
    await user.should_see(marker="signup-button")


@pytest.fixture
def signup_off(monkeypatch):
    monkeypatch.setenv("ALLOW_SIGNUP", "false")
    config.get_settings.cache_clear()


# --- ALLOW_SIGNUP=true (the default) ---


async def test_login_links_to_signup(user: User):
    # AC-USR-15
    await user.open("/login")
    (link,) = user.find(marker="login-signup-link").elements
    assert link.text == messages.SIGNUP_LINK
    assert link.props["href"] == signup.SIGNUP_PATH
    user.find(marker="login-signup-link").click()
    await user.should_see(marker="signup-button")


async def test_signup_page_content(user: User):
    # AC-USR-15
    await _open(user)
    await user.should_see(messages.SIGNUP_TITLE)
    for marker, label in (
        ("signup-username", messages.LOGIN_USERNAME),
        ("signup-password", messages.LOGIN_PASSWORD),
        ("signup-repeat", messages.SIGNUP_REPEAT_PASSWORD),
    ):
        element = _el(user, marker)
        assert element.props["label"] == label
    assert _el(user, "signup-password").props["type"] == "password"
    assert _el(user, "signup-repeat").props["type"] == "password"
    assert _el(user, "signup-button").text == messages.SIGNUP_BUTTON
    link = _el(user, "signup-login-link")
    assert (link.text, link.props["href"]) == (messages.SIGNUP_LOGIN_LINK, "/login")


async def test_logged_in_user_is_redirected_home(user: User, ana):
    # AC-USR-15
    await log_in(user, "ana", ANA_PASSWORD)
    await user.open(signup.SIGNUP_PATH)
    await user.should_see(messages.NAV_LOGOUT)
    await user.should_not_see(marker="signup-button")


async def test_valid_signup_creates_and_logs_in(user: User, db):
    # AC-USR-16
    await _open(user)
    _submit(user, "Ana.Perez", "0123456789")
    await user.should_see(messages.NAV_LOGOUT, retries=RETRIES)
    assert messages.USER_CREATED in user.notify.messages
    assert _usernames(db) == ["ana.perez"]
    created = user_service.get_by_username(db, "ana.perez")
    assert auth.authenticate(db, "ana.perez", "0123456789") is not None
    stored = _stored(user)
    assert set(stored) == {"user_id", "token_version", "login_at"}
    assert (stored["user_id"], stored["token_version"]) == (created.id, 0)


async def test_enter_submits(user: User, db):
    await _open(user)
    _fill(user, "ana.perez", PASSWORD)
    user.find(marker="signup-repeat").trigger("keydown.enter")
    await user.should_see(messages.NAV_LOGOUT, retries=RETRIES)
    assert _usernames(db) == ["ana.perez"]


@pytest.mark.parametrize("username", ["ab", "ana perez", "a" * 51, ""])
async def test_invalid_username(user: User, db, username):
    # AC-USR-17
    await _open(user)
    _submit(user, username, PASSWORD)
    await _wait_for(lambda: _el(user, "signup-username").error == messages.INVALID_USERNAME)
    assert _usernames(db) == []


@pytest.mark.parametrize("username", ["ana.perez", "ANA.PEREZ", " Ana.Perez "])
async def test_taken_username(user: User, db, username):
    # AC-USR-18
    user_service.create_user(db, "ana.perez", ANA_PASSWORD)
    await _open(user)
    _submit(user, username, PASSWORD)
    await _wait_for(lambda: _el(user, "signup-username").error == messages.USERNAME_TAKEN)
    assert _usernames(db) == ["ana.perez"]
    assert _stored(user) == {}
    assert messages.UNEXPECTED_ERROR not in user.notify.messages


async def test_taken_username_under_a_race(user: User, db, monkeypatch):
    # AC-USR-18: the unique constraint is mapped to the same message
    user_service.create_user(db, "ana.perez", ANA_PASSWORD)
    await _open(user)
    monkeypatch.setattr(user_service, "get_by_username", lambda *_: None)
    _submit(user, "ana.perez", PASSWORD)
    await _wait_for(lambda: _el(user, "signup-username").error == messages.USERNAME_TAKEN)
    assert _usernames(db) == ["ana.perez"]
    assert messages.UNEXPECTED_ERROR not in user.notify.messages


async def test_short_password(user: User, db):
    # AC-USR-19
    await _open(user)
    _submit(user, "ana.perez", SHORT)
    await _wait_for(lambda: _el(user, "signup-password").error == messages.PASSWORD_TOO_SHORT)
    assert _usernames(db) == []


@pytest.mark.parametrize("repeat", ["otra-clave-10", PASSWORD + " "])
async def test_passwords_differ(user: User, db, repeat):
    # AC-USR-19
    await _open(user)
    _submit(user, "ana.perez", PASSWORD, repeat)
    await _wait_for(lambda: _el(user, "signup-repeat").error == messages.PASSWORDS_DIFFER)
    assert _usernames(db) == []


async def test_spaces_password_is_kept(user: User, db):
    # AC-USR-19: never trimmed, as in the CLI
    await _open(user)
    _submit(user, "ana.perez", " " * 10)
    await user.should_see(messages.NAV_LOGOUT, retries=RETRIES)
    assert auth.authenticate(db, "ana.perez", " " * 10) is not None


async def test_double_click_creates_one_user(user: User, db, monkeypatch):
    # AC-USR-20
    calls = []
    real = signup.create_user_session

    def counting(*args):
        calls.append(args)
        return real(*args)

    monkeypatch.setattr(signup, "create_user_session", counting)
    await _open(user)
    _fill(user, "ana.perez", PASSWORD)
    button = user.find(marker="signup-button")
    button.click()
    button.click()
    await user.should_see(messages.NAV_LOGOUT, retries=RETRIES)
    await asyncio.sleep(0.2)
    assert len(calls) == 1
    assert _usernames(db) == ["ana.perez"]
    assert user.notify.messages.count(messages.USER_CREATED) == 1


async def test_creation_runs_off_the_loop(user: User, db, monkeypatch):
    # AC-USR-20
    offloaded = []
    real = signup.run.io_bound

    async def recording(func, *args, **kwargs):
        offloaded.append(func)
        return await real(func, *args, **kwargs)

    monkeypatch.setattr(signup.run, "io_bound", recording)
    await _open(user)
    _submit(user, "ana.perez", PASSWORD)
    await user.should_see(messages.NAV_LOGOUT, retries=RETRIES)
    assert offloaded == [signup.create_user_session]


async def test_logs_carry_no_username_or_password(user: User, db, caplog):
    # AC-USR-21
    caplog.set_level(logging.DEBUG)
    user_service.create_user(db, "qx7taken", ANA_PASSWORD)
    await _open(user)
    _submit(user, "qx7taken", "Zq9-first-pass")
    await _wait_for(lambda: _el(user, "signup-username").error == messages.USERNAME_TAKEN)
    _submit(user, "qx7newbie", "Zq9-new-pass-W0rd")
    await user.should_see(messages.NAV_LOGOUT, retries=RETRIES)
    created = user_service.get_by_username(db, "qx7newbie")
    texts = [r.getMessage() for r in caplog.records]
    assert texts.count(f"Created user {created.id} via sign-up") == 1
    assert_no_markers(caplog, ["qx7taken", "qx7newbie", "Zq9-first-pass", "Zq9-new-pass-W0rd"])


async def test_unexpected_error_notifies(user: User, db, monkeypatch, caplog):
    # AC-USR-21: an unexpected failure logs no traceback (it could carry SQL parameters)
    def failing(*_):
        raise RuntimeError("qx7secret")

    monkeypatch.setattr(signup, "create_user_session", failing)
    await _open(user)
    _submit(user, "ana.perez", PASSWORD)
    await _wait_for(lambda: messages.UNEXPECTED_ERROR in user.notify.messages)
    assert_no_markers(caplog, ["qx7secret", "ana.perez", PASSWORD])
    errors = [r for r in caplog.records if r.levelname == "ERROR"]
    assert [r.getMessage() for r in errors] == ["Sign-up failed: RuntimeError"]
    assert not any(r.exc_info for r in errors)
    caplog.clear()  # the `user` fixture fails on unexpected ERROR logs


# --- ALLOW_SIGNUP=false ---


async def test_signup_off_hides_the_link(user: User, signup_off):
    # AC-USR-22
    await user.open("/login")
    await user.should_see(messages.LOGIN_BUTTON)
    await user.should_not_see(marker="login-signup-link")


async def test_signup_off_redirects_to_login(user: User, signup_off):
    # AC-USR-22
    await user.open(signup.SIGNUP_PATH)
    await user.should_see(messages.LOGIN_BUTTON)
    await user.should_not_see(marker="signup-button")


async def test_stale_page_creates_nothing(user: User, db, monkeypatch):
    # AC-USR-22: the handler re-reads the setting
    await _open(user)
    monkeypatch.setenv("ALLOW_SIGNUP", "false")
    config.get_settings.cache_clear()
    _submit(user, "ana.perez", PASSWORD)
    await user.should_see(messages.LOGIN_BUTTON, retries=RETRIES)
    await asyncio.sleep(0.2)
    assert _usernames(db) == []
    assert _stored(user) == {}
