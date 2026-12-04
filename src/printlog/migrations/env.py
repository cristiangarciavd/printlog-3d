"""Alembic environment (spec §1.3, §1.1 *Where migrations run*).

Runs only through `printlog.database.migrate()` or the developer `alembic`
command. The URL comes from the `Config` (`sqlalchemy.url`), else from the
settings. Logging is left to `printlog.logging_setup`: no `fileConfig` here.
"""

from alembic import context

from printlog.config import get_settings
from printlog.database import build_engine
from printlog.models import Base

config = context.config
target_metadata = Base.metadata


def _url() -> str:
    return config.get_main_option("sqlalchemy.url") or get_settings().database_url


def run_migrations_offline() -> None:
    context.configure(
        url=_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = build_engine(_url())
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                render_as_batch=True,
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        # Release the SQLite file so Windows can delete it.
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
