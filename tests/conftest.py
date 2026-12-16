"""Shared pytest fixtures."""

import pytest

from backend.core.config import Settings
from backend.main import create_app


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
