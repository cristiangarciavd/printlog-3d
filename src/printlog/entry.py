"""The `printlog` script: `run()` = `bootstrap()`, then import `printlog.main` and serve.

Spec §1.1 *Single-Command Startup*, *App lifecycle*, *NiceGUI storage path*.
Every startup error exits `1` with one line on stderr naming the variable (or
file) and no traceback. Logs and errors carry paths and variable names only,
never secret values.
"""

import logging
import os
import secrets
import sys
import tempfile
from pathlib import Path
from typing import NoReturn

import uvicorn
from pydantic import ValidationError
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from printlog import config
from printlog.config import MIN_SECRET_LENGTH, Settings, get_home, get_settings
from printlog.database import build_engine, migrate, reset_engine
from printlog.logging_setup import configure_logging
from printlog.services import user as user_service
from printlog.services import variables as variables_service

logger = logging.getLogger(__name__)

SECRET_NAMES = ("SECRET_KEY", "STORAGE_SECRET")
ADMIN_USER_VARIABLE = "PRINTLOG_ADMIN_USER"
ADMIN_PASSWORD_VARIABLE = "PRINTLOG_PASSWORD"
CREATE_ADMIN_HINT = "uv run python -m printlog.cli create-admin <username>"
SIGNUP_HINT = " (or at /signup, ALLOW_SIGNUP is on)"


def _fail(message: str) -> NoReturn:
    print(message, file=sys.stderr)
    raise SystemExit(1)


def _check_home(home: Path) -> None:
    """`PRINTLOG_HOME` must be an existing, writable directory (decision D10)."""
    if not home.is_dir():
        _fail(f"PRINTLOG_HOME: {home} does not exist or is not a directory")
    try:
        with tempfile.TemporaryFile(dir=home):
            pass
    except OSError:
        _fail(f"PRINTLOG_HOME: {home} is not writable")


def _load_settings() -> Settings:
    """`get_settings()`, turning a validation error into one line per the spec."""
    try:
        return get_settings()
    except ValidationError as exc:
        # `msg` never echoes the input value (secrets have no load-time validator).
        problems = "; ".join(
            f"{str(error['loc'][0]).upper() if error['loc'] else 'settings'}: {error['msg']}"
            for error in exc.errors()
        )
        _fail(f"Invalid configuration: {problems}")


def _secret_values(settings: Settings) -> dict[str, str | None]:
    return {"SECRET_KEY": settings.secret_key, "STORAGE_SECRET": settings.storage_secret}


def _check_set_secrets(settings: Settings) -> None:
    """A secret that is set (even to `""`) but too short is an error, never regenerated."""
    short = [
        name
        for name, value in _secret_values(settings).items()
        if value is not None and len(value) < MIN_SECRET_LENGTH
    ]
    if short:
        _fail(f"{', '.join(short)} must be at least {MIN_SECRET_LENGTH} characters")


def _append_to_env(env_path: Path, values: dict[str, str]) -> None:
    """Append `NAME=value` lines, keeping the existing bytes and line endings."""
    existing = env_path.read_bytes() if env_path.exists() else b""
    newline = b"\r\n" if b"\r\n" in existing else b"\n"
    chunk = b""
    if existing and not existing.endswith(b"\n"):
        chunk += newline
    for name, value in values.items():
        chunk += f"{name}={value}".encode("ascii") + newline
    with env_path.open("ab") as env_file:
        env_file.write(chunk)


def _generate_missing_secrets(settings: Settings, env_path: Path) -> None:
    """Decision D6: a secret unset everywhere is generated into `.env`."""
    missing = [name for name, value in _secret_values(settings).items() if value is None]
    if not missing:
        return
    generated = {name: secrets.token_urlsafe(32) for name in missing}
    try:
        _append_to_env(env_path, generated)
    except OSError:
        _fail(f"Cannot write {env_path} to store the generated {', '.join(missing)}")
    for name in missing:
        logger.warning("Generated %s and appended it to %s", name, env_path)
    get_settings.cache_clear()


def _sqlite_file(database_url: str) -> Path | None:
    url = make_url(database_url)
    database = url.database
    if url.get_backend_name() != "sqlite" or not database or database == ":memory:":
        return None
    if database.startswith("file:"):
        return None
    return Path(database)


def _storage_path(home: Path) -> Path:
    """The NiceGUI storage path `run()` will use (an already-set value wins)."""
    value = os.environ.get("NICEGUI_STORAGE_PATH")
    return Path(value).resolve() if value else config.nicegui_storage_path(home)


def _prepare_directories(settings: Settings) -> None:
    db_file = _sqlite_file(settings.database_url)
    try:
        if db_file is not None:
            db_file.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        _fail(f"DATABASE_URL: cannot create directory {db_file.parent}")
    try:
        settings.upload_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        _fail(f"UPLOAD_DIR: cannot create directory {settings.upload_dir}")
    database = (
        str(db_file.resolve())
        if db_file is not None
        else make_url(settings.database_url).render_as_string(hide_password=True)
    )
    logger.info("Database: %s", database)
    logger.info("Upload directory: %s", settings.upload_dir.resolve())
    logger.info(".env file: %s", (settings.printlog_home / ".env").resolve())
    logger.info("NiceGUI storage: %s", _storage_path(settings.printlog_home))


def _seed_admin(settings: Settings) -> None:
    """Step 7 (decision D6): seed the first admin, or log the `create-admin` hint.

    Only when `users` is empty. The two variables are read from `os.environ`
    only (never `.env`); "set" means present, even as `""`. Records and error
    lines name the variables, never their values.
    """
    username = os.environ.get(ADMIN_USER_VARIABLE)
    password = os.environ.get(ADMIN_PASSWORD_VARIABLE)
    # The engine of the migrated `<home>` database, not the cached one.
    engine = build_engine(settings.database_url)
    try:
        with Session(engine) as db:
            if user_service.has_users(db):
                return
            if username is None and password is None:
                logger.warning(
                    "No users yet. Create one with: %s%s",
                    CREATE_ADMIN_HINT,
                    SIGNUP_HINT if settings.allow_signup else "",
                )
                return
            if username is None or password is None:
                present, missing = (
                    (ADMIN_PASSWORD_VARIABLE, ADMIN_USER_VARIABLE)
                    if username is None
                    else (ADMIN_USER_VARIABLE, ADMIN_PASSWORD_VARIABLE)
                )
                logger.warning(
                    "%s is set but %s is not, so no admin was created. Create one with: %s",
                    present,
                    missing,
                    CREATE_ADMIN_HINT,
                )
                return
            try:
                user = user_service.create_user(db, username, password)
            except user_service.InvalidUsernameError as exc:
                _fail(f"{ADMIN_USER_VARIABLE}: {exc}")
            except user_service.InvalidPasswordError as exc:
                _fail(f"{ADMIN_PASSWORD_VARIABLE}: {exc}")
            logger.info(
                "Created the first admin from %s (user_id=%s)", ADMIN_USER_VARIABLE, user.id
            )
    finally:
        engine.dispose()


def bootstrap() -> Settings:
    """Prepare `PRINTLOG_HOME` for the web app, in the §1.1 *App lifecycle* order."""
    # (1) Logging first, so every later record uses the §1.1 format.
    configure_logging()
    # (2) Validate what is already set; nothing is written on this path.
    home = get_home()
    _check_home(home)
    env_path = home / ".env"
    settings = _load_settings()
    _check_set_secrets(settings)
    # (3) Generate missing secrets into `.env` (clears the settings cache).
    _generate_missing_secrets(settings, env_path)
    settings = _load_settings()
    # (4) Both web secrets are now required.
    try:
        settings.require_web_secrets()
    except ValueError as exc:
        _fail(str(exc))
    # (5) Directories and effective paths.
    _prepare_directories(settings)
    # (6) Migrations run here only, never at import or in a lifespan.
    migrate(settings.database_url)
    # (6b) Seed the `cost_variables` row if it is missing (D30), in its own session.
    # It uses the cached engine of `DATABASE_URL`; dispose it afterwards so
    # bootstrap leaves no connection open (the app builds it again lazily).
    try:
        variables_service.ensure_variables()
    finally:
        reset_engine()
    # (7) Admin seeding or the `create-admin` hint (D6).
    _seed_admin(settings)
    return settings


def run() -> None:
    """Entry point of `uv run printlog`."""
    settings = bootstrap()
    os.environ.setdefault(
        "NICEGUI_STORAGE_PATH", str(config.nicegui_storage_path(settings.printlog_home))
    )
    # Imported only now: `ui.run_with` reads `storage_secret` at import time,
    # and `nicegui` reads `NICEGUI_STORAGE_PATH` when it is first imported.
    from printlog import main

    uvicorn.run(main.app, host=settings.host, port=settings.port)
