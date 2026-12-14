"""`bootstrap()` step 7: first-run admin seeding (spec §1.1 *Single-Command Startup*, D6).

AC-RUN-01 (hint), 06, 07, 08, 09, 11, 12, 15, 18 (a) admin part.
"""

import logging
import os
import re
import subprocess
import sys

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from printlog import config, database, entry
from printlog.models import User
from printlog.services import auth, user as user_service

# Distinctive markers: short names like `ana` can appear in `tmp_path` paths.
ADMIN = "qx7admin"
PASSWORD = "Zq9-pass-W0rd"
HINT = "uv run python -m printlog.cli create-admin <username>"
LOG_LINE = re.compile(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d,\d{3} [A-Z]+ ")
VARIABLES = ("PRINTLOG_ADMIN_USER", "PRINTLOG_PASSWORD")


@pytest.fixture(autouse=True)
def fresh_home(tmp_path, monkeypatch):
    """No secrets or admin variables in the environment; logger restored afterwards."""
    for name in ("SECRET_KEY", "STORAGE_SECRET", *VARIABLES):
        monkeypatch.delenv(name, raising=False)
    config.get_settings.cache_clear()
    logger = logging.getLogger("printlog")
    saved = (logger.level, list(logger.handlers))
    yield tmp_path
    logger.setLevel(saved[0])
    logger.handlers[:] = saved[1]


def _db(home):
    return create_engine(f"sqlite:///{home / 'data' / 'printlog.db'}")


def _users(home) -> list[User]:
    engine = _db(home)
    try:
        with Session(engine) as db:
            users = list(db.scalars(select(User).order_by(User.id)))
            db.expunge_all()
            return users
    finally:
        engine.dispose()


def _add_user(home, username, password):
    """A user created before startup (migrations applied by a first bootstrap)."""
    engine = _db(home)
    try:
        with Session(engine) as db:
            user_service.create_user(db, username, password)
    finally:
        engine.dispose()


def _seed_warnings(caplog):
    return [
        r.getMessage() for r in caplog.records
        if r.levelno == logging.WARNING and "create-admin" in r.getMessage()
    ]


def _bootstrap_with_existing_user(home, monkeypatch, caplog):
    """Run once with no variables, add `bob`, then clear the log."""
    entry.bootstrap()
    _add_user(home, "bob", "bob-password")
    config.get_settings.cache_clear()
    caplog.clear()


def test_seeds_the_admin(fresh_home, monkeypatch, caplog, capsys):
    # AC-RUN-06, AC-RUN-18 (a) admin part
    caplog.set_level(logging.DEBUG)
    monkeypatch.setenv("PRINTLOG_ADMIN_USER", f" {ADMIN.upper()} ")
    monkeypatch.setenv("PRINTLOG_PASSWORD", PASSWORD)
    database.reset_engine()

    entry.bootstrap()

    [user] = _users(fresh_home)
    assert user.username == ADMIN and user.token_version == 0
    engine = _db(fresh_home)
    try:
        with Session(engine) as db:
            assert auth.authenticate(db, ADMIN, PASSWORD) is not None
    finally:
        engine.dispose()
    assert database._engine is None  # the `<home>` file, not a cached test engine
    assert _seed_warnings(caplog) == []
    out, err = capsys.readouterr()
    for marker in (ADMIN, PASSWORD):
        assert marker not in out and marker not in err
        assert marker.lower() not in caplog.text.lower()
        for record in caplog.records:
            assert marker.lower() not in record.getMessage().lower()


@pytest.mark.parametrize(
    "name, username, password",
    [
        ("PRINTLOG_ADMIN_USER", "a b", PASSWORD),
        ("PRINTLOG_ADMIN_USER", "", PASSWORD),
        ("PRINTLOG_PASSWORD", ADMIN, "Zq9-pass-"),
        ("PRINTLOG_PASSWORD", ADMIN, ""),
    ],
)
def test_invalid_admin_variables_exit(
    fresh_home, monkeypatch, capsys, caplog, name, username, password
):
    # AC-RUN-07
    monkeypatch.setenv("PRINTLOG_ADMIN_USER", username)
    monkeypatch.setenv("PRINTLOG_PASSWORD", password)
    uvicorn_calls = []
    monkeypatch.setattr(entry.uvicorn, "run", lambda *a, **k: uvicorn_calls.append(a))

    with pytest.raises(SystemExit) as info:
        entry.run()

    assert info.value.code == 1
    out, err = capsys.readouterr()
    assert "Traceback" not in err
    # The log handler also writes to stderr; the error is the one other line.
    [line] = [x for x in err.splitlines() if not LOG_LINE.match(x)]
    assert line.startswith(f"{name}:") and err.endswith(line + "\n")
    for value in (username.strip(), password):
        if len(value) >= 5:  # shorter values could match unrelated text
            assert value not in err and value not in caplog.text
    assert _users(fresh_home) == []
    assert uvicorn_calls == []


def test_no_variables_logs_the_hint(fresh_home, caplog):
    # AC-RUN-01 (hint part)
    entry.bootstrap()
    warnings = _seed_warnings(caplog)
    assert len(warnings) == 1 and HINT in warnings[0]
    assert _users(fresh_home) == []


@pytest.mark.parametrize("present, missing", [VARIABLES, VARIABLES[::-1]])
def test_only_one_variable(fresh_home, monkeypatch, caplog, present, missing):
    # AC-RUN-12
    value = ADMIN if present == "PRINTLOG_ADMIN_USER" else PASSWORD
    monkeypatch.setenv(present, value)

    entry.bootstrap()

    [warning] = _seed_warnings(caplog)
    assert missing in warning and HINT in warning
    assert value not in caplog.text
    assert _users(fresh_home) == []


def test_variables_in_env_file_are_ignored(fresh_home, caplog):
    # AC-RUN-11
    (fresh_home / ".env").write_text(
        f"PRINTLOG_ADMIN_USER={ADMIN}\nPRINTLOG_PASSWORD={PASSWORD}\n", encoding="utf-8"
    )
    entry.bootstrap()
    [warning] = _seed_warnings(caplog)
    assert HINT in warning and "is set but" not in warning
    assert _users(fresh_home) == []


@pytest.mark.parametrize(
    "variables",
    [VARIABLES, ("PRINTLOG_ADMIN_USER",), ("PRINTLOG_PASSWORD",), ()],
)
def test_existing_users_skip_seeding(fresh_home, monkeypatch, caplog, variables):
    # AC-RUN-08, AC-RUN-15
    _bootstrap_with_existing_user(fresh_home, monkeypatch, caplog)
    for name in variables:
        monkeypatch.setenv(name, ADMIN if name == "PRINTLOG_ADMIN_USER" else PASSWORD)
    [before] = _users(fresh_home)

    entry.bootstrap()

    [after] = _users(fresh_home)
    assert (after.id, after.username, after.hashed_password, after.token_version) == (
        before.id, before.username, before.hashed_password, before.token_version,
    )
    assert _seed_warnings(caplog) == []
    assert [r for r in caplog.records if r.levelno >= logging.WARNING] == []


def test_cli_then_web_run(fresh_home, monkeypatch, caplog):
    # AC-RUN-09: the CLI creates no `.env`; the web run generates secrets and skips seeding.
    env = {
        k: v for k, v in os.environ.items()
        if k not in ("SECRET_KEY", "STORAGE_SECRET", *VARIABLES)
    }
    env.update(PRINTLOG_HOME=str(fresh_home), PRINTLOG_PASSWORD=PASSWORD)
    result = subprocess.run(
        [sys.executable, "-m", "printlog.cli", "create-admin", ADMIN],
        env=env, capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0, result.stderr
    assert not (fresh_home / ".env").exists()

    entry.bootstrap()

    assert (fresh_home / ".env").exists()
    assert [u.username for u in _users(fresh_home)] == [ADMIN]
    assert _seed_warnings(caplog) == []


# --- ALLOW_SIGNUP (D25) ---


@pytest.mark.parametrize(("value", "mentions_signup"), [(None, True), ("true", True), ("false", False)])
def test_hint_mentions_signup_only_when_on(fresh_home, monkeypatch, caplog, value, mentions_signup):
    # AC-USR-23
    if value is not None:
        monkeypatch.setenv("ALLOW_SIGNUP", value)
    entry.bootstrap()
    [warning] = _seed_warnings(caplog)
    assert HINT in warning
    assert ("/signup" in warning) is mentions_signup


def test_seeding_with_signup_off(fresh_home, monkeypatch, caplog):
    # AC-USR-22: the D6 seed does not depend on ALLOW_SIGNUP
    monkeypatch.setenv("ALLOW_SIGNUP", "false")
    monkeypatch.setenv("PRINTLOG_ADMIN_USER", ADMIN)
    monkeypatch.setenv("PRINTLOG_PASSWORD", PASSWORD)
    entry.bootstrap()
    assert [u.username for u in _users(fresh_home)] == [ADMIN]
    assert _seed_warnings(caplog) == []
