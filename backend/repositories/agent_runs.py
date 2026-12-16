"""Agent run repository."""

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.agent_run import AgentRun
from backend.models.enums import AgentRunStatus


class AgentRunRepository:
    def create(
        self,
        session: Session,
        *,
        task_id: str,
        run_id: str,
        agent_type: str,
        sdk_session_id: str | None = None,
        dsh_home: str | None = None,
        workspace_path: str | None = None,
        status: AgentRunStatus = AgentRunStatus.PENDING,
        started_at: datetime | None = None,
        finished_at: datetime | None = None,
        error_message: str | None = None,
        final_result: Any = None,
    ) -> AgentRun:
        run = AgentRun(
            task_id=task_id,
            run_id=run_id,
            agent_type=agent_type,
            sdk_session_id=sdk_session_id,
            dsh_home=dsh_home,
            workspace_path=workspace_path,
            status=status,
            started_at=started_at,
            finished_at=finished_at,
            error_message=error_message,
            final_result=final_result,
        )
        session.add(run)
        session.flush()
        return run

    def get(self, session: Session, run_id: str) -> AgentRun | None:
        statement = select(AgentRun).where(AgentRun.run_id == run_id)
        return session.scalars(statement).first()

    def list_for_task(self, session: Session, task_id: str) -> list[AgentRun]:
        statement = (
            select(AgentRun)
            .where(AgentRun.task_id == task_id)
            .order_by(AgentRun.id)
        )
        return list(session.scalars(statement))
