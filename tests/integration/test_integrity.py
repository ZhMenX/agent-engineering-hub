"""Regression tests for M0-04-FIX-01 data consistency fixes."""

from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError

from backend.db.engine import create_db_engine, sqlite_url_for_path
from backend.db.migrations import build_alembic_config
from backend.db.session import Database
from backend.models.enums import TaskStatus
from backend.repositories import (
    AgentRunRepository,
    ArtifactRepository,
    StatusConflictError,
    TaskEventRepository,
    TaskRepository,
)


def _create_task(database: Database, task_id: str) -> None:
    with database.session() as session:
        TaskRepository().create(session, task_id=task_id, title=f"task {task_id}")


def _create_run(database: Database, task_id: str, run_id: str) -> None:
    with database.session() as session:
        AgentRunRepository().create(
            session, task_id=task_id, run_id=run_id, agent_type="mock"
        )


def _events(database: Database, task_id: str):
    with database.session() as session:
        return TaskEventRepository().list_for_task(session, task_id)


def _foreign_key_violations(engine) -> list[tuple]:
    with engine.connect() as connection:
        return list(connection.exec_driver_sql("PRAGMA foreign_key_check"))


def _prepare_0001_database(tmp_path: Path) -> tuple[str, object]:
    database_url = sqlite_url_for_path(tmp_path / "legacy.db")
    config = build_alembic_config(database_url)
    command.upgrade(config, "0001_initial_schema")
    return database_url, config


def _insert_legacy_rows(
    engine, *, cross_task_tables: frozenset[str] = frozenset()
) -> None:
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "INSERT INTO tasks (id, title, status) VALUES ('A', 'task A', 'DRAFT')"
        )
        connection.exec_driver_sql(
            "INSERT INTO tasks (id, title, status) VALUES ('B', 'task B', 'DRAFT')"
        )
        connection.exec_driver_sql(
            "INSERT INTO agent_runs (run_id, task_id, agent_type, status) "
            "VALUES ('RA', 'A', 'mock', 'PENDING')"
        )
        event_task = "B" if "task_events" in cross_task_tables else "A"
        connection.exec_driver_sql(
            "INSERT INTO task_events "
            "(task_id, run_id, event_type, payload, sequence_no) "
            f"VALUES ('{event_task}', 'RA', 'run.started', '{{}}', 1)"
        )
        artifact_task = "B" if "artifacts" in cross_task_tables else "A"
        connection.exec_driver_sql(
            "INSERT INTO artifacts (task_id, run_id, artifact_type, file_path) "
            f"VALUES ('{artifact_task}', 'RA', 'git_diff', 'a.diff')"
        )


# ---------------------------------------------------------------------------
# 1. Cross-task run references
# ---------------------------------------------------------------------------


def test_status_update_with_other_tasks_run_is_rejected_and_rolled_back(database):
    _create_task(database, "A")
    _create_task(database, "B")
    _create_run(database, "A", "RA")
    tasks = TaskRepository()

    with pytest.raises(IntegrityError):
        with database.session() as session:
            tasks.update_status(
                session,
                "B",
                TaskStatus.READY_FOR_PLAN,
                run_id="RA",
            )

    with database.session() as session:
        task_b = tasks.get(session, "B")
        assert task_b is not None
        assert task_b.status == TaskStatus.DRAFT
        assert task_b.version == 0
    assert _events(database, "B") == []
    assert _foreign_key_violations(database.engine) == []


def test_artifact_linking_other_tasks_run_is_rejected(database):
    _create_task(database, "A")
    _create_task(database, "B")
    _create_run(database, "A", "RA")

    with pytest.raises(IntegrityError):
        with database.session() as session:
            ArtifactRepository().create(
                session,
                task_id="B",
                run_id="RA",
                artifact_type="git_diff",
                file_path="b.diff",
            )

    with database.session() as session:
        assert ArtifactRepository().list_for_task(session, "B") == []
    assert _foreign_key_violations(database.engine) == []


def test_direct_sql_cross_task_inserts_are_rejected(database):
    _create_task(database, "A")
    _create_task(database, "B")
    _create_run(database, "A", "RA")

    with pytest.raises(IntegrityError):
        with database.engine.begin() as connection:
            connection.exec_driver_sql(
                "INSERT INTO task_events (task_id, run_id, event_type, sequence_no) "
                "VALUES ('B', 'RA', 'run.started', 1)"
            )
    with pytest.raises(IntegrityError):
        with database.engine.begin() as connection:
            connection.exec_driver_sql(
                "INSERT INTO artifacts "
                "(task_id, run_id, artifact_type, file_path) "
                "VALUES ('B', 'RA', 'git_diff', 'b.diff')"
            )

    assert _events(database, "B") == []
    with database.session() as session:
        assert ArtifactRepository().list_for_task(session, "B") == []


def test_direct_sql_update_cannot_move_reference_to_other_task(database):
    _create_task(database, "A")
    _create_task(database, "B")
    _create_run(database, "A", "RA")
    _create_run(database, "B", "RB")

    with database.session() as session:
        TaskEventRepository().append(
            session, task_id="A", event_type="run.started", run_id="RA"
        )
        ArtifactRepository().create(
            session,
            task_id="A",
            run_id="RA",
            artifact_type="git_diff",
            file_path="a.diff",
        )

    with pytest.raises(IntegrityError):
        with database.engine.begin() as connection:
            connection.exec_driver_sql(
                "UPDATE task_events SET task_id = 'B' WHERE task_id = 'A'"
            )
    with pytest.raises(IntegrityError):
        with database.engine.begin() as connection:
            connection.exec_driver_sql(
                "UPDATE task_events SET run_id = 'RB' WHERE task_id = 'A'"
            )
    with pytest.raises(IntegrityError):
        with database.engine.begin() as connection:
            connection.exec_driver_sql(
                "UPDATE artifacts SET task_id = 'B' WHERE task_id = 'A'"
            )
    with pytest.raises(IntegrityError):
        with database.engine.begin() as connection:
            connection.exec_driver_sql(
                "UPDATE artifacts SET run_id = 'RB' WHERE task_id = 'A'"
            )

    events = _events(database, "A")
    assert len(events) == 1
    assert events[0].run_id == "RA"
    with database.session() as session:
        artifacts = ArtifactRepository().list_for_task(session, "A")
        assert len(artifacts) == 1
        assert artifacts[0].run_id == "RA"


def test_same_task_run_links_and_null_run_remain_allowed(database):
    _create_task(database, "A")
    _create_run(database, "A", "RA")

    with database.session() as session:
        TaskRepository().update_status(
            session, "A", TaskStatus.READY_FOR_PLAN, run_id="RA"
        )
        TaskEventRepository().append(
            session, task_id="A", event_type="task.created", run_id=None
        )
        ArtifactRepository().create(
            session,
            task_id="A",
            run_id="RA",
            artifact_type="git_diff",
            file_path="a.diff",
        )
        ArtifactRepository().create(
            session,
            task_id="A",
            run_id=None,
            artifact_type="note",
            file_path="note.md",
        )

    events = _events(database, "A")
    assert [event.run_id for event in events] == ["RA", None]
    with database.session() as session:
        artifacts = ArtifactRepository().list_for_task(session, "A")
        assert [artifact.run_id for artifact in artifacts] == ["RA", None]


def test_run_id_stays_globally_unique_across_tasks(database):
    _create_task(database, "A")
    _create_task(database, "B")
    _create_run(database, "A", "RA")

    with pytest.raises(IntegrityError):
        with database.session() as session:
            AgentRunRepository().create(
                session, task_id="B", run_id="RA", agent_type="mock"
            )


def test_deleting_referenced_run_is_rejected_and_history_is_retained(database):
    _create_task(database, "A")
    _create_run(database, "A", "RA")
    with database.session() as session:
        TaskEventRepository().append(
            session, task_id="A", event_type="run.started", run_id="RA"
        )
        ArtifactRepository().create(
            session,
            task_id="A",
            run_id="RA",
            artifact_type="git_diff",
            file_path="a.diff",
        )

    with pytest.raises(IntegrityError):
        with database.engine.begin() as connection:
            connection.exec_driver_sql("DELETE FROM agent_runs WHERE run_id = 'RA'")

    with database.session() as session:
        run = AgentRunRepository().get(session, "RA")
        assert run is not None
        events = _events(database, "A")
        assert len(events) == 1
        assert events[0].task_id == "A"
        assert events[0].run_id == "RA"
        artifacts = ArtifactRepository().list_for_task(session, "A")
        assert len(artifacts) == 1
        assert artifacts[0].task_id == "A"
        assert artifacts[0].run_id == "RA"


def test_deleting_task_cascades_runs_events_and_artifacts(database):
    _create_task(database, "A")
    _create_run(database, "A", "RA")
    with database.session() as session:
        TaskEventRepository().append(
            session, task_id="A", event_type="run.started", run_id="RA"
        )
        ArtifactRepository().create(
            session,
            task_id="A",
            run_id="RA",
            artifact_type="git_diff",
            file_path="a.diff",
        )

    with database.engine.begin() as connection:
        connection.exec_driver_sql("DELETE FROM tasks WHERE id = 'A'")

    with database.session() as session:
        assert TaskRepository().get(session, "A") is None
        assert AgentRunRepository().get(session, "RA") is None
        assert TaskEventRepository().list_for_task(session, "A") == []
        assert ArtifactRepository().list_for_task(session, "A") == []
    assert _foreign_key_violations(database.engine) == []


def test_deleting_unreferenced_run_is_allowed(database):
    _create_task(database, "A")
    _create_run(database, "A", "RA-UNUSED")

    with database.engine.begin() as connection:
        connection.exec_driver_sql(
            "DELETE FROM agent_runs WHERE run_id = 'RA-UNUSED'"
        )

    with database.session() as session:
        assert AgentRunRepository().get(session, "RA-UNUSED") is None


# ---------------------------------------------------------------------------
# 2. Optimistic concurrency for task status updates
# ---------------------------------------------------------------------------


def test_stale_session_status_update_is_rejected_and_retry_is_consistent(
    database, database_url
):
    _create_task(database, "C")
    tasks = TaskRepository()

    stale_session = database.session_factory()
    try:
        held = tasks.get(stale_session, "C")
        assert held is not None
        assert held.status == TaskStatus.DRAFT
        assert held.version == 0

        with database.session() as session:
            tasks.update_status(session, "C", TaskStatus.READY_FOR_PLAN)

        with pytest.raises(StatusConflictError):
            tasks.update_status(stale_session, "C", TaskStatus.PLANNING)
        stale_session.rollback()
    finally:
        stale_session.close()

    events = _events(database, "C")
    assert len(events) == 1
    assert events[0].payload == {
        "from_status": "DRAFT",
        "to_status": "READY_FOR_PLAN",
    }
    with database.session() as session:
        task = tasks.get(session, "C")
        assert task is not None
        assert task.status == TaskStatus.READY_FOR_PLAN
        assert task.version == 1

    # Reload in a fresh session and retry the rejected transition.
    with database.session() as session:
        tasks.update_status(session, "C", TaskStatus.PLANNING)

    database.dispose()
    reopened = Database(database_url)
    try:
        with reopened.session() as session:
            task = tasks.get(session, "C")
            assert task is not None
            assert task.status == TaskStatus.PLANNING
            assert task.version == 2
            events = TaskEventRepository().list_for_task(session, "C")
            assert [event.sequence_no for event in events] == [1, 2]
            assert [event.payload for event in events] == [
                {"from_status": "DRAFT", "to_status": "READY_FOR_PLAN"},
                {"from_status": "READY_FOR_PLAN", "to_status": "PLANNING"},
            ]
    finally:
        reopened.dispose()


def test_rejected_stale_update_rolls_back_without_touching_committed_state(
    database,
):
    _create_task(database, "C")
    tasks = TaskRepository()

    stale_session = database.session_factory()
    try:
        held = tasks.get(stale_session, "C")
        assert held is not None
        assert held.status == TaskStatus.DRAFT
        with database.session() as session:
            tasks.update_status(session, "C", TaskStatus.READY_FOR_PLAN)

        with pytest.raises(StatusConflictError, match="modified concurrently"):
            tasks.update_status(stale_session, "C", TaskStatus.PLANNING)
        stale_session.rollback()
    finally:
        stale_session.close()

    with database.session() as session:
        task = tasks.get(session, "C")
        assert task is not None
        assert task.status == TaskStatus.READY_FOR_PLAN
        assert task.version == 1
    events = _events(database, "C")
    assert len(events) == 1
    assert events[0].sequence_no == 1
    assert events[0].payload == {
        "from_status": "DRAFT",
        "to_status": "READY_FOR_PLAN",
    }


# ---------------------------------------------------------------------------
# 3. Migration compatibility
# ---------------------------------------------------------------------------


def test_upgrade_from_0001_preserves_legacy_rows_and_enforces_new_constraints(
    tmp_path,
):
    database_url, config = _prepare_0001_database(tmp_path)
    engine = create_db_engine(database_url)
    try:
        _insert_legacy_rows(engine)
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "INSERT INTO task_events "
                "(task_id, run_id, event_type, payload, sequence_no) "
                "VALUES ('A', NULL, 'task.created', '{}', 2)"
            )

        command.upgrade(config, "head")

        with engine.connect() as connection:
            revision = connection.exec_driver_sql(
                "SELECT version_num FROM alembic_version"
            ).scalar_one()
            assert revision == "0002_run_task_consistency"
            assert connection.exec_driver_sql(
                "SELECT id, status, version FROM tasks ORDER BY id"
            ).fetchall() == [("A", "DRAFT", 0), ("B", "DRAFT", 0)]
            events = connection.exec_driver_sql(
                "SELECT task_id, run_id, event_type, sequence_no "
                "FROM task_events ORDER BY sequence_no"
            ).fetchall()
            assert events == [
                ("A", "RA", "run.started", 1),
                ("A", None, "task.created", 2),
            ]
            artifacts = connection.exec_driver_sql(
                "SELECT task_id, run_id, file_path FROM artifacts"
            ).fetchall()
            assert artifacts == [("A", "RA", "a.diff")]
            assert connection.exec_driver_sql(
                "PRAGMA foreign_key_check"
            ).fetchall() == []

        with pytest.raises(IntegrityError):
            with engine.begin() as connection:
                connection.exec_driver_sql(
                    "INSERT INTO task_events "
                    "(task_id, run_id, event_type, sequence_no) "
                    "VALUES ('B', 'RA', 'hijack', 1)"
                )
        with pytest.raises(IntegrityError):
            with engine.begin() as connection:
                connection.exec_driver_sql(
                    "INSERT INTO artifacts "
                    "(task_id, run_id, artifact_type, file_path) "
                    "VALUES ('B', 'RA', 'git_diff', 'b.diff')"
                )

        indexes = {
            index["name"]
            for index in inspect(engine).get_indexes("agent_runs")
        }
        assert "uq_agent_runs_run_id_task_id" in indexes
    finally:
        engine.dispose()


@pytest.mark.parametrize("table_name", ["task_events", "artifacts"])
def test_upgrade_from_0001_reports_mismatched_rows_without_changing_data(
    tmp_path, table_name
):
    database_url, config = _prepare_0001_database(tmp_path)
    engine = create_db_engine(database_url)
    try:
        _insert_legacy_rows(engine, cross_task_tables=frozenset({table_name}))

        with pytest.raises(RuntimeError, match="inconsistent data") as exc_info:
            command.upgrade(config, "head")
        assert table_name in str(exc_info.value)

        with engine.connect() as connection:
            assert connection.exec_driver_sql(
                "SELECT version_num FROM alembic_version"
            ).scalar_one() == "0001_initial_schema"
            events = connection.exec_driver_sql(
                "SELECT task_id, run_id FROM task_events"
            ).fetchall()
            artifacts = connection.exec_driver_sql(
                "SELECT task_id, run_id FROM artifacts"
            ).fetchall()
            assert events == [("B" if table_name == "task_events" else "A", "RA")]
            assert artifacts == [("B" if table_name == "artifacts" else "A", "RA")]
            # Schema was not partially upgraded.
            columns = {
                column["name"]
                for column in inspect(connection).get_columns("tasks")
            }
            assert "version" not in columns
    finally:
        engine.dispose()


def test_0002_downgrade_and_reupgrade_preserve_data(tmp_path):
    database_url = sqlite_url_for_path(tmp_path / "roundtrip.db")
    config = build_alembic_config(database_url)
    command.upgrade(config, "head")

    db = Database(database_url)
    try:
        _create_task(db, "A")
        _create_run(db, "A", "RA")
        with db.session() as session:
            TaskEventRepository().append(
                session, task_id="A", event_type="run.started", run_id="RA"
            )
            ArtifactRepository().create(
                session,
                task_id="A",
                run_id="RA",
                artifact_type="git_diff",
                file_path="a.diff",
            )
    finally:
        db.dispose()

    command.downgrade(config, "0001_initial_schema")
    command.upgrade(config, "head")

    reopened = Database(database_url)
    try:
        with reopened.session() as session:
            task = TaskRepository().get(session, "A")
            assert task is not None
            assert task.version == 0
            events = TaskEventRepository().list_for_task(session, "A")
            assert len(events) == 1
            assert events[0].run_id == "RA"
            artifacts = ArtifactRepository().list_for_task(session, "A")
            assert len(artifacts) == 1
            assert artifacts[0].run_id == "RA"
        assert _foreign_key_violations(reopened.engine) == []
    finally:
        reopened.dispose()