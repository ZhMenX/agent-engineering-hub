"""Workspace repository."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.enums import WorkspaceStatus
from backend.models.workspace import Workspace


class WorkspaceRepository:
    def create(
        self,
        session: Session,
        *,
        task_id: str,
        workspace_path: str,
        git_branch: str | None = None,
        base_commit: str | None = None,
        status: WorkspaceStatus = WorkspaceStatus.ACTIVE,
    ) -> Workspace:
        workspace = Workspace(
            task_id=task_id,
            workspace_path=workspace_path,
            git_branch=git_branch,
            base_commit=base_commit,
            status=status,
        )
        session.add(workspace)
        session.flush()
        return workspace

    def get(self, session: Session, workspace_id: int) -> Workspace | None:
        return session.get(Workspace, workspace_id)

    def list_for_task(self, session: Session, task_id: str) -> list[Workspace]:
        statement = (
            select(Workspace)
            .where(Workspace.task_id == task_id)
            .order_by(Workspace.id)
        )
        return list(session.scalars(statement))
