"""`bootstrap()` and `run()` (spec §1.1 *Single-Command Startup*, *App lifecycle*; D6, D10).

AC-CFG-02, 03, 08, 12; AC-RUN-01..05, 13, 14, 16, 17, 18 (a)-(c); AC-LOG-03; AC-DB-18.
They write `.env` files and run migrations in `tmp_path`, so they live here.
"""

import logging
import os
import sqlite3
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect

from printlog import config, database, entry
from printlog.models import Base

LONG = "x" * 43
SECRETS = ("SECRET_KEY", "STORAGE_SECRET")


@pytest.fixture(autouse=True)
def fresh_home(tmp_path, monkeypatch):
    """No secrets in the environment; the `printlog` logger restored afterwards."""
    for name in SECRETS:
        monkeypatch.delenv(name, raising=False)
    config.get_settings.cache_clear()
    logger = logging.getLogger("printlog")
    saved = (logger.level, list(logger.handlers))
    yield tmp_path
    logger.setLevel(saved[0])
    logger.handlers[:] = saved[1]


def _env(home: Path) -> Path:
    return home / ".env"


def _secret_values(home: Path) -> list[str]:
    values = []
    for line in _env(home).read_text(encoding="utf-8-sig").splitlines():
        name, _, value = line.partition("=")
        if name in SECRETS:
            values.append(value)
    return values


def _assert_values_not_leaked(home, caplog, capsys):
    out, err = capsys.readouterr()
    for value in _secret_values(home):
        assert value not in out and value not in err
        for record in caplog.records:
            assert value not in record.getMessage()


def _generation_warnings(caplog):
    return [
        r for r in caplog.records
        if r.name == "printlog.entry"
        and r.levelno == logging.WARNING
        and r.getMessage().startswith("Generated ")
    ]


def _expect_exit(capsys) -> str:
    """Assert one line on stderr and no traceback; return it."""
    out, err = capsys.readouterr()
    assert err.count("\n") == 1, err
    assert "Traceback" not in err
    return err


# --- First run (D6) ---

def test_fresh_home_generates_both_secrets(fresh_home, caplog, capsys):
    # AC-RUN-01, AC-RUN-18 (a)
    caplog.set_level(logging.INFO)
    entry.bootstrap()

    values = _secret_values(fresh_home)
    assert len(values) == 2 and all(len(v) >= 32 for v in values)
    assert config.get_settings().secret_key == values[0]
    warnings = _generation_warnings(caplog)
    assert [w.getMessage() for w in warnings] == [
        f"Generated {name} and appended it to {_env(fresh_home)}" for name in SECRETS
    ]
    _assert_values_not_leaked(fresh_home, caplog, capsys)

    db_file = fresh_home / "data" / "printlog.db"
    engine = create_engine(f"sqlite:///{db_file}")
    try:
        tables = set(inspect(engine).get_table_names())
    finally:
        engine.dispose()
    assert set(Base.metadata.tables) <= tables
    assert _variables_rows(db_file) == [(1, 150, 15, 5000)]  # step 6b (D30)
    assert _seed_lines(caplog) == ["Seeded cost variables"]
    assert database._engine is None  # nothing cached that could lock tmp_path


def _variables_rows(db_file: Path) -> list[tuple]:
    con = sqlite3.connect(db_file)
    try:
        return con.execute(
            "SELECT id, kwh_cost, error_margin_percent, labour_rate_per_hour FROM cost_variables"
        ).fetchall()
    finally:
        con.close()


def _seed_lines(caplog) -> list[str]:
    return [
        r.getMessage() for r in caplog.records
        if r.name == "printlog.services.variables" and r.levelno == logging.INFO
    ]


def test_second_bootstrap_changes_nothing(fresh_home, caplog):
    # AC-RUN-02 (automated part), AC-RUN-18 (a): a second `bootstrap()` seeds nothing
    caplog.set_level(logging.INFO)
    entry.bootstrap()
    before = _env(fresh_home).read_bytes()
    caplog.clear()
    config.get_settings.cache_clear()
    entry.bootstrap()
    assert _generation_warnings(caplog) == []
    assert _seed_lines(caplog) == []
    assert _env(fresh_home).read_bytes() == before
    assert len(_variables_rows(fresh_home / "data" / "printlog.db")) == 1


def test_seed_reads_default_kwh_cost_only_once(fresh_home, monkeypatch, caplog):
    # AC-DB-18: the setting seeds the row; a restart with another value changes nothing
    caplog.set_level(logging.INFO)
    monkeypatch.setenv("DEFAULT_KWH_COST", "180")
    config.get_settings.cache_clear()
    entry.bootstrap()
    db_file = fresh_home / "data" / "printlog.db"
    assert _variables_rows(db_file) == [(1, 180, 15, 5000)]
    assert _seed_lines(caplog) == ["Seeded cost variables"]
    caplog.clear()
    monkeypatch.setenv("DEFAULT_KWH_COST", "250")
    config.get_settings.cache_clear()
    entry.bootstrap()
    assert _variables_rows(db_file) == [(1, 180, 15, 5000)]
    assert _seed_lines(caplog) == []


def test_missing_row_is_seeded_again_at_the_next_start(fresh_home, monkeypatch, caplog):
    # Spec §3.1: re-seeded from the current `DEFAULT_KWH_COST` only when missing
    entry.bootstrap()
    db_file = fresh_home / "data" / "printlog.db"
    con = sqlite3.connect(db_file)
    try:
        con.execute("DELETE FROM cost_variables")
        con.commit()
    finally:
        con.close()
    caplog.set_level(logging.INFO)
    caplog.clear()
    monkeypatch.setenv("DEFAULT_KWH_COST", "250")
    config.get_settings.cache_clear()
    entry.bootstrap()
    assert _variables_rows(db_file) == [(1, 250, 15, 5000)]
    assert _seed_lines(caplog) == ["Seeded cost variables"]


def test_storage_secret_in_environment_only(fresh_home, monkeypatch, caplog):
    # AC-RUN-03, AC-CFG-03
    monkeypatch.setenv("STORAGE_SECRET", LONG)
    entry.bootstrap()
    text = _env(fresh_home).read_text(encoding="utf-8")
    assert text.startswith("SECRET_KEY=") and text.count("\n") == 1
    assert "STORAGE_SECRET" not in text
    assert [w.getMessage() for w in _generation_warnings(caplog)] == [
        f"Generated SECRET_KEY and appended it to {_env(fresh_home)}"
    ]


def test_env_without_trailing_newline(fresh_home):
    # AC-RUN-04
    _env(fresh_home).write_bytes(b"TIMEZONE=UTC")
    entry.bootstrap()
    lines = _env(fresh_home).read_bytes().split(b"\n")
    assert lines[0] == b"TIMEZONE=UTC"
    assert lines[1].startswith(b"SECRET_KEY=") and lines[2].startswith(b"STORAGE_SECRET=")
    assert lines[3] == b""
    settings = config.get_settings()
    assert settings.timezone == "UTC"
    assert [settings.secret_key, settings.storage_secret] == _secret_values(fresh_home)


def test_env_with_crlf(fresh_home):
    # AC-RUN-16
    _env(fresh_home).write_bytes(b"PORT=8080\r\nTIMEZONE=UTC")
    entry.bootstrap()
    content = _env(fresh_home).read_bytes()
    assert content.startswith(b"PORT=8080\r\nTIMEZONE=UTC\r\nSECRET_KEY=")
    assert content.endswith(b"\r\n")
    assert b"\n" not in content.replace(b"\r\n", b"")
    settings = config.get_settings()
    assert settings.timezone == "UTC"
    assert [settings.secret_key, settings.storage_secret] == _secret_values(fresh_home)


def test_env_with_bom(fresh_home, caplog):
    # AC-RUN-17
    original = b"\xef\xbb\xbfSECRET_KEY=" + LONG.encode() + b"\nTIMEZONE=UTC\n"
    _env(fresh_home).write_bytes(original)
    entry.bootstrap()
    content = _env(fresh_home).read_bytes()
    assert content.startswith(original)
    assert content[len(original):].startswith(b"STORAGE_SECRET=")
    assert content[len(original):].count(b"\n") == 1
    assert [w.getMessage() for w in _generation_warnings(caplog)] == [
        f"Generated STORAGE_SECRET and appended it to {_env(fresh_home)}"
    ]
    assert config.get_settings().secret_key == LONG


def test_env_copied_from_example(fresh_home):
    # AC-RUN-14
    example = config.default_home() / ".env.example"
    _env(fresh_home).write_bytes(example.read_bytes())
    entry.bootstrap()
    assert _env(fresh_home).read_bytes().startswith(example.read_bytes())
    assert len(_secret_values(fresh_home)) == 2


def test_env_example_content():
    text = (config.default_home() / ".env.example").read_text(encoding="utf-8")
    for name in (
        "DATABASE_URL", "HOST", "PORT", "SESSION_EXPIRE_MINUTES", "UPLOAD_DIR",
        "DEFAULT_KWH_COST", "BUSINESS_NAME", "TIMEZONE", "ALLOW_SIGNUP",
    ):
        assert f"{name}=" in text
    for name in (*SECRETS, "PRINTLOG_ADMIN_USER", "PRINTLOG_PASSWORD"):
        assert f"\n# {name}=\n" in text
        assert f"\n{name}=" not in text
    assert "secrets.token_urlsafe(32)" in text
    assert "0.0.0.0" in text
    # AC-CFG-15: the sign-up warning sits next to the setting (D7)
    signup = text[: text.index("# ALLOW_SIGNUP=true")].rsplit("# ---", 1)[1]
    assert "HOST=0.0.0.0" in signup and "ALLOW_SIGNUP=false" in signup


# --- Validation: exit 1, one line, `.env` unchanged ---

@pytest.mark.parametrize("name", SECRETS)
@pytest.mark.parametrize("value", ["y" * 31, "y" * 20, ""])
@pytest.mark.parametrize("source", ["environment", ".env"])
def test_short_secret_exits(fresh_home, monkeypatch, capsys, name, value, source):
    # AC-CFG-02, AC-RUN-05
    if source == "environment":
        monkeypatch.setenv(name, value)
    else:
        _env(fresh_home).write_text(f"{name}={value}\n", encoding="utf-8")
    before = _env(fresh_home).read_bytes() if _env(fresh_home).exists() else None

    with pytest.raises(SystemExit) as exc:
        entry.bootstrap()

    assert exc.value.code == 1
    assert name in _expect_exit(capsys)
    after = _env(fresh_home).read_bytes() if _env(fresh_home).exists() else None
    assert after == before
    assert not (fresh_home / "data").exists()


def test_short_storage_secret_with_missing_secret_key(fresh_home, monkeypatch, capsys):
    # Validation precedes generation.
    monkeypatch.setenv("STORAGE_SECRET", "y" * 31)
    with pytest.raises(SystemExit):
        entry.bootstrap()
    err = _expect_exit(capsys)
    assert "STORAGE_SECRET" in err and "SECRET_KEY" not in err.replace("STORAGE_SECRET", "")
    assert not _env(fresh_home).exists()


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("TIMEZONE", "Mars/Base"), ("PORT", "0"), ("SESSION_EXPIRE_MINUTES", "0"),
        ("ALLOW_SIGNUP", "maybe"),  # AC-CFG-15
    ],
)
def test_invalid_setting_exits(fresh_home, monkeypatch, capsys, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(SystemExit) as exc:
        entry.bootstrap()
    assert exc.value.code == 1
    assert name in _expect_exit(capsys)
    assert not _env(fresh_home).exists()


def test_missing_home_exits(tmp_path, monkeypatch, capsys):
    # D10
    monkeypatch.setenv("PRINTLOG_HOME", str(tmp_path / "missing"))
    with pytest.raises(SystemExit) as exc:
        entry.bootstrap()
    assert exc.value.code == 1
    assert "PRINTLOG_HOME" in _expect_exit(capsys)
    assert not (tmp_path / "missing").exists()


@pytest.mark.skipif(
    sys.platform == "win32" or os.geteuid() == 0,
    reason="a read-only directory needs POSIX permissions and a non-root user",
)
def test_unwritable_home_exits(fresh_home, capsys):
    # D10
    fresh_home.chmod(0o555)
    try:
        with pytest.raises(SystemExit) as exc:
            entry.bootstrap()
    finally:
        fresh_home.chmod(0o755)
    assert exc.value.code == 1
    assert "PRINTLOG_HOME" in _expect_exit(capsys)


def test_unwritable_env_exits(fresh_home, monkeypatch, capsys, caplog):
    # AC-RUN-13
    monkeypatch.setenv("STORAGE_SECRET", LONG)
    _env(fresh_home).write_bytes(b"TIMEZONE=UTC\n")
    _env(fresh_home).chmod(0o444)
    try:
        with pytest.raises(SystemExit) as exc:
            entry.bootstrap()
    finally:
        _env(fresh_home).chmod(0o644)
    assert exc.value.code == 1
    err = _expect_exit(capsys)
    assert str(_env(fresh_home)) in err and "SECRET_KEY" in err
    assert _env(fresh_home).read_bytes() == b"TIMEZONE=UTC\n"
    assert _generation_warnings(caplog) == []
    assert not (fresh_home / "data").exists()


# --- Directories and logged paths ---

def test_default_directories(fresh_home):
    entry.bootstrap()
    assert (fresh_home / "data").is_dir()
    assert (fresh_home / "data" / "uploads").is_dir()


def test_custom_directories(fresh_home, monkeypatch):
    # AC-CFG-08
    monkeypatch.setenv("DATABASE_URL", "sqlite:///other/dir/x.db")
    monkeypatch.setenv("UPLOAD_DIR", "media")
    entry.bootstrap()
    assert (fresh_home / "other" / "dir" / "x.db").is_file()
    assert (fresh_home / "media").is_dir()


@pytest.mark.parametrize("storage_env", ["set", "unset"])
def test_paths_are_logged(fresh_home, monkeypatch, caplog, storage_env):
    # AC-LOG-03, AC-CFG-01
    if storage_env == "unset":
        monkeypatch.delenv("NICEGUI_STORAGE_PATH", raising=False)
        storage = fresh_home / ".nicegui"
    else:
        storage = Path(os.environ["NICEGUI_STORAGE_PATH"]).resolve()
    entry.bootstrap()
    infos = [
        r.getMessage() for r in caplog.records
        if r.name.startswith("printlog.") and r.levelno == logging.INFO
    ]
    assert f"Database: {fresh_home / 'data' / 'printlog.db'}" in infos
    assert f"Upload directory: {fresh_home / 'data' / 'uploads'}" in infos
    assert f".env file: {fresh_home / '.env'}" in infos
    assert f"NiceGUI storage: {storage}" in infos


# --- run() ---

@pytest.fixture
def uvicorn_run(monkeypatch):
    calls = []
    monkeypatch.setattr(entry.uvicorn, "run", lambda *a, **kw: calls.append((a, kw)))
    return calls


def test_run_starts_uvicorn_once(fresh_home, uvicorn_run, monkeypatch):
    # AC-RUN-18 (b), AC-CFG-12
    monkeypatch.delenv("NICEGUI_STORAGE_PATH")
    entry.run()

    from printlog import main

    assert uvicorn_run == [((main.app,), {"host": "127.0.0.1", "port": 8080})]
    assert os.environ["NICEGUI_STORAGE_PATH"] == str(fresh_home / ".nicegui")


def test_run_keeps_a_set_storage_path(fresh_home, uvicorn_run, monkeypatch):
    # AC-CFG-12
    monkeypatch.setenv("NICEGUI_STORAGE_PATH", str(fresh_home / "elsewhere"))
    entry.run()
    assert os.environ["NICEGUI_STORAGE_PATH"] == str(fresh_home / "elsewhere")


def test_run_with_short_secret_does_not_start(fresh_home, uvicorn_run, monkeypatch, capsys):
    # AC-RUN-18 (c)
    monkeypatch.setenv("STORAGE_SECRET", "y" * 31)
    with pytest.raises(SystemExit) as exc:
        entry.run()
    assert exc.value.code == 1
    assert uvicorn_run == []
    assert not _env(fresh_home).exists()
    _expect_exit(capsys)
