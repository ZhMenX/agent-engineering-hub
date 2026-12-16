"""Logging configuration tests."""

import json
import logging

from backend.core.config import Settings
from backend.core.logging import configure_logging


def test_logging_writes_json_lines(tmp_path):
    settings = Settings(_env_file=None, log_dir=tmp_path, log_level="INFO")
    root = logging.getLogger()
    try:
        configure_logging(settings)
        logging.getLogger("tests.logging").info(
            "hello", extra={"task_id": "M0-03"}
        )
        for handler in root.handlers:
            handler.flush()

        lines = (tmp_path / "app.jsonl").read_text(encoding="utf-8").splitlines()
        records = [json.loads(line) for line in lines]
        entry = next(r for r in records if r["message"] == "hello")
        assert entry["level"] == "INFO"
        assert entry["logger"] == "tests.logging"
        assert entry["task_id"] == "M0-03"
        assert "timestamp" in entry
    finally:
        for handler in list(root.handlers):
            if getattr(handler, "_aeh_handler", False):
                root.removeHandler(handler)
                handler.close()
