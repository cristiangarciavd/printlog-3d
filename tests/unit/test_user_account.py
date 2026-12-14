"""`rename_user()` and `change_password()` (D25, spec §1.1).

AC-USR-03 to 06, 07 to 10 (service part), 13, 14.
"""

import logging

import pytest

from printlog.services import auth, user as user_service
from printlog.ui import messages
from printlog.ui.account import password_form_errors
from tests.helpers import assert_no_markers

PASSWORD = "0123456789"
NEW_PASSWORD = "nueva-clave-segura"


@pytest.fixture
def ana(db):
    return user_service.create_user(db, "ana.perez", PASSWORD)


def test_rename_normalizes_and_keeps_id(db, ana):
    # AC-USR-03
    assert user_service.rename_user(db, ana.id, " Ana.Perez2 ") is True
    db.refresh(ana)
    assert ana.username == "ana.perez2"
    assert ana.token_version == 0  # sessions are keyed by `user_id`: none revoked
    assert auth.authenticate(db, "ana.perez2", PASSWORD) is not None
    assert auth.authenticate(db, "ana.perez", PASSWORD) is None


@pytest.mark.parametrize("raw", ["ab", "ana perez", "a" * 51, "", "ána"])
def test_rename_rejects_invalid_usernames(db, ana, raw):
    # AC-USR-04
    with pytest.raises(user_service.InvalidUsernameError):
        user_service.rename_user(db, ana.id, raw)
    db.refresh(ana)
    assert ana.username == "ana.perez"


@pytest.mark.parametrize("raw", ["bob", "BOB", " Bob "])
def test_rename_rejects_a_taken_name(db, ana, raw):
    # AC-USR-05
    user_service.create_user(db, "bob", PASSWORD)
    with pytest.raises(user_service.UserExistsError):
        user_service.rename_user(db, ana.id, raw)
    db.refresh(ana)
    assert ana.username == "ana.perez"


def test_rename_maps_a_unique_constraint_race(db, ana, monkeypatch):
    # AC-USR-05: the lookup misses a name another request just stored
    user_service.create_user(db, "bob", PASSWORD)
    monkeypatch.setattr(user_service, "get_by_username", lambda *_: None)
    with pytest.raises(user_service.UserExistsError):
        user_service.rename_user(db, ana.id, "bob")
    db.refresh(ana)
    assert ana.username == "ana.perez"


@pytest.mark.parametrize("raw", ["ana.perez", "ANA.PEREZ", " Ana.Perez "])
def test_rename_to_the_same_name_writes_nothing(db, ana, raw, monkeypatch):
    # AC-USR-06
    def fail_commit():
        raise AssertionError("no write expected")

    monkeypatch.setattr(db, "commit", fail_commit)
    assert user_service.rename_user(db, ana.id, raw) is False


def test_rename_unknown_user(db):
    with pytest.raises(user_service.UserNotFoundError):
        user_service.rename_user(db, 999, "ana")


def test_change_password_revokes_other_sessions(db, ana):
    # AC-USR-07
    old_hash = ana.hashed_password
    assert user_service.change_password(db, ana.id, PASSWORD, NEW_PASSWORD) == 1
    db.refresh(ana)
    assert ana.token_version == 1
    assert ana.hashed_password != old_hash
    assert auth.authenticate(db, "ana.perez", NEW_PASSWORD) is not None
    assert auth.authenticate(db, "ana.perez", PASSWORD) is None


@pytest.mark.parametrize("current", ["wrong-password", "", " " + PASSWORD, PASSWORD + " "])
def test_change_password_needs_the_current_one(db, ana, current):
    # AC-USR-08 (passwords are never trimmed)
    old_hash = ana.hashed_password
    with pytest.raises(user_service.WrongPasswordError):
        user_service.change_password(db, ana.id, current, NEW_PASSWORD)
    db.refresh(ana)
    assert (ana.hashed_password, ana.token_version) == (old_hash, 0)


def test_change_password_rejects_a_short_one(db, ana):
    # AC-USR-09
    with pytest.raises(user_service.InvalidPasswordError):
        user_service.change_password(db, ana.id, PASSWORD, "x" * 9)
    db.refresh(ana)
    assert ana.token_version == 0


def test_change_password_keeps_spaces(db, ana):
    # AC-USR-09
    user_service.change_password(db, ana.id, PASSWORD, "  con espacios  ")
    assert auth.authenticate(db, "ana.perez", "  con espacios  ") is not None
    assert auth.authenticate(db, "ana.perez", "con espacios") is None


def test_change_password_to_the_same_one(db, ana):
    # AC-USR-10
    assert user_service.change_password(db, ana.id, PASSWORD, PASSWORD) == 1
    assert auth.authenticate(db, "ana.perez", PASSWORD) is not None


def test_logs_carry_ids_only(db, ana, caplog):
    # AC-USR-13
    caplog.set_level(logging.DEBUG)
    user_service.rename_user(db, ana.id, "ana.perez2")
    user_service.change_password(db, ana.id, PASSWORD, NEW_PASSWORD)
    with pytest.raises(user_service.WrongPasswordError):
        user_service.change_password(db, ana.id, "wrong-password", NEW_PASSWORD)
    texts = [r.getMessage() for r in caplog.records]
    assert f"Renamed user {ana.id}" in texts
    assert f"Changed password of user {ana.id}" in texts
    assert_no_markers(caplog, ["ana", PASSWORD, NEW_PASSWORD, "wrong-password"])


@pytest.mark.parametrize(
    "current, new, repeat, expected",
    [
        (PASSWORD, NEW_PASSWORD, NEW_PASSWORD, {}),
        (PASSWORD, PASSWORD, PASSWORD, {}),
        ("", NEW_PASSWORD, NEW_PASSWORD, {"current": messages.REQUIRED}),
        (PASSWORD, "x" * 9, "x" * 9, {"new": messages.PASSWORD_TOO_SHORT}),
        (PASSWORD, NEW_PASSWORD, NEW_PASSWORD + "!", {"repeat": messages.PASSWORDS_DIFFER}),
        (PASSWORD, NEW_PASSWORD, " " + NEW_PASSWORD, {"repeat": messages.PASSWORDS_DIFFER}),
        (PASSWORD, " " * 10, " " * 10, {}),
    ],
)
def test_password_form_errors(current, new, repeat, expected):
    # AC-USR-09: checks without hashing; nothing is trimmed
    assert password_form_errors(current, new, repeat) == expected
