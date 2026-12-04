"""Settings: AC-CFG-04, 05, 06, 09, 11, 13, 14 and §1.2 defaults."""

import os
import tempfile
from pathlib import Path

import pytest
from pydantic import ValidationError

from printlog import config

REPO_ROOT = Path(__file__).resolve().parents[2]


def load(monkeypatch, **env):
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    config.get_settings.cache_clear()
    return config.get_settings()


def error_locs(exc: pytest.ExceptionInfo[ValidationError]) -> set:
    return {err["loc"][0] for err in exc.value.errors()}


def test_get_settings_is_cached():
    assert config.get_settings() is config.get_settings()


def test_default_home_is_repository_root():
    assert config.default_home() == REPO_ROOT


def test_home_defaults_to_repository_root_without_env(monkeypatch):
    monkeypatch.delenv("PRINTLOG_HOME")
    assert config.get_home() == REPO_ROOT


def test_defaults(settings):
    assert settings.host == "127.0.0.1"
    assert settings.port == 8080
    assert settings.session_expire_minutes == 1440
    assert settings.default_kwh_cost == 150
    assert settings.business_name == "3D Print Studio"
    assert settings.timezone == "America/Argentina/Mendoza"


def test_relative_paths_resolve_against_home(settings, tmp_path):
    assert settings.printlog_home == tmp_path
    assert settings.upload_dir == tmp_path / "data" / "uploads"
    assert settings.database_url == f"sqlite:///{tmp_path / 'data' / 'printlog.db'}"


def test_custom_relative_paths_resolve_against_home(monkeypatch, tmp_path):
    s = load(monkeypatch, DATABASE_URL="sqlite:///other/dir/x.db", UPLOAD_DIR="media")
    assert s.database_url == f"sqlite:///{tmp_path / 'other' / 'dir' / 'x.db'}"
    assert s.upload_dir == tmp_path / "media"


def test_absolute_and_memory_urls_are_kept(monkeypatch, tmp_path):
    absolute = tmp_path / "abs.db"
    assert load(monkeypatch, DATABASE_URL=f"sqlite:///{absolute}").database_url == (
        f"sqlite:///{absolute}"
    )
    assert load(monkeypatch, DATABASE_URL="sqlite://").database_url == "sqlite://"


def test_env_file_with_bom_is_read(tmp_path):
    # AC-CFG-14
    (tmp_path / ".env").write_bytes(
        "TIMEZONE=UTC\nDEFAULT_KWH_COST=200\n".encode("utf-8-sig")
    )
    config.get_settings.cache_clear()
    s = config.get_settings()
    assert s.timezone == "UTC"
    assert s.default_kwh_cost == 200


def test_printlog_home_in_env_file_is_ignored(tmp_path):
    (tmp_path / ".env").write_text("PRINTLOG_HOME=/elsewhere\n", encoding="utf-8")
    config.get_settings.cache_clear()
    assert config.get_settings().printlog_home == tmp_path


def test_trap_env_in_default_home_is_never_read(monkeypatch, tmp_path_factory):
    # AC-CFG-09
    fake_root = tmp_path_factory.mktemp("fake-repo")
    (fake_root / ".env").write_text("DEFAULT_KWH_COST=999\n", encoding="utf-8")
    monkeypatch.setattr(config, "default_home", lambda: fake_root)
    config.get_settings.cache_clear()
    assert config.get_settings().default_kwh_cost == 150


def test_unknown_timezone_fails_naming_it(monkeypatch):
    # AC-CFG-04
    with pytest.raises(ValidationError) as exc:
        load(monkeypatch, TIMEZONE="Mars/Base")
    assert error_locs(exc) == {"timezone"}
    assert "TIMEZONE" in str(exc.value)


@pytest.mark.parametrize(("raw", "expected"), [("150.2", 151), ("0", 0), ("10000", 10000)])
def test_kwh_cost_valid(monkeypatch, raw, expected):
    # AC-CFG-05
    assert load(monkeypatch, DEFAULT_KWH_COST=raw).default_kwh_cost == expected


@pytest.mark.parametrize("raw", ["10001", "10000.1", "-1", "abc"])
def test_kwh_cost_invalid(monkeypatch, raw):
    with pytest.raises(ValidationError) as exc:
        load(monkeypatch, DEFAULT_KWH_COST=raw)
    assert error_locs(exc) == {"default_kwh_cost"}


@pytest.mark.parametrize(("raw", "expected"), [("  Estudio  ", "Estudio"), ("x" * 100, "x" * 100)])
def test_business_name_valid(monkeypatch, raw, expected):
    # AC-CFG-06
    assert load(monkeypatch, BUSINESS_NAME=raw).business_name == expected


@pytest.mark.parametrize("raw", ["x" * 101, "   "])
def test_business_name_invalid(monkeypatch, raw):
    with pytest.raises(ValidationError) as exc:
        load(monkeypatch, BUSINESS_NAME=raw)
    assert error_locs(exc) == {"business_name"}


@pytest.mark.parametrize(
    ("name", "field", "value", "valid"),
    [
        ("PORT", "port", "0", False),
        ("PORT", "port", "65536", False),
        ("PORT", "port", "1", True),
        ("PORT", "port", "65535", True),
        ("SESSION_EXPIRE_MINUTES", "session_expire_minutes", "0", False),
        ("SESSION_EXPIRE_MINUTES", "session_expire_minutes", "43201", False),
        ("SESSION_EXPIRE_MINUTES", "session_expire_minutes", "1", True),
        ("SESSION_EXPIRE_MINUTES", "session_expire_minutes", "43200", True),
    ],
)
def test_port_and_session_bounds(monkeypatch, name, field, value, valid):
    # AC-CFG-11: the error names the variable (its field, case-insensitive).
    if valid:
        assert getattr(load(monkeypatch, **{name: value}), field) == int(value)
    else:
        with pytest.raises(ValidationError) as exc:
            load(monkeypatch, **{name: value})
        assert error_locs(exc) == {field}
        assert name in str(exc.value).upper()


def test_settings_load_without_secrets(monkeypatch):
    monkeypatch.delenv("SECRET_KEY")
    monkeypatch.delenv("STORAGE_SECRET")
    s = load(monkeypatch)
    assert s.secret_key is None
    with pytest.raises(ValueError, match="SECRET_KEY, STORAGE_SECRET"):
        s.require_web_secrets()


@pytest.mark.parametrize(
    ("secret_key", "storage_secret", "missing"),
    [
        ("", "s" * 32, "SECRET_KEY"),
        ("k" * 31, "s" * 32, "SECRET_KEY"),
        ("k" * 32, "", "STORAGE_SECRET"),
        ("k" * 32, "s" * 31, "STORAGE_SECRET"),
    ],
)
def test_require_web_secrets_rejects_short(monkeypatch, secret_key, storage_secret, missing):
    s = load(monkeypatch, SECRET_KEY=secret_key, STORAGE_SECRET=storage_secret)
    with pytest.raises(ValueError, match=missing):
        s.require_web_secrets()


def test_require_web_secrets_accepts_32_chars(monkeypatch):
    load(monkeypatch, SECRET_KEY="k" * 32, STORAGE_SECRET="s" * 32).require_web_secrets()


def test_nicegui_storage_path_is_pure(tmp_path):
    import subprocess
    import sys

    assert config.nicegui_storage_path(tmp_path) == tmp_path / ".nicegui"
    # The `User` plugin imports `nicegui` in this process, so check in a fresh one.
    code = "import sys, printlog.config; assert 'nicegui' not in sys.modules"
    subprocess.run([sys.executable, "-c", code], check=True, timeout=60)


def test_isolation_without_fixtures():
    # AC-CFG-13: this test requests no fixture; the autouse one still applies.
    temp_root = Path(tempfile.gettempdir()).resolve()
    home = Path(os.environ["PRINTLOG_HOME"]).resolve()
    nicegui_path = Path(os.environ["NICEGUI_STORAGE_PATH"]).resolve()
    assert home != REPO_ROOT and temp_root in home.parents
    assert nicegui_path != REPO_ROOT / ".nicegui" and temp_root in nicegui_path.parents
    assert len(os.environ["SECRET_KEY"]) >= 32
    assert len(os.environ["STORAGE_SECRET"]) >= 32
    assert config.get_settings().printlog_home == home
    config.get_settings().require_web_secrets()
