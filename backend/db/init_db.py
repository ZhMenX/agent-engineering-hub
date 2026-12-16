"""Repeatable database initialisation entry point."""

from backend.db.migrations import run_migrations


def init_database(database_url: str | None = None) -> None:
    run_migrations(database_url)


if __name__ == "__main__":
    init_database()
