"""
Alembic environment: tells Alembic which database to use and what the
tables should look like.

- The database address comes from DATABASE_URL (same as the app), or from
  a connection passed in by app.core.database.run_migrations().
- The target schema is our SQLAlchemy models, so
  `alembic revision --autogenerate -m "..."` can compare the models with the
  database and write the migration for you.
"""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app import models  # noqa: F401  (registers every table on Base.metadata)
from app.core.config import get_settings
from app.core.database import Base

config = context.config
if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name)

# The tables Alembic should create and keep in sync.
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Write the SQL to the screen instead of running it (`alembic upgrade head --sql`)."""
    context.configure(
        url=get_settings().database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Connect to the database and apply the migrations."""
    connection = config.attributes.get("connection")  # given by run_migrations() at app start-up

    if connection is None:
        section = config.get_section(config.config_ini_section, {})
        section["sqlalchemy.url"] = get_settings().database_url
        engine = engine_from_config(section, prefix="sqlalchemy.", poolclass=pool.NullPool)
        with engine.connect() as new_connection:
            _run(new_connection)
    else:
        _run(connection)


def _run(connection) -> None:
    """
    Apply migrations on an open connection.
    `render_as_batch` lets SQLite alter tables too (it can't ALTER most columns directly).
    """
    context.configure(connection=connection, target_metadata=target_metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
