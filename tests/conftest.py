"""Shared pytest fixtures."""

import os

import pytest

from backend.core.config import Settings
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
