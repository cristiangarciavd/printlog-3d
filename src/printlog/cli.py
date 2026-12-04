"""User management CLI: `uv run python -m printlog.cli <command>`.

Spec §1.1 *Authentication & Session Model* (*CLI interface*, *Commands*).
Success prints one English line on stdout and exits `0`; every error prints
one English line on stderr and exits `1`, with no traceback. Before any
command the CLI prepares the database directory and applies migrations, like
`uv run printlog`. It never imports `nicegui`, never calls
`require_web_secrets()` and never writes `.env`.
"""

import argparse
import getpass
import os
import sys
from typing import NoReturn

from sqlalchemy.orm import Session

from printlog import database, entry
from printlog.config import get_home
from printlog.services import user as user_service

PASSWORD_VARIABLE = "PRINTLOG_PASSWORD"


class _Parser(argparse.ArgumentParser):
    """Usage errors: one line on stderr and exit `1` (not argparse's usage and `2`)."""

    def error(self, message: str) -> NoReturn:
        entry._fail(f"{self.prog}: {message}")


def _build_parser() -> _Parser:
    parser = _Parser(prog="printlog.cli", description="Manage PrintLog 3D users.")
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")
    create = commands.add_parser("create-admin", help="create a user")
    create.add_argument("username")
    reset = commands.add_parser("set-password", help="set a user's password")
    reset.add_argument("username")
    return parser


def _read_password() -> str:
    """`PRINTLOG_PASSWORD` when set (even to `""`), else `getpass` twice."""
    if PASSWORD_VARIABLE in os.environ:
        return os.environ[PASSWORD_VARIABLE]
    try:
        password = getpass.getpass("Password: ")
        confirmation = getpass.getpass("Repeat password: ")
    except (EOFError, KeyboardInterrupt):
        entry._fail("Password input cancelled")
    if password != confirmation:
        entry._fail("Passwords do not match")
    return password


def _run(command: str, username: str) -> str:
    entry._check_home(get_home())
    settings = entry._load_settings()
    entry._prepare_directories(settings)
    database.migrate(settings.database_url)
    try:
        normalized = user_service.normalize_username(username)
        password = _read_password()
        engine = database.build_engine(settings.database_url)
        try:
            with Session(engine) as db:
                if command == "create-admin":
                    user_service.create_user(db, normalized, password)
                    return f'User "{normalized}" created.'
                user_service.set_password(db, normalized, password)
                return f'Password for "{normalized}" updated.'
        finally:
            engine.dispose()
    except user_service.UserError as exc:
        entry._fail(str(exc))


def main(argv: list[str] | None = None) -> NoReturn:
    args = _build_parser().parse_args(argv)
    try:
        message = _run(args.command, args.username)
    except Exception as exc:
        # Only the type: a database message could echo parameters (e.g. a hash).
        entry._fail(f"Unexpected error: {type(exc).__name__}")
    print(message)
    raise SystemExit(0)


if __name__ == "__main__":
    main(sys.argv[1:])
