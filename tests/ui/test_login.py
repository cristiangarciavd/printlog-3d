"""Login, logout and the session check under the `User` fixture (spec §7 UI tests).

UI tests (1), (2), (2b): AC-UIT-02, 03, 07, 09; AC-AUTH-01 to 04, 07, 09 (logic),
10, 11, 14, 15, 17.
"""

from datetime import datetime, timedelta

import pytest
from nicegui import app as nicegui_app
from nicegui import storage, ui
from nicegui.testing import User

from printlog.services import clock, user as user_service
from printlog.ui import auth_guard, layout, messages
from tests.helpers import ANA_PASSWORD, log_in

pytestmark = pytest.mark.asyncio

RETRIES = 50  # argon2 runs in a thread; give it time without sleeping on purpose


def _stored(user: User) -> dict:
    """`app.storage.user` of the simulated browser's session."""
    storage.request_contextvar.set(user.client.request)
    return dict(nicegui_app.storage.user)


async def _should_be_on_login(user: User) -> None:
    await user.should_see(messages.LOGIN_BUTTON, retries=RETRIES)
    await user.should_not_see(messages.NAV_LOGOUT)


async def test_root_without_session_ends_on_login(user: User):
    # UI test (1), AC-UIT-02 (and AC-UIT-07 with the `client` middleware test)
    await user.open("/")
    await _should_be_on_login(user)
    await user.should_see(messages.LOGIN_TITLE)
    await user.should_see(messages.LOGIN_USERNAME)
    await user.should_see(messages.LOGIN_PASSWORD)


async def test_login_ends_on_root_with_header(user: User, ana):
    # UI test (2), AC-UIT-03, AC-AUTH-01
    await log_in(user, "ana", ANA_PASSWORD)
    # The header in the D32 order (AC-CALC-11)
    links = [e.text for e in user.current_layout.descendants() if isinstance(e, ui.link)]
    assert links == [
        messages.NAV_JOBS,
        messages.NAV_CALCULATOR,
        messages.CATALOGS_AND_VARIABLES,
        messages.NAV_ACCOUNT,
    ]
    await user.should_see(messages.NAV_LOGOUT)
    stored = _stored(user)
    assert set(stored) == {"user_id", "token_version", "login_at"}
    assert stored["user_id"] == ana.id and stored["token_version"] == 0
    assert stored["login_at"].endswith("Z")
    datetime.fromisoformat(stored["login_at"])


async def test_enter_submits(user: User, ana):
    await user.open("/login")
    user.find(messages.LOGIN_USERNAME).type("ana")
    user.find(messages.LOGIN_PASSWORD).type(ANA_PASSWORD).trigger("keydown.enter")
    await user.should_see(messages.NAV_LOGOUT, retries=RETRIES)


@pytest.mark.parametrize("username", ["Ana", " ana "])
async def test_username_is_trimmed_and_case_insensitive(user: User, ana, username):
    # AC-AUTH-03
    await log_in(user, username, ANA_PASSWORD)


@pytest.mark.parametrize(
    "username, password",
    [
        ("ana", "wrong-password"),
        ("nobody", ANA_PASSWORD),
        ("a", ANA_PASSWORD),
        ("", ANA_PASSWORD),
        ("ana", ""),
    ],
    ids=["wrong-password", "unknown-user", "invalid-username", "empty-username", "empty-password"],
)
async def test_failed_login_shows_generic_error(user: User, ana, username, password):
    # AC-AUTH-02, AC-AUTH-04
    await user.open("/login")
    user.find(messages.LOGIN_USERNAME).type(username)
    user.find(messages.LOGIN_PASSWORD).type(password)
    user.find(messages.LOGIN_BUTTON).click()
    await user.should_see(messages.LOGIN_FAILED, retries=RETRIES)
    await user.should_not_see(messages.NAV_LOGOUT)
    assert _stored(user) == {}


async def test_password_is_never_trimmed(user: User, db):
    # AC-AUTH-17
    user_service.create_user(db, "bob", "  secreto  ")
    await user.open("/login")
    user.find(messages.LOGIN_USERNAME).type("bob")
    user.find(messages.LOGIN_PASSWORD).type("secreto")
    user.find(messages.LOGIN_BUTTON).click()
    await user.should_see(messages.LOGIN_FAILED, retries=RETRIES)

    await log_in(user, "bob", "  secreto  ")


async def test_login_with_valid_session_goes_to_root(user: User, ana):
    # AC-AUTH-07
    await log_in(user, "ana", ANA_PASSWORD)
    await user.open("/login")
    await user.should_see(messages.NAV_LOGOUT)
    await user.should_not_see(messages.LOGIN_BUTTON)


async def test_login_with_expired_session_shows_form(user: User, ana, monkeypatch):
    # AC-AUTH-15: valid by `token_version`, but expired; no loop.
    await log_in(user, "ana", ANA_PASSWORD)
    later = clock.now() + timedelta(days=2)
    monkeypatch.setattr(clock, "now", lambda: later)
    await user.open("/login")
    await _should_be_on_login(user)


async def test_logout_clears_storage(user: User, ana):
    # AC-AUTH-11
    await log_in(user, "ana", ANA_PASSWORD)
    user.find(messages.NAV_LOGOUT).click()
    await _should_be_on_login(user)
    assert _stored(user) == {}
    await user.open("/")
    await _should_be_on_login(user)


async def test_set_password_revokes_session(user: User, db, ana):
    # UI test (2b)(a), AC-UIT-09, AC-AUTH-14
    await log_in(user, "ana", ANA_PASSWORD)
    user_service.set_password(db, "ana", "another-password")
    await user.open("/")
    await _should_be_on_login(user)
    assert _stored(user) == {}


async def test_expired_session_redirects(user: User, ana, monkeypatch, settings):
    # UI test (2b)(b), AC-UIT-09, AC-AUTH-08
    await log_in(user, "ana", ANA_PASSWORD)
    login_at = datetime.fromisoformat(_stored(user)["login_at"])
    expiry = login_at + timedelta(minutes=settings.session_expire_minutes)
    monkeypatch.setattr(clock, "now", lambda: expiry)
    await user.open("/")
    await _should_be_on_login(user)
    assert _stored(user) == {}


async def test_deleted_user_redirects(user: User, db, ana):
    # AC-AUTH-10
    await log_in(user, "ana", ANA_PASSWORD)
    db.delete(ana)
    db.commit()
    await user.open("/")
    await _should_be_on_login(user)


def _guarded_page(calls: list) -> None:
    @auth_guard.require_user
    async def save(value: int, *, key: str) -> None:
        calls.append((value, key))
        ui.notify("Guardado")

    @ui.page("/test-guarded")
    def page() -> None:
        layout.header()
        ui.button("Guardar", on_click=lambda: save(1, key="k"))


async def test_require_user_runs_handler_with_valid_session(user: User, ana):
    calls: list = []
    _guarded_page(calls)
    await log_in(user, "ana", ANA_PASSWORD)
    await user.open("/test-guarded")
    user.find("Guardar").click()
    await user.should_see("Guardado", retries=RETRIES)
    assert calls == [(1, "k")]


@pytest.mark.parametrize("invalidate", ["token_version", "deleted", "expired"])
async def test_require_user_blocks_invalid_session(user: User, db, ana, monkeypatch, invalidate):
    # AC-AUTH-09 logic (no mutating handler exists yet)
    calls: list = []
    _guarded_page(calls)
    await log_in(user, "ana", ANA_PASSWORD)
    await user.open("/test-guarded")
    if invalidate == "token_version":
        user_service.set_password(db, "ana", "another-password")
    elif invalidate == "deleted":
        db.delete(ana)
        db.commit()
    else:
        later = clock.now() + timedelta(days=2)
        monkeypatch.setattr(clock, "now", lambda: later)
    user.find("Guardar").click()
    await user.should_see(messages.SESSION_EXPIRED, retries=RETRIES)
    await _should_be_on_login(user)
    assert calls == []
    assert "Guardado" not in user.notify.messages
