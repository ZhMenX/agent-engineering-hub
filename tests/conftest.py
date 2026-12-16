"""Shared pytest fixtures."""

import os
from collections.abc import Iterator

import pytest

from backend.core.config import Settings
from backend.db.engine import sqlite_url_for_path
from backend.db.migrations import run_migrations
from backend.db.session import Database
from backend.main import create_app


@pytest.fixture(autouse=True)
def isolate_aeh_environment(monkeypatch):
    for name in list(os.environ):
        if name.upper().startswith("AEH_"):
            monkeypatch.delenv(name, raising=False)


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        log_dir=tmp_path / "logs",
    )


@pytest.fixture
def app(settings: Settings):
    return create_app(settings)


@pytest.fixture
def database_url(tmp_path) -> str:
    return sqlite_url_for_path(tmp_path / "test.db")


@pytest.fixture
def database(database_url: str) -> Iterator[Database]:
    run_migrations(database_url)
    db = Database(database_url)
    try:
        yield db
    finally:
        db.dispose()
