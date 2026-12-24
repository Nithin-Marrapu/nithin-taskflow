"""
Migration tests: the Alembic migrations must build exactly the schema the
models describe. If someone changes a model but forgets to add a migration,
this test fails and CI turns red.
"""

from alembic import command
from sqlalchemy import create_engine, inspect

from app.core.database import alembic_config, run_migrations


def test_migrations_build_all_tables(tmp_path):
    """Running every migration on an empty database creates all four tables."""
    engine = create_engine(f"sqlite:///{tmp_path / 'fresh.db'}")
    run_migrations(engine)

    tables = set(inspect(engine).get_table_names())
    engine.dispose()
    assert {"users", "projects", "tasks", "task_activities", "alembic_version"} <= tables


def test_models_and_migrations_are_in_sync(tmp_path):
    """After all migrations, Alembic finds no difference between the models and the database."""
    engine = create_engine(f"sqlite:///{tmp_path / 'check.db'}")
    run_migrations(engine)

    config = alembic_config()
    with engine.connect() as connection:
        config.attributes["connection"] = connection
        command.check(config)  # raises an error if a migration is missing
    engine.dispose()


def test_running_migrations_twice_is_safe(tmp_path):
    """Restarting the app re-runs the start-up migration step; it must do nothing the second time."""
    engine = create_engine(f"sqlite:///{tmp_path / 'twice.db'}")
    run_migrations(engine)
    run_migrations(engine)
    tables = inspect(engine).get_table_names()
    engine.dispose()
    assert "tasks" in tables
