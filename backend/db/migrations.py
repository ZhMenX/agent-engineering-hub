"""Programmatic Alembic migration helpers."""

from pathlib import Path

from alembic import command
from alembic.config import Config

from backend.core.config import get_settings

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ALEMBIC_INI = PROJECT_ROOT / "alembic.ini"
ALEMBIC_DIR = PROJECT_ROOT / "alembic"


def build_alembic_config(database_url: str) -> Config:
    config = Config(str(ALEMBIC_INI))
    config.set_main_option("script_location", str(ALEMBIC_DIR))
    config.attributes["sqlalchemy_url"] = database_url
    config.attributes["skip_logging_config"] = True
    return config


def run_migrations(database_url: str | None = None) -> None:
    """Upgrade the configured or supplied database to the latest revision."""

    url = database_url or get_settings().database_url
    command.upgrade(build_alembic_config(url), "head")
