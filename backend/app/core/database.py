"""
Database connection.

Creates the SQLAlchemy engine and session factory, and provides `get_db`,
the FastAPI dependency that gives each request its own database session.
"""

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, event, inspect
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Parent class for every database model (table)."""


def build_engine(database_url: str) -> Engine:
    """
    Create a SQLAlchemy engine for the given URL.

    SQLite needs `check_same_thread=False` because FastAPI may use a session
    from a different thread than the one that created it.
    `pool_pre_ping` checks a connection is alive before using it, which avoids
    errors after the database restarts (common with Docker).
    """
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    return create_engine(database_url, connect_args=connect_args, pool_pre_ping=True)


@event.listens_for(Engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
    """
    SQLite ignores foreign keys unless told otherwise.
    Turning them on makes ON DELETE CASCADE / SET NULL behave exactly like
    PostgreSQL and MySQL, so tests on SQLite match production.
    """
    if dbapi_connection.__class__.__module__.startswith("sqlite3"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


engine = build_engine(get_settings().database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency: open a session for one request, always close it afterwards."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


BACKEND_DIR = Path(__file__).resolve().parents[2]  # the folder that holds alembic.ini


def alembic_config():
    """Load Alembic's settings (used at start-up and in tests)."""
    from alembic.config import Config

    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    config.attributes["configure_logger"] = False  # keep the app's own log format
    return config


def run_migrations(target_engine: Engine | None = None) -> None:
    """
    Bring the database schema up to date by applying any new migrations.

    Migrations are small, numbered scripts in `migrations/versions/` that
    change the schema step by step (add a table, add a column...). Alembic
    records which ones have run, so each runs exactly once on every database.

    A database created before migrations were added already has the tables,
    so it's only marked as up to date ("stamped") instead of rebuilt.
    """
    from alembic import command

    config = alembic_config()
    with (target_engine or engine).begin() as connection:
        config.attributes["connection"] = connection
        tables = inspect(connection).get_table_names()
        if "users" in tables and "alembic_version" not in tables:
            command.stamp(config, "head")
        else:
            command.upgrade(config, "head")


def init_db() -> None:
    """Prepare the database at start-up: apply any pending migrations."""
    run_migrations()
