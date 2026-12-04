"""AC-DB-01 and AC-DB-02: the initial migration matches the models (§7 *Migration Test*).

The only tests that use Alembic. They run on a temporary SQLite file, never
in memory, and reset the engine so the file is not left locked on Windows.
"""

from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect

from printlog import config, database
from printlog.models import Base

VERSIONS = Path(database.__file__).resolve().parent / "migrations" / "versions"


@pytest.fixture
def db_url(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'migrated.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    config.get_settings.cache_clear()
    yield url
    database.reset_engine()


def _diff_and_tables(url):
    engine = database.build_engine(url)
    try:
        with engine.connect() as conn:
            diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
            tables = set(inspect(conn).get_table_names())
            revision = MigrationContext.configure(conn).get_current_revision()
    finally:
        engine.dispose()
    return diff, tables, revision


def test_single_initial_migration():
    assert [p.name for p in VERSIONS.glob("*.py")] == ["0001_initial_schema.py"]


def test_migrate_creates_schema_matching_models(db_url):
    # AC-DB-01: target taken from the settings.
    database.migrate()
    diff, tables, revision = _diff_and_tables(db_url)
    assert tables == {"alembic_version", "users", "printers", "filaments", "print_jobs"}
    assert diff == []
    assert revision == "0001"


def test_migrate_explicit_url(tmp_path):
    url = f"sqlite:///{tmp_path / 'explicit.db'}"
    database.migrate(url)
    diff, tables, _ = _diff_and_tables(url)
    assert "print_jobs" in tables
    assert diff == []


def test_migrate_again_from_another_directory(db_url, tmp_path, monkeypatch):
    # AC-DB-02: already at head; the working directory does not matter.
    database.migrate()
    other = tmp_path / "elsewhere"
    other.mkdir()
    monkeypatch.chdir(other)
    database.migrate()
    database.migrate()
    diff, _, revision = _diff_and_tables(db_url)
    assert diff == []
    assert revision == "0001"
    assert list(other.iterdir()) == []


def test_migrate_does_not_need_alembic_ini(db_url, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # no alembic.ini here
    assert not (tmp_path / "alembic.ini").exists()
    database.migrate()
    assert database.MIGRATIONS_DIR.is_absolute()


def test_env_uses_render_as_batch():
    env = (database.MIGRATIONS_DIR / "env.py").read_text(encoding="utf-8")
    assert env.count("render_as_batch=True") == 2


def test_developer_alembic_ini():
    ini = Path(__file__).resolve().parents[2] / "alembic.ini"
    assert "script_location = printlog:migrations" in ini.read_text(encoding="utf-8")
