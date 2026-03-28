from __future__ import annotations

import logging
from pathlib import Path

import logger


def test_setup_logging_creates_log_file(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(logger, "get_app_dir", lambda: tmp_path)

    log_path = logger.setup_logging("INFO")
    assert log_path == tmp_path / "presto.log"

    test_logger = logging.getLogger("presto.test")
    test_logger.info("hello log")

    assert log_path.exists()
    assert "hello log" in log_path.read_text(encoding="utf-8")
