"""The per-request session check (spec §1.1; AC-AUTH-08, 10, 12, 14)."""

from datetime import UTC, datetime, timedelta

import pytest

from printlog import config
from printlog.services import auth, clock, user as user_service
from printlog.ui import auth_guard

T = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
PASSWORD = "0123456789"


def test_is_session_expired_boundary():
    # AC-AUTH-12
    assert auth_guard.is_session_expired(T, T + timedelta(minutes=60), 60) is True
    assert auth_guard.is_session_expired(T, T + timedelta(minutes=59, seconds=59), 60) is False


@pytest.fixture
def frozen_now(monkeypatch):
    now = {"value": T}
    monkeypatch.setattr(clock, "now", lambda: now["value"])
    return now


@pytest.fixture
def stored(db, frozen_now):
    """Valid session values for `ana`, as `/login` stores them."""
    ana = user_service.create_user(db, "ana", PASSWORD)
    return dict(auth.session_values(ana))


def test_valid_session_returns_the_user(stored):
    user = auth_guard.check_session(stored)
    assert user is not None and user.username == "ana"


def _without(key):
    return lambda values: {k: v for k, v in values.items() if k != key}


def _with(key, value):
    return lambda values: {**values, key: value}


@pytest.mark.parametrize(
    "change",
    [
        lambda values: {},
        lambda values: {"stub_middleware_counter": 3},  # the M1.1c stub's storage
        _without("user_id"),
        _without("token_version"),
        _without("login_at"),
        _with("user_id", "1"),
        _with("user_id", True),
        _with("user_id", 1.0),
        _with("token_version", "0"),
        _with("login_at", "not a date"),
        _with("login_at", "2026-12-03T12:00:00"),  # no `Z`
        _with("login_at", "2026-12-03T12:00:00+00:00"),  # offset, not `Z`
        _with("login_at", 12345),
    ],
)
def test_malformed_storage_fails_without_raising(stored, change):
    assert auth_guard.check_session(change(stored)) is None


def test_unhashable_or_odd_storage_never_raises():
    assert auth_guard.check_session({"user_id": [1], "token_version": {}, "login_at": []}) is None


def test_deleted_user_fails(db, stored):
    # AC-AUTH-10
    db.delete(user_service.get_by_username(db, "ana"))
    db.commit()
    assert auth_guard.check_session(stored) is None


def test_token_version_mismatch_fails(db, stored):
    # AC-AUTH-14
    user_service.set_password(db, "ana", "another-password")
    assert auth_guard.check_session(stored) is None


def test_absolute_expiry_uses_current_settings(monkeypatch, stored, frozen_now):
    # AC-AUTH-08: 25 h after login with the default 1440 minutes.
    frozen_now["value"] = T + timedelta(hours=23, minutes=59)
    assert auth_guard.check_session(stored) is not None
    frozen_now["value"] = T + timedelta(hours=25)
    assert auth_guard.check_session(stored) is None

    # Read from the current settings on every check.
    monkeypatch.setenv("SESSION_EXPIRE_MINUTES", "1")
    config.get_settings.cache_clear()
    frozen_now["value"] = T + timedelta(seconds=59)
    assert auth_guard.check_session(stored) is not None
    frozen_now["value"] = T + timedelta(minutes=1)
    assert auth_guard.check_session(stored) is None


def test_require_user_keeps_the_handler_name():
    async def save_job() -> None: ...

    assert auth_guard.require_user(save_job).__name__ == "save_job"


def test_public_prefixes():
    assert auth_guard.PUBLIC_PREFIXES == ("/login", "/signup", "/api/", "/favicon.ico", "/_nicegui")
