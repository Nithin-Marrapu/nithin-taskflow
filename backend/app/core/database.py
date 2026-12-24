"""
Database connection.

Creates the SQLAlchemy engine and session factory, and provides `get_db`,
the FastAPI dependency that gives each request its own database session.
"""

from collections.abc import Generator

from sqlalchemy import create_engine, event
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


def init_db() -> None:
    """Create any missing tables. Importing the models registers them on `Base`."""
    from app import models  # noqa: F401  (import needed for its side effect)

    Base.metadata.create_all(bind=engine)
