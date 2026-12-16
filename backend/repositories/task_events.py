"""Task event repository."""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.models.task_event import TaskEvent


class TaskEventRepository:
    def append(
        self,
        session: Session,
        *,
        task_id: str,
        event_type: str,
        payload: dict[str, Any] | None = None,
        run_id: str | None = None,
    ) -> TaskEvent:
        latest_sequence = session.scalar(
            select(func.max(TaskEvent.sequence_no)).where(
                TaskEvent.task_id == task_id
            )
        )
        event = TaskEvent(
            task_id=task_id,
            run_id=run_id,
            event_type=event_type,
            payload=payload,
            sequence_no=(latest_sequence or 0) + 1,
        )
        session.add(event)
        session.flush()
        return event

    def list_for_task(self, session: Session, task_id: str) -> list[TaskEvent]:
        statement = (
            select(TaskEvent)
            .where(TaskEvent.task_id == task_id)
            .order_by(TaskEvent.sequence_no)
        )
        return list(session.scalars(statement))
