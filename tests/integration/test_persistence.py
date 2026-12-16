"""Persistence, transaction and SQLite configuration tests."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.exc import IntegrityError

from backend.db.session import Database
from backend.models.enums import (
    AgentRunStatus,
    ApprovalStatus,
    TaskStatus,
    WorkspaceStatus,
)
from backend.repositories import (
    AgentRunRepository,
    ApprovalRepository,
    ArtifactRepository,
    NotFoundError,
    TaskEventRepository,
    TaskRepository,
    WorkspaceRepository,
)


def _create_task(database: Database, task_id: str = "TASK-001") -> None:
    with database.session() as session:
        TaskRepository().create(session, task_id=task_id, title="test task")


def test_create_and_query_task(database):
    tasks = TaskRepository()
    with database.session() as session:
        tasks.create(
            session,
            task_id="TASK-001",
            title="M0-04 persistence",
            description="SQLite data models",
        )

    with database.session() as session:
        task = tasks.get(session, "TASK-001")
        assert task is not None
        assert task.title == "M0-04 persistence"
        assert task.description == "SQLite data models"
        assert task.status == TaskStatus.DRAFT
        assert task.created_at.tzinfo == timezone.utc
        assert task.updated_at.tzinfo == timezone.utc
        assert [item.id for item in tasks.list(session)] == ["TASK-001"]
        assert [item.id for item in tasks.list(session, status=TaskStatus.DRAFT)] == [
            "TASK-001"
        ]
        assert tasks.list(session, status=TaskStatus.ACCEPTED) == []


def test_task_can_have_multiple_runs(database):
    _create_task(database)
    runs = AgentRunRepository()
    with database.session() as session:
        runs.create(
            session,
            task_id="TASK-001",
            run_id="RUN-001",
            agent_type="mock",
            sdk_session_id="session-001",
        )
        runs.create(
            session,
            task_id="TASK-001",
            run_id="RUN-002",
            agent_type="deepseek_harness",
            sdk_session_id="session-002",
        )

    with database.session() as session:
        stored = runs.list_for_task(session, "TASK-001")
        assert [run.run_id for run in stored] == ["RUN-001", "RUN-002"]
        assert [run.sdk_session_id for run in stored] == ["session-001", "session-002"]
        assert [run.agent_type for run in stored] == ["mock", "deepseek_harness"]
        assert all(run.status == AgentRunStatus.PENDING for run in stored)


def test_duplicate_run_id_is_rejected_without_overwriting_history(database):
    _create_task(database)
    runs = AgentRunRepository()
    with database.session() as session:
        runs.create(
            session,
            task_id="TASK-001",
            run_id="RUN-001",
            agent_type="mock",
            sdk_session_id="session-original",
        )

    with pytest.raises(IntegrityError):
        with database.session() as session:
            runs.create(
                session,
                task_id="TASK-001",
                run_id="RUN-001",
                agent_type="deepseek_harness",
                sdk_session_id="session-replacement",
            )

    with database.session() as session:
        original = runs.get(session, "RUN-001")
        assert original is not None
        assert original.agent_type == "mock"
        assert original.sdk_session_id == "session-original"
        assert len(runs.list_for_task(session, "TASK-001")) == 1


def test_session_information_saved_and_restored(database, database_url):
    _create_task(database)
    with database.session() as session:
        AgentRunRepository().create(
            session,
            task_id="TASK-001",
            run_id="RUN-001",
            agent_type="deepseek_harness",
            sdk_session_id="sdk-session-abc",
            dsh_home="D:/hub-data/dsh-home",
            workspace_path="D:/workspaces/TASK-001",
            status=AgentRunStatus.RUNNING,
        )

    database.dispose()
    reopened = Database(database_url)
    try:
        with reopened.session() as session:
            run = AgentRunRepository().get(session, "RUN-001")
            assert run is not None
            assert run.task_id == "TASK-001"
            assert run.sdk_session_id == "sdk-session-abc"
            assert run.dsh_home == "D:/hub-data/dsh-home"
            assert run.workspace_path == "D:/workspaces/TASK-001"
            assert run.status == AgentRunStatus.RUNNING
    finally:
        reopened.dispose()


def test_task_events_are_ordered_and_can_link_to_run(database):
    _create_task(database)
    with database.session() as session:
        AgentRunRepository().create(
            session, task_id="TASK-001", run_id="RUN-001", agent_type="mock"
        )

    events = TaskEventRepository()
    with database.session() as session:
        events.append(
            session,
            task_id="TASK-001",
            event_type="task.created",
            payload={"actor": "user"},
        )
        events.append(
            session,
            task_id="TASK-001",
            event_type="run.started",
            payload={"agent_type": "mock"},
            run_id="RUN-001",
        )
        events.append(
            session, task_id="TASK-001", event_type="task.status_changed"
        )

    with database.session() as session:
        stored = events.list_for_task(session, "TASK-001")
        assert [event.sequence_no for event in stored] == [1, 2, 3]
        assert [event.event_type for event in stored] == [
            "task.created",
            "run.started",
            "task.status_changed",
        ]
        assert stored[0].payload == {"actor": "user"}
        assert stored[1].run_id == "RUN-001"
        assert stored[2].run_id is None
        assert stored[0].created_at.tzinfo == timezone.utc


def test_artifact_saved_and_queried(database):
    _create_task(database)
    with database.session() as session:
        AgentRunRepository().create(
            session, task_id="TASK-001", run_id="RUN-001", agent_type="mock"
        )

    artifacts = ArtifactRepository()
    with database.session() as session:
        created = artifacts.create(
            session,
            task_id="TASK-001",
            run_id="RUN-001",
            artifact_type="git_diff",
            file_path="tasks/TASK-001/artifacts/change.diff",
            sha256="a" * 64,
        )
        artifact_id = created.id

    with database.session() as session:
        artifact = artifacts.get(session, artifact_id)
        assert artifact is not None
        assert artifact.task_id == "TASK-001"
        assert artifact.run_id == "RUN-001"
        assert artifact.artifact_type == "git_diff"
        assert artifact.file_path == "tasks/TASK-001/artifacts/change.diff"
        assert artifact.sha256 == "a" * 64
        assert [item.id for item in artifacts.list_for_task(session, "TASK-001")] == [
            artifact_id
        ]


def test_approval_saved_and_queried(database):
    _create_task(database)
    decided_at = datetime(2026, 12, 16, 6, 30, tzinfo=timezone.utc)
    approvals = ApprovalRepository()
    with database.session() as session:
        created = approvals.create(
            session,
            task_id="TASK-001",
            request="Approve production database change",
            status=ApprovalStatus.APPROVED,
            decision_comment="Reviewed",
            decided_at=decided_at,
        )
        approval_id = created.id

    with database.session() as session:
        approval = approvals.get(session, approval_id)
        assert approval is not None
        assert approval.task_id == "TASK-001"
        assert approval.request == "Approve production database change"
        assert approval.status == ApprovalStatus.APPROVED
        assert approval.decision_comment == "Reviewed"
        assert approval.requested_at.tzinfo == timezone.utc
        assert approval.decided_at == decided_at
        assert [
            item.id for item in approvals.list_for_task(session, "TASK-001")
        ] == [approval_id]


def test_workspace_saved_and_queried(database):
    _create_task(database)
    workspaces = WorkspaceRepository()
    with database.session() as session:
        created = workspaces.create(
            session,
            task_id="TASK-001",
            workspace_path="D:/workspaces/TASK-001",
            git_branch="agent/TASK-001",
            base_commit="6ece5eda7db65eb67a224751721f7c33afd490c2",
            status=WorkspaceStatus.ACTIVE,
        )
        workspace_id = created.id

    with database.session() as session:
        workspace = workspaces.get(session, workspace_id)
        assert workspace is not None
        assert workspace.task_id == "TASK-001"
        assert workspace.workspace_path == "D:/workspaces/TASK-001"
        assert workspace.git_branch == "agent/TASK-001"
        assert workspace.base_commit == "6ece5eda7db65eb67a224751721f7c33afd490c2"
        assert workspace.status == WorkspaceStatus.ACTIVE
        assert workspace.created_at.tzinfo == timezone.utc
        assert [
            item.id for item in workspaces.list_for_task(session, "TASK-001")
        ] == [workspace_id]


def test_foreign_key_constraint_is_enforced(database):
    with pytest.raises(IntegrityError):
        with database.session() as session:
            AgentRunRepository().create(
                session,
                task_id="MISSING-TASK",
                run_id="RUN-ORPHAN",
                agent_type="mock",
            )

    with database.session() as session:
        assert AgentRunRepository().get(session, "RUN-ORPHAN") is None


def test_wal_mode_is_enabled_and_persists_across_connections(database, database_url):
    with database.engine.connect() as connection:
        assert (
            connection.exec_driver_sql("PRAGMA journal_mode").scalar_one().lower()
            == "wal"
        )

    database.dispose()
    reopened = Database(database_url)
    try:
        with reopened.engine.connect() as connection:
            assert (
                connection.exec_driver_sql("PRAGMA journal_mode").scalar_one().lower()
                == "wal"
            )
            assert (
                connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
            )
    finally:
        reopened.dispose()


def test_transaction_rolls_back_on_failure(database):
    tasks = TaskRepository()
    with pytest.raises(RuntimeError):
        with database.session() as session:
            tasks.create(session, task_id="ROLLBACK-1", title="must roll back")
            raise RuntimeError("simulated failure")

    with database.session() as session:
        assert tasks.get(session, "ROLLBACK-1") is None


def test_status_and_event_are_committed_together(database):
    _create_task(database)
    tasks = TaskRepository()

    with database.session() as session:
        updated = tasks.update_status(session, "TASK-001", TaskStatus.READY_FOR_PLAN)
        assert updated.status == TaskStatus.READY_FOR_PLAN

    with database.session() as session:
        task = tasks.get(session, "TASK-001")
        assert task is not None
        assert task.status == TaskStatus.READY_FOR_PLAN
        events = TaskEventRepository().list_for_task(session, "TASK-001")
        assert len(events) == 1
        assert events[0].event_type == "task.status_changed"
        assert events[0].payload == {
            "from_status": "DRAFT",
            "to_status": "READY_FOR_PLAN",
        }


def test_status_update_and_event_roll_back_together(database):
    _create_task(database)
    tasks = TaskRepository()

    with pytest.raises(RuntimeError):
        with database.session() as session:
            tasks.update_status(session, "TASK-001", TaskStatus.PLANNING)
            raise RuntimeError("simulated failure after status update")

    with database.session() as session:
        task = tasks.get(session, "TASK-001")
        assert task is not None
        assert task.status == TaskStatus.DRAFT
        assert TaskEventRepository().list_for_task(session, "TASK-001") == []


def test_update_status_rejects_unknown_task(database):
    with pytest.raises(NotFoundError):
        with database.session() as session:
            TaskRepository().update_status(session, "UNKNOWN", TaskStatus.PLANNING)


def test_data_survives_dispose_and_reconnect(database, database_url):
    with database.session() as session:
        TaskRepository().create(session, task_id="PERSIST-1", title="persisted task")
        AgentRunRepository().create(
            session,
            task_id="PERSIST-1",
            run_id="RUN-PERSIST-1",
            agent_type="mock",
            sdk_session_id="session-persisted",
        )
        TaskEventRepository().append(
            session,
            task_id="PERSIST-1",
            event_type="task.created",
            payload={"source": "test"},
            run_id="RUN-PERSIST-1",
        )

    database.dispose()
    reopened = Database(database_url)
    try:
        with reopened.session() as session:
            task = TaskRepository().get(session, "PERSIST-1")
            run = AgentRunRepository().get(session, "RUN-PERSIST-1")
            events = TaskEventRepository().list_for_task(session, "PERSIST-1")
            assert task is not None
            assert task.title == "persisted task"
            assert run is not None
            assert run.sdk_session_id == "session-persisted"
            assert [event.event_type for event in events] == ["task.created"]
    finally:
        reopened.dispose()


def test_timestamps_are_normalized_to_utc(database):
    start = datetime(2026, 12, 16, 15, 0, tzinfo=timezone(timedelta(hours=8)))
    with database.session() as session:
        TaskRepository().create(session, task_id="TASK-UTC", title="utc task")
        AgentRunRepository().create(
            session,
            task_id="TASK-UTC",
            run_id="RUN-UTC",
            agent_type="mock",
            status=AgentRunStatus.RUNNING,
            started_at=start,
        )

    with database.session() as session:
        run = AgentRunRepository().get(session, "RUN-UTC")
        assert run is not None
        assert run.started_at == datetime(2026, 12, 16, 7, 0, tzinfo=timezone.utc)
        assert run.started_at.tzinfo == timezone.utc
