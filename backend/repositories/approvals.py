"""Approval repository."""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.approval import Approval
from backend.models.enums import ApprovalStatus


class ApprovalRepository:
    def create(
        self,
        session: Session,
        *,
        task_id: str,
        request: str,
        status: ApprovalStatus = ApprovalStatus.PENDING,
        decision_comment: str | None = None,
        requested_at: datetime | None = None,
        decided_at: datetime | None = None,
    ) -> Approval:
        approval = Approval(
            task_id=task_id,
            request=request,
            status=status,
            decision_comment=decision_comment,
            decided_at=decided_at,
        )
        if requested_at is not None:
            approval.requested_at = requested_at
        session.add(approval)
        session.flush()
        return approval

    def get(self, session: Session, approval_id: int) -> Approval | None:
        return session.get(Approval, approval_id)

    def list_for_task(self, session: Session, task_id: str) -> list[Approval]:
        statement = (
            select(Approval)
            .where(Approval.task_id == task_id)
            .order_by(Approval.id)
        )
        return list(session.scalars(statement))
