"""AC-DB-01, AC-DB-02 and AC-DB-12: the migrations match the models (§7 *Migration Test*).

The only tests that use Alembic. They run on a temporary SQLite file, never
in memory, and reset the engine so the file is not left locked on Windows.
"""

from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect

from printlog import config, database
from printlog.models import Base

VERSIONS = Path(database.__file__).resolve().parent / "migrations" / "versions"
# The revision chain, oldest first (spec §3.1 *Migrations*).
# TODO(#92): becomes 0001 -> 0002 -> 0003 once #92's `0002` is merged.
CHAIN = ["0001", "0003"]
HEAD = CHAIN[-1]
TABLES = {"alembic_version", "users", "printers", "filaments", "print_jobs", "supplies"}


def _alembic_config(url: str) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(database.MIGRATIONS_DIR))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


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


def test_migration_chain():
    # AC-DB-01: one linear chain, no branch.
    script = ScriptDirectory.from_config(_alembic_config("sqlite://"))
    assert script.get_heads() == [HEAD]
    chain = [rev.revision for rev in script.walk_revisions()]
    assert chain == list(reversed(CHAIN))
    assert sorted(p.name[:4] for p in VERSIONS.glob("*.py")) == CHAIN


def test_migrate_creates_schema_matching_models(db_url):
    # AC-DB-01: target taken from the settings.
    database.migrate()
    diff, tables, revision = _diff_and_tables(db_url)
    assert tables == TABLES
    assert diff == []
    assert revision == HEAD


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
    assert revision == HEAD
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


def test_supplies_downgrade_drops_the_table(db_url):
    # AC-DB-12: `0003` is reversible; its `downgrade()` drops `supplies` only.
    cfg = _alembic_config(db_url)
    command.upgrade(cfg, "0003")
    command.downgrade(cfg, "-1")
    _, tables, revision = _diff_and_tables(db_url)
    assert "supplies" not in tables
    assert {"users", "printers", "filaments", "print_jobs"} <= tables
    assert revision == CHAIN[CHAIN.index("0003") - 1]
    command.upgrade(cfg, "0003")
    _, tables, _ = _diff_and_tables(db_url)
    assert "supplies" in tables
