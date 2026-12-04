"""AC-DB-07, AC-DB-08, AC-DB-09 and session helpers."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import Column, ForeignKey, Integer, MetaData, Table, insert, text
from sqlalchemy.exc import IntegrityError

from printlog import config, database

SRC = Path(__file__).resolve().parents[2] / "src"


def test_import_opens_nothing(tmp_path):
    # AC-DB-08: a fresh interpreter imports the module with a missing directory.
    missing = tmp_path / "missing" / "dir"
    env = {**os.environ, "PRINTLOG_HOME": str(tmp_path),
           "DATABASE_URL": f"sqlite:///{missing / 'x.db'}",
           "PYTHONPATH": str(SRC)}
    code = (
        "import printlog.database as d, sys; "
        "sys.exit(0 if d._engine is None else 1)"
    )
    subprocess.run([sys.executable, "-c", code], env=env, check=True)
    assert not (tmp_path / "missing").exists()


def test_get_engine_is_lazy_and_cached(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///missing/dir/x.db")
    config.get_settings.cache_clear()
    assert database._engine is None
    engine = database.get_engine()
    assert database.get_engine() is engine
    assert str(engine.url) == f"sqlite:///{tmp_path / 'missing' / 'dir' / 'x.db'}"
    assert not (tmp_path / "missing").exists()


def test_reset_engine(monkeypatch):
    database.reset_engine()  # no engine yet: no-op
    engine = database.get_engine()
    disposed = []
    monkeypatch.setattr(engine, "dispose", lambda: disposed.append(True))
    database.reset_engine()
    assert disposed == [True]
    assert database._engine is None
    assert database.get_engine() is not engine


def test_sqlite_connect_args(monkeypatch):
    captured = {}
    real = database.create_engine

    def spy(url, **kwargs):
        captured.update(kwargs)
        return real(url, **kwargs)

    monkeypatch.setattr(database, "create_engine", spy)
    database.get_engine()
    assert captured["connect_args"] == {"check_same_thread": False, "timeout": 30}


def test_foreign_keys_enforced(monkeypatch, tmp_path):
    # AC-DB-07: a stand-in schema; the real models arrive in M1.1b.
    monkeypatch.setenv("DATABASE_URL", "sqlite:///fk.db")
    config.get_settings.cache_clear()
    metadata = MetaData()
    Table("printers", metadata, Column("id", Integer, primary_key=True))
    print_jobs = Table(
        "print_jobs",
        metadata,
        Column("id", Integer, primary_key=True),
        Column("printer_id", Integer, ForeignKey("printers.id"), nullable=False),
    )
    engine = database.get_engine()
    metadata.create_all(engine)
    with engine.connect() as conn:
        assert conn.execute(text("PRAGMA foreign_keys")).scalar_one() == 1
        with pytest.raises(IntegrityError):
            conn.execute(insert(print_jobs).values(id=1, printer_id=999))


def test_db_session_closes_on_error(monkeypatch):
    closed = []
    real_close = database.Session.close
    monkeypatch.setattr(
        database.Session, "close", lambda self: (closed.append(self), real_close(self))
    )
    with pytest.raises(RuntimeError):
        with database.db_session():
            raise RuntimeError("boom")
    assert len(closed) == 1


def test_get_db_yields_and_closes(monkeypatch):
    closed = []
    real_close = database.Session.close
    monkeypatch.setattr(
        database.Session, "close", lambda self: (closed.append(self), real_close(self))
    )
    gen = database.get_db()
    db = next(gen)
    assert isinstance(db, database.Session)
    with pytest.raises(StopIteration):
        next(gen)
    assert closed == [db]


def fake_service(db) -> int:
    """Stands in for a service: receives a session, queries through it."""
    return db.execute(text("SELECT 1")).scalar_one()


def test_engine_fixture_reaches_every_path(engine):
    # AC-DB-09: no FastAPI app exists yet (M1.1c), so `dependency_overrides`
    # cannot be checked here; nothing in this module uses it.
    assert database.get_engine() is engine
    with database.db_session() as db:
        assert db.get_bind() is engine
        assert fake_service(db) == 1
    gen = database.get_db()
    db = next(gen)
    assert db.get_bind() is engine
    assert fake_service(db) == 1
    gen.close()
