"""Engine and sessions (spec §1.1 *Database Sessions*, §1.3).

Nothing connects at import time: the engine is built lazily from
`get_settings().database_url` on the first `get_engine()` call and cached.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from printlog.config import get_settings

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"

_engine: Engine | None = None


def _enable_sqlite_foreign_keys(dbapi_connection, connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def build_engine(url: str, **kwargs) -> Engine:
    """Create an engine; SQLite gets the thread/timeout args and the FK listener.

    Every engine hides bound parameters in exception text and engine logging,
    so a logged database error never carries customer text (spec §1.1).
    """
    kwargs["hide_parameters"] = True
    is_sqlite = url.startswith("sqlite")
    if is_sqlite:
        connect_args = {"check_same_thread": False, "timeout": 30}
        connect_args.update(kwargs.pop("connect_args", {}))
        kwargs["connect_args"] = connect_args
    engine = create_engine(url, **kwargs)
    if is_sqlite:
        event.listen(engine, "connect", _enable_sqlite_foreign_keys)
    return engine


def get_engine() -> Engine:
    """The cached engine, created on first use."""
    global _engine
    if _engine is None:
        _engine = build_engine(get_settings().database_url)
    return _engine


def reset_engine() -> None:
    """Dispose the cached engine (if any) and clear the cache."""
    global _engine
    if _engine is not None:
        _engine.dispose()
    _engine = None


def _new_session() -> Session:
    return sessionmaker(bind=get_engine())()


def get_db() -> Iterator[Session]:
    """FastAPI dependency: yield a session and close it afterwards."""
    with db_session() as db:
        yield db


@contextmanager
def db_session() -> Iterator[Session]:
    """`with db_session() as db:` for the UI; the session is always closed."""
    db = _new_session()
    try:
        yield db
    finally:
        db.close()


class ForeignKeyCheckError(RuntimeError):
    """`PRAGMA foreign_key_check` found rows after a migration; the app must not start."""


def migrate(url: str | None = None) -> None:
    """Apply every Alembic migration up to `head` (spec §1.1 *Single-Command Startup*).

    The Alembic `Config` is built in code with an absolute `script_location`,
    so `alembic.ini` is not read and the working directory does not matter.
    The target is `url`, else `get_settings().database_url`. Running it on a
    database already at `head` does nothing.

    On SQLite the upgrade runs on one connection with `PRAGMA foreign_keys=OFF`,
    set before the transaction begins: a batch migration recreates a table
    (`DROP TABLE` + rename), and with the pragma on that drop would cascade-
    delete its child rows (spec §3.1 *Foreign keys during migrations*). After
    the upgrade `PRAGMA foreign_key_check` must return no rows (else
    `ForeignKeyCheckError`), and the pragma is turned back on. Every other
    connection keeps the `PRAGMA foreign_keys=ON` listener.
    """
    from alembic import command
    from alembic.config import Config

    alembic_config = Config()
    alembic_config.set_main_option("script_location", str(MIGRATIONS_DIR))
    # `set_main_option` uses ConfigParser interpolation, so `%` is escaped.
    target = url or get_settings().database_url
    alembic_config.set_main_option("sqlalchemy.url", target.replace("%", "%%"))
    engine = build_engine(target)
    try:
        with engine.connect() as connection:
            sqlite = connection.dialect.name == "sqlite"
            if sqlite:
                # No transaction is open yet, so SQLite applies the pragma.
                connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
                connection.commit()
            alembic_config.attributes["connection"] = connection
            command.upgrade(alembic_config, "head")
            if connection.in_transaction():
                connection.commit()
            if sqlite:
                problems = connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
                connection.exec_driver_sql("PRAGMA foreign_keys=ON")
                connection.commit()
                if problems:
                    raise ForeignKeyCheckError(
                        f"foreign_key_check found {len(problems)} rows after the migration"
                    )
    finally:
        # Release the SQLite file so Windows can delete it.
        engine.dispose()
