"""`ALLOW_SIGNUP`, the `/signup` form checks and `create_user()` under a race (D25).

AC-CFG-15 (settings part), AC-USR-17 to 19 (form part), AC-USR-18 (service part).
"""

import pytest
from pydantic import ValidationError

from printlog import config
from printlog.services import user as user_service
from printlog.ui import messages
from printlog.ui.signup import signup_form_errors

PASSWORD = "0123456789"


def test_allow_signup_defaults_to_true(settings):
    # AC-CFG-15
    assert settings.allow_signup is True


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("true", True), ("TRUE", True), ("1", True), ("yes", True), ("On", True),
        ("false", False), ("False", False), ("0", False), ("no", False), ("OFF", False),
    ],
)
def test_allow_signup_parsing(monkeypatch, value, expected):
    # AC-CFG-15
    monkeypatch.setenv("ALLOW_SIGNUP", value)
    config.get_settings.cache_clear()
    assert config.get_settings().allow_signup is expected


def test_allow_signup_from_env_file(tmp_path):
    (tmp_path / ".env").write_text("ALLOW_SIGNUP=false\n", encoding="utf-8")
    config.get_settings.cache_clear()
    assert config.get_settings().allow_signup is False


@pytest.mark.parametrize("value", ["maybe", "2", "si", ""])
def test_allow_signup_rejects_other_values(monkeypatch, value):
    # AC-CFG-15
    monkeypatch.setenv("ALLOW_SIGNUP", value)
    config.get_settings.cache_clear()
    with pytest.raises(ValidationError) as exc:
        config.get_settings()
    assert exc.value.errors()[0]["loc"] == ("allow_signup",)


@pytest.mark.parametrize(
    ("username", "password", "repeat", "expected"),
    [
        ("Ana.Perez", PASSWORD, PASSWORD, {}),
        (" Ana.Perez ", " " * 10, " " * 10, {}),
        ("ab", PASSWORD, PASSWORD, {"username": messages.INVALID_USERNAME}),
        ("ana perez", PASSWORD, PASSWORD, {"username": messages.INVALID_USERNAME}),
        ("a" * 51, PASSWORD, PASSWORD, {"username": messages.INVALID_USERNAME}),
        ("ana", "123456789", "123456789", {"password": messages.PASSWORD_TOO_SHORT}),
        ("ana", PASSWORD, PASSWORD + " ", {"repeat": messages.PASSWORDS_DIFFER}),
        ("ab", "", "", {"username": messages.INVALID_USERNAME, "password": messages.PASSWORD_TOO_SHORT}),
    ],
)
def test_signup_form_errors(username, password, repeat, expected):
    # AC-USR-17, AC-USR-19
    assert signup_form_errors(username, password, repeat) == expected


def test_create_user_maps_a_unique_constraint_race(db, monkeypatch):
    # AC-USR-18: the lookup misses a name another request just stored
    user_service.create_user(db, "ana.perez", PASSWORD)
    monkeypatch.setattr(user_service, "get_by_username", lambda *_: None)
    with pytest.raises(user_service.UserExistsError):
        user_service.create_user(db, "ANA.PEREZ", PASSWORD)
    db.rollback()
    assert user_service.has_users(db)
