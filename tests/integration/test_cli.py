"""`python -m printlog.cli` (spec §1.1 *CLI interface*, *Commands*).

AC-CLI-01, 03..14, AC-RUN-09 (CLI part). Each test gets a fresh `tmp_path`
home (root `conftest.py`); the CLI migrates its database file there.
"""

import getpass
import os
import subprocess
import sys

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from printlog import cli, config
from printlog.models import User
from printlog.services import auth

PASSWORD = "0123456789"


@pytest.fixture(autouse=True)
def cli_env(tmp_path, monkeypatch):
    """No web secrets, no `PRINTLOG_PASSWORD`, and `getpass` fails unless a test patches it."""
    for name in ("SECRET_KEY", "STORAGE_SECRET", "PRINTLOG_PASSWORD", "PRINTLOG_ADMIN_USER"):
        monkeypatch.delenv(name, raising=False)
    config.get_settings.cache_clear()

    def no_prompt(prompt=""):
        raise AssertionError("getpass must not be called")

    monkeypatch.setattr(getpass, "getpass", no_prompt)
    return tmp_path


def _run(capsys, *argv) -> tuple[int, str, str]:
    config.get_settings.cache_clear()
    with pytest.raises(SystemExit) as info:
        cli.main(list(argv))
    out, err = capsys.readouterr()
    return info.value.code, out, err


def _expect_error(result) -> str:
    code, out, err = result
    assert code == 1
    assert out == ""
    assert err.count("\n") == 1, err
    assert "Traceback" not in err
    return err


def _users(home) -> list[User]:
    engine = create_engine(f"sqlite:///{home / 'data' / 'printlog.db'}")
    try:
        with Session(engine) as db:
            users = list(db.scalars(select(User).order_by(User.id)))
            db.expunge_all()
            return users
    finally:
        engine.dispose()


def _verifies(home, username, password) -> bool:
    engine = create_engine(f"sqlite:///{home / 'data' / 'printlog.db'}")
    try:
        with Session(engine) as db:
            return auth.authenticate(db, username, password) is not None
    finally:
        engine.dispose()


def _create(capsys, monkeypatch, username="ana", password=PASSWORD):
    monkeypatch.setenv("PRINTLOG_PASSWORD", password)
    return _run(capsys, "create-admin", username)


def test_create_admin_on_a_fresh_home(cli_env, monkeypatch, capsys):
    # AC-CLI-01, AC-RUN-09 (CLI part): no secrets, no `data/`, no `.env`.
    assert not (cli_env / "data").exists()
    code, out, err = _create(capsys, monkeypatch)
    assert (code, out) == (0, 'User "ana" created.\n')
    assert [u.username for u in _users(cli_env)] == ["ana"]
    assert not (cli_env / ".env").exists()


def test_short_secret_key_is_ignored(cli_env, monkeypatch, capsys):
    # AC-CLI-14
    monkeypatch.setenv("SECRET_KEY", "short")
    assert _create(capsys, monkeypatch)[0] == 0
    assert not (cli_env / ".env").exists()


def test_username_is_trimmed_and_lowercased(cli_env, monkeypatch, capsys):
    # AC-CLI-02
    assert _create(capsys, monkeypatch, " Ana ")[:2] == (0, 'User "ana" created.\n')
    assert [u.username for u in _users(cli_env)] == ["ana"]


def test_existing_username(cli_env, monkeypatch, capsys):
    # AC-CLI-03
    _create(capsys, monkeypatch)
    _expect_error(_create(capsys, monkeypatch, "ANA"))
    assert len(_users(cli_env)) == 1


@pytest.mark.parametrize("command", ["create-admin", "set-password"])
@pytest.mark.parametrize("username", ["ab", "a b", "ána", "a" * 51])
def test_invalid_username(cli_env, monkeypatch, capsys, command, username):
    # AC-CLI-04
    monkeypatch.setenv("PRINTLOG_PASSWORD", PASSWORD)
    _expect_error(_run(capsys, command, username))
    assert _users(cli_env) == []


@pytest.mark.parametrize("password, code", [("x" * 9, 1), ("x" * 10, 0), ("", 1)])
def test_password_length(cli_env, monkeypatch, capsys, password, code):
    # AC-CLI-05, AC-CLI-11 (create-admin)
    result = _create(capsys, monkeypatch, "bob", password)
    if code:
        err = _expect_error(result)
        assert password == "" or password not in err
        assert _users(cli_env) == []
    else:
        assert result[0] == 0


def test_spaces_count_and_are_kept(cli_env, monkeypatch, capsys):
    # AC-CLI-13
    assert _create(capsys, monkeypatch, "bob", "  secreto  ")[0] == 0
    assert _verifies(cli_env, "bob", "  secreto  ")
    assert not _verifies(cli_env, "bob", "secreto")
    _expect_error(_create(capsys, monkeypatch, "eve", "  secre  "))


def test_env_password_is_used_without_prompting(cli_env, monkeypatch, capsys):
    # AC-CLI-07: `getpass` fails if called (fixture), even on a TTY.
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    assert _create(capsys, monkeypatch, "bob")[0] == 0
    assert _verifies(cli_env, "bob", PASSWORD)


def _prompt(monkeypatch, answers):
    calls = []

    def fake(prompt=""):
        calls.append(prompt)
        answer = answers[len(calls) - 1]
        if isinstance(answer, BaseException):
            raise answer
        return answer

    monkeypatch.setattr(getpass, "getpass", fake)
    return calls


def test_prompt_asks_twice(cli_env, monkeypatch, capsys):
    calls = _prompt(monkeypatch, [PASSWORD, PASSWORD])
    assert _run(capsys, "create-admin", "bob")[0] == 0
    assert len(calls) == 2
    assert _verifies(cli_env, "bob", PASSWORD)


def test_prompt_mismatch(cli_env, monkeypatch, capsys):
    # AC-CLI-06
    _prompt(monkeypatch, [PASSWORD, PASSWORD + "x"])
    _expect_error(_run(capsys, "create-admin", "bob"))
    assert _users(cli_env) == []


@pytest.mark.parametrize("interrupt", [EOFError(), KeyboardInterrupt()])
def test_prompt_cancelled(cli_env, monkeypatch, capsys, interrupt):
    _prompt(monkeypatch, [interrupt])
    _expect_error(_run(capsys, "create-admin", "bob"))
    assert _users(cli_env) == []


def test_set_password(cli_env, monkeypatch, capsys):
    # AC-CLI-09 (`token_version` part), AC-CLI-12
    _create(capsys, monkeypatch, "ana", "first-password")
    monkeypatch.setenv("PRINTLOG_PASSWORD", "second-password")
    code, out, _ = _run(capsys, "set-password", "ANA")
    assert code == 0 and out.count("\n") == 1
    [user] = _users(cli_env)
    assert user.token_version == 1
    assert not _verifies(cli_env, "ana", "first-password")
    assert _verifies(cli_env, "ana", "second-password")


def test_set_password_missing_user(cli_env, monkeypatch, capsys):
    # AC-CLI-08
    monkeypatch.setenv("PRINTLOG_PASSWORD", PASSWORD)
    _expect_error(_run(capsys, "set-password", "ghost"))


def test_set_password_empty_env(cli_env, monkeypatch, capsys):
    # AC-CLI-11 (set-password)
    _create(capsys, monkeypatch, "ana", PASSWORD)
    monkeypatch.setenv("PRINTLOG_PASSWORD", "")
    _expect_error(_run(capsys, "set-password", "ana"))
    [user] = _users(cli_env)
    assert user.token_version == 0
    assert _verifies(cli_env, "ana", PASSWORD)


@pytest.mark.parametrize(
    "argv", [[], ["delete-user", "ana"], ["create-admin"], ["set-password"], ["--bogus"]]
)
def test_usage_errors(cli_env, capsys, argv):
    # AC-CLI-10
    _expect_error(_run(capsys, *argv))


def test_invalid_setting(cli_env, monkeypatch, capsys):
    monkeypatch.setenv("TIMEZONE", "Mars/Base")
    monkeypatch.setenv("PRINTLOG_PASSWORD", PASSWORD)
    assert "TIMEZONE" in _expect_error(_run(capsys, "create-admin", "ana"))


def test_missing_home(cli_env, monkeypatch, capsys):
    monkeypatch.setenv("PRINTLOG_HOME", str(cli_env / "missing"))
    monkeypatch.setenv("PRINTLOG_PASSWORD", PASSWORD)
    assert "PRINTLOG_HOME" in _expect_error(_run(capsys, "create-admin", "ana"))


def _subprocess_env(home) -> dict[str, str]:
    env = {
        k: v for k, v in os.environ.items()
        if k not in ("SECRET_KEY", "STORAGE_SECRET", "PRINTLOG_ADMIN_USER")
    }
    env.update(PRINTLOG_HOME=str(home), PRINTLOG_PASSWORD=PASSWORD)
    return env


def test_module_runs_in_a_subprocess(cli_env):
    result = subprocess.run(
        [sys.executable, "-m", "printlog.cli", "create-admin", "ana"],
        env=_subprocess_env(cli_env), capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout == 'User "ana" created.\n'
    assert not (cli_env / ".env").exists()


def test_cli_does_not_import_nicegui(cli_env):
    code = "import sys, printlog.cli; print('nicegui' in sys.modules)"
    result = subprocess.run(
        [sys.executable, "-c", code],
        env=_subprocess_env(cli_env), capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "False"


def test_create_admin_with_signup_off(cli_env, monkeypatch, capsys):
    # AC-USR-22: the CLI does not depend on ALLOW_SIGNUP
    monkeypatch.setenv("ALLOW_SIGNUP", "false")
    code, out, _ = _create(capsys, monkeypatch)
    assert (code, out) == (0, 'User "ana" created.\n')
    assert _verifies(cli_env, "ana", PASSWORD)
