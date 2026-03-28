from __future__ import annotations

import logging
import os
import platform
import subprocess
from logging.handlers import RotatingFileHandler
from pathlib import Path

from config import get_app_dir


def get_log_path() -> Path:
	return get_app_dir() / "presto.log"


def setup_logging(level: str = "INFO") -> Path:
	log_path = get_log_path()
	log_path.parent.mkdir(parents=True, exist_ok=True)

	root = logging.getLogger()
	root.setLevel(getattr(logging, level.upper(), logging.INFO))

	# Avoid duplicating handlers when called multiple times.
	for handler in list(root.handlers):
		if isinstance(handler, RotatingFileHandler):
			root.removeHandler(handler)

	file_handler = RotatingFileHandler(
		log_path,
		maxBytes=5 * 1024 * 1024,
		backupCount=3,
		encoding="utf-8",
	)
	formatter = logging.Formatter(
		"%(asctime)s [%(levelname)s] %(name)s: %(message)s",
	)
	file_handler.setFormatter(formatter)
	root.addHandler(file_handler)

	if not any(isinstance(h, logging.StreamHandler) for h in root.handlers):
		stream = logging.StreamHandler()
		stream.setFormatter(formatter)
		root.addHandler(stream)

	return log_path


def get_logger(name: str) -> logging.Logger:
	return logging.getLogger(name)


def open_log_file(log_path: Path | None = None) -> None:
	target = log_path or get_log_path()
	target.parent.mkdir(parents=True, exist_ok=True)
	target.touch(exist_ok=True)

	system = platform.system()
	if system == "Windows":
		os.startfile(str(target))  # type: ignore[attr-defined]
	elif system == "Darwin":
		subprocess.run(["open", str(target)], check=False)
	else:
		subprocess.run(["xdg-open", str(target)], check=False)

