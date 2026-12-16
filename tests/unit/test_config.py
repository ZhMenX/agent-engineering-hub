"""Configuration tests."""

import pytest
from pydantic import ValidationError

from backend.core.config import Settings


def test_default_settings(monkeypatch):
    monkeypatch.delenv("AEH_HOST", raising=False)
    monkeypatch.delenv("AEH_PORT", raising=False)
    settings = Settings(_env_file=None)
    assert settings.app_name == "agent-engineering-hub"
    assert settings.environment == "development"
    assert settings.host == "127.0.0.1"
    assert settings.port == 8000
    assert settings.log_level == "INFO"
    assert settings.database_url == "sqlite:///data/agent_engineering_hub.db"


def test_environment_overrides_settings(monkeypatch):
    monkeypatch.setenv("AEH_HOST", "0.0.0.0")
    monkeypatch.setenv("AEH_PORT", "9001")
    monkeypatch.setenv("AEH_ENVIRONMENT", "test")
    monkeypatch.setenv("AEH_DATABASE_URL", "sqlite:///tmp/other.db")
    settings = Settings(_env_file=None)
    assert settings.host == "0.0.0.0"
    assert settings.port == 9001
    assert settings.environment == "test"
    assert settings.database_url == "sqlite:///tmp/other.db"


def test_invalid_port_is_rejected(monkeypatch):
    monkeypatch.setenv("AEH_PORT", "70000")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
