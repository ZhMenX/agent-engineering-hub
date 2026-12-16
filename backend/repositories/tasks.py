"""Task repository and the task status update boundary."""

from collections.abc import Mapping
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.enums import TaskStatus
from backend.models.task import Task
from backend.repositories.errors import NotFoundError
from backend.repositories.task_events import TaskEventRepository


class TaskRepository:
    """Task persistence.

    ``update_status`` is the supported write path for task status changes. It
    updates the task and appends the corresponding event in the caller's
    transaction; a future state-machine layer must call this method instead of
    mutating the status directly.
    """

    def __init__(self) -> None:
        self._events = TaskEventRepository()

    def create(
        self,
        session: Session,
        *,
        task_id: str,
        title: str,
        description: str | None = None,
    ) -> Task:
        task = Task(id=task_id, title=title, description=description)
        session.add(task)
        session.flush()
        return task

    def get(self, session: Session, task_id: str) -> Task | None:
        return session.get(Task, task_id)

    def list(
        self, session: Session, *, status: TaskStatus | None = None
    ) -> list[Task]:
        statement = select(Task).order_by(Task.created_at, Task.id)
        if status is not None:
            statement = statement.where(Task.status == status)
        return list(session.scalars(statement))

    def update_status(
        self,
        session: Session,
        task_id: str,
        new_status: TaskStatus,
        *,
        event_type: str = "task.status_changed",
        payload: Mapping[str, Any] | None = None,
        run_id: str | None = None,
    ) -> Task:
        task = self.get(session, task_id)
        if task is None:
            raise NotFoundError(f"task {task_id!r} not found")

        previous_status = task.status
        task.status = TaskStatus(new_status)
        event_payload: dict[str, Any] = dict(payload or {})
        event_payload.update(
            {
                "from_status": previous_status.value,
                "to_status": task.status.value,
            }
        )
        self._events.append(
            session,
            task_id=task_id,
            event_type=event_type,
            payload=event_payload,
            run_id=run_id,
        )
        session.flush()
        return task
