"""Artifact repository."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models.artifact import Artifact


class ArtifactRepository:
    def create(
        self,
        session: Session,
        *,
        task_id: str,
        artifact_type: str,
        file_path: str,
        run_id: str | None = None,
        sha256: str | None = None,
    ) -> Artifact:
        artifact = Artifact(
            task_id=task_id,
            run_id=run_id,
            artifact_type=artifact_type,
            file_path=file_path,
            sha256=sha256,
        )
        session.add(artifact)
        session.flush()
        return artifact

    def get(self, session: Session, artifact_id: int) -> Artifact | None:
        return session.get(Artifact, artifact_id)

    def list_for_task(self, session: Session, task_id: str) -> list[Artifact]:
        statement = (
            select(Artifact)
            .where(Artifact.task_id == task_id)
            .order_by(Artifact.id)
        )
        return list(session.scalars(statement))
