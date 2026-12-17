"""Test isolation (spec §7 *Test Database & Uploads Isolation*)."""

import logging
import os
import tempfile

# Module top level: runs before any test module is imported, so neither the
# developer's `<repo>/.env` nor `<repo>/.nicegui/` is touched even at import.
os.environ["PRINTLOG_HOME"] = tempfile.mkdtemp(prefix="printlog-home-")
os.environ["NICEGUI_STORAGE_PATH"] = tempfile.mkdtemp(prefix="printlog-nicegui-")
os.environ["SECRET_KEY"] = "test-secret-key-0123456789abcdefghij"
os.environ["STORAGE_SECRET"] = "test-storage-secret-0123456789abcdef"

import pytest  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from printlog import config, database  # noqa: E402
from printlog.models import Base  # noqa: E402
from printlog.schemas.cost_variables import CostVariablesUpdate  # noqa: E402
from printlog.services.variables import ensure_variables, update_variables  # noqa: E402


@pytest.fixture(autouse=True)
def settings(tmp_path, monkeypatch):
    """Point `PRINTLOG_HOME` at `tmp_path` and reset cached settings and engine.

    Tests change settings only by `monkeypatch.setenv(...)` followed by
    `config.get_settings.cache_clear()`.
    """
    monkeypatch.setenv("PRINTLOG_HOME", str(tmp_path))
    config.get_settings.cache_clear()
    database.reset_engine()
    yield config.get_settings()
    database.reset_engine()
    config.get_settings.cache_clear()


@pytest.fixture(autouse=True)
def restore_logging():
    """Undo `configure_logging()` and any logger change a test made (#127).

    `configure_logging()` sets the `printlog` logger to INFO for the rest of the
    process; a later `caplog` test then sees INFO lines it would not see alone.
    """
    names = ("printlog", "fpdf", "uvicorn.access")
    saved = {
        n: (lg.level, list(lg.handlers), list(lg.filters), lg.propagate)
        for n in names
        for lg in (logging.getLogger(n),)
    }
    yield
    for n, (level, handlers, filters, propagate) in saved.items():
        lg = logging.getLogger(n)
        lg.setLevel(level)
        lg.handlers[:] = handlers
        lg.filters[:] = filters
        lg.propagate = propagate


@pytest.fixture
def engine(monkeypatch):
    """An in-memory SQLite engine that replaces the one `get_engine()` caches."""
    test_engine = database.build_engine(
        "sqlite://", connect_args={}, poolclass=StaticPool
    )
    monkeypatch.setattr(database, "_engine", test_engine)
    yield test_engine
    test_engine.dispose()


@pytest.fixture
def db(engine):
    """A `Session` on the test engine, with every table created and the
    `cost_variables` row seeded (`ensure_variables()`, D30), then its error
    margin set to `0`: in the acceptance cases the margin variable is `0`
    unless the case says otherwise (acceptance-cases.md, *Cost inputs after
    D29 / D30*). A test of the seed values or of the margin sets its own."""
    Base.metadata.create_all(engine)
    ensure_variables()
    with Session(engine) as session:
        update_variables(session, CostVariablesUpdate(error_margin_percent=0))
        yield session
    Base.metadata.drop_all(engine)

