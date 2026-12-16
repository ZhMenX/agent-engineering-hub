"""Session lifecycle management."""

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from backend.db.engine import create_db_engine


class Database:
    """Owns an engine and hands out transaction-scoped sessions."""

    def __init__(self, database_url: str) -> None:
        self.engine: Engine = create_db_engine(database_url)
        self.session_factory: sessionmaker[Session] = sessionmaker(
            bind=self.engine,
            autoflush=False,
            expire_on_commit=False,
        )

    @contextmanager
    def session(self) -> Iterator[Session]:
        """Yield a session; commit on success, roll back on failure, always close."""

        session = self.session_factory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def dispose(self) -> None:
        self.engine.dispose()
