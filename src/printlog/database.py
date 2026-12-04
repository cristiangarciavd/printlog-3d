"""Engine and sessions (spec §1.1 *Database Sessions*, §1.3).

Nothing connects at import time: the engine is built lazily from
`get_settings().database_url` on the first `get_engine()` call and cached.
"""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from printlog.config import get_settings

_engine: Engine | None = None


def _enable_sqlite_foreign_keys(dbapi_connection, connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def build_engine(url: str, **kwargs) -> Engine:
    """Create an engine; SQLite gets the thread/timeout args and the FK listener."""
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
