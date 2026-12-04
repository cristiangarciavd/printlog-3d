"""User and auth services (spec §1.1 *Authentication & Session Model*).

AC-CLI-02, 04, 09 (`token_version`), 12, 13, 15.
"""

from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select

from printlog.models import User
from printlog.services import auth, clock, user as user_service

PASSWORD = "0123456789"


def _count(db) -> int:
    return db.scalar(select(func.count()).select_from(User))


@pytest.mark.parametrize(
    "raw, stored",
    [(" Ana ", "ana"), ("abc", "abc"), ("a" * 50, "a" * 50), ("A.b_c-1", "a.b_c-1")],
)
def test_valid_usernames(db, raw, stored):
    user = user_service.create_user(db, raw, PASSWORD)
    assert user.username == stored


@pytest.mark.parametrize("raw", ["ab", "a b", "ána", "", "   ", "a" * 51, "ana!"])
def test_invalid_usernames(db, raw):
    with pytest.raises(user_service.InvalidUsernameError):
        user_service.create_user(db, raw, PASSWORD)
    assert _count(db) == 0


@pytest.mark.parametrize("password", ["x" * 9, "", "ñ" * 9])
def test_short_passwords(db, password):
    with pytest.raises(user_service.InvalidPasswordError) as info:
        user_service.create_user(db, "ana", password)
    assert password == "" or password not in str(info.value)
    assert _count(db) == 0


@pytest.mark.parametrize("password", ["x" * 10, "ñ" * 10])
def test_ten_characters_accepted(db, password):
    user = user_service.create_user(db, "ana", password)
    assert auth.authenticate(db, "ana", password) is user


def test_password_not_trimmed(db):
    # AC-CLI-13
    user_service.create_user(db, "bob", "  secreto  ")
    assert auth.authenticate(db, "bob", "  secreto  ") is not None
    assert auth.authenticate(db, "bob", "secreto") is None


def test_create_user_stores_a_hash(db, monkeypatch):
    # AC-CLI-15
    monkeypatch.setattr(clock, "now", lambda: datetime(2026, 12, 2, 10, tzinfo=UTC))
    user = user_service.create_user(db, " Ana ", PASSWORD)
    db.expire_all()
    stored = db.get(User, user.id)
    assert stored.username == "ana"
    assert stored.token_version == 0
    assert stored.hashed_password.startswith("$argon2")
    assert PASSWORD not in stored.hashed_password


def test_existing_username_case_insensitive(db):
    # AC-CLI-03 (service part)
    user_service.create_user(db, "ana", PASSWORD)
    with pytest.raises(user_service.UserExistsError) as info:
        user_service.create_user(db, "ANA", PASSWORD)
    assert "ana" not in str(info.value).lower()
    assert _count(db) == 1


def test_set_password(db):
    # AC-CLI-09 (`token_version`), AC-CLI-12
    user = user_service.create_user(db, "ana", "first-password")
    updated = user_service.set_password(db, "ANA", "second-password")
    assert updated.id == user.id and updated.token_version == 1
    assert auth.authenticate(db, "ana", "first-password") is None
    assert auth.authenticate(db, "ana", "second-password") is not None
    user_service.set_password(db, "ana", "third-password")
    assert user.token_version == 2


def test_set_password_rules(db):
    user_service.create_user(db, "ana", PASSWORD)
    with pytest.raises(user_service.UserNotFoundError):
        user_service.set_password(db, "ghost", PASSWORD)
    with pytest.raises(user_service.InvalidUsernameError):
        user_service.set_password(db, "a b", PASSWORD)
    with pytest.raises(user_service.InvalidPasswordError):
        user_service.set_password(db, "ana", "")
    assert db.scalar(select(User.token_version)) == 0


@pytest.mark.parametrize(
    "username, password",
    [("ana", "wrong-password"), ("ghost", PASSWORD), ("a", PASSWORD), ("", "")],
)
def test_authenticate_failures_look_the_same(db, username, password):
    user_service.create_user(db, "ana", PASSWORD)
    assert auth.authenticate(db, username, password) is None


def test_authenticate_is_case_insensitive(db):
    user = user_service.create_user(db, "ana", PASSWORD)
    assert auth.authenticate(db, " ANA ", PASSWORD) is user


@pytest.mark.parametrize("stored_hash", ["not-a-hash", "$argon2id$v=19$m=1,t=1,p=1$x$y", ""])
def test_corrupt_hash_returns_none(db, stored_hash):
    user = user_service.create_user(db, "ana", PASSWORD)
    user.hashed_password = stored_hash
    db.commit()
    assert auth.authenticate(db, "ana", PASSWORD) is None


def test_session_values(db, monkeypatch):
    # AC-CLI-15
    monkeypatch.setattr(clock, "now", lambda: datetime(2026, 12, 2, 10, tzinfo=UTC))
    user = user_service.create_user(db, "ana", PASSWORD)
    values = auth.session_values(user)
    assert set(values) == {"user_id", "token_version", "login_at"}
    assert values["user_id"] == user.id and values["token_version"] == 0
    assert values["login_at"].endswith("Z")
    parsed = datetime.fromisoformat(values["login_at"])
    assert parsed == datetime(2026, 12, 2, 10, tzinfo=UTC)
    assert parsed.utcoffset().total_seconds() == 0
