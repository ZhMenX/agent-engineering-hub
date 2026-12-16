"""Database migration and initialisation tests."""

from alembic import command
from sqlalchemy import inspect

from backend.db.engine import create_db_engine, sqlite_url_for_path
from backend.db.migrations import build_alembic_config, run_migrations
from backend.db.session import Database
from backend.repositories import TaskRepository

EXPECTED_TABLES = {
    "tasks",
    "agent_runs",
    "task_events",
    "artifacts",
    "approvals",
    "workspaces",
}


def _table_names(database_url: str) -> set[str]:
    engine = create_db_engine(database_url)
    try:
        return set(inspect(engine).get_table_names())
    finally:
        engine.dispose()


def test_initialize_empty_database(tmp_path):
    database_path = tmp_path / "empty.db"
    database_url = sqlite_url_for_path(database_path)
    assert not database_path.exists()

    run_migrations(database_url)

    names = _table_names(database_url)
    assert EXPECTED_TABLES <= names
    assert "alembic_version" in names


def test_repeated_initialization_is_idempotent(tmp_path):
    database_url = sqlite_url_for_path(tmp_path / "repeat.db")
    run_migrations(database_url)

    db = Database(database_url)
    try:
        with db.session() as session:
            TaskRepository().create(
                session, task_id="TASK-REPEAT", title="kept across init"
            )
    finally:
        db.dispose()

    run_migrations(database_url)

    assert EXPECTED_TABLES <= _table_names(database_url)
    db = Database(database_url)
    try:
        with db.session() as session:
            task = TaskRepository().get(session, "TASK-REPEAT")
            assert task is not None
            assert task.title == "kept across init"
    finally:
        db.dispose()


def test_alembic_upgrade_creates_schema_and_head_revision(tmp_path):
    database_url = sqlite_url_for_path(tmp_path / "upgrade.db")
    config = build_alembic_config(database_url)

    command.upgrade(config, "head")

    assert EXPECTED_TABLES <= _table_names(database_url)
    engine = create_db_engine(database_url)
    try:
        with engine.connect() as connection:
            revision = connection.exec_driver_sql(
                "SELECT version_num FROM alembic_version"
            ).scalar_one()
    finally:
        engine.dispose()
    assert revision == "0002_run_task_consistency"


def test_initial_migration_can_downgrade_and_upgrade_again(tmp_path):
    database_url = sqlite_url_for_path(tmp_path / "downgrade.db")
    config = build_alembic_config(database_url)
    command.upgrade(config, "head")
    assert EXPECTED_TABLES <= _table_names(database_url)

    command.downgrade(config, "base")
    assert EXPECTED_TABLES.isdisjoint(_table_names(database_url))

    command.upgrade(config, "head")
    assert EXPECTED_TABLES <= _table_names(database_url)
