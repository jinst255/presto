from __future__ import annotations

import json
import locale
import os
import platform
from datetime import datetime
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


APP_DIR_NAME = "Presto" if platform.system() == "Windows" else ".presto"
LAST_CONFIG_CORRUPT = False


def get_app_dir() -> Path:
	if platform.system() == "Windows":
		base = Path(os.environ.get("APPDATA", Path.home()))
	else:
		base = Path.home()
	app_dir = base / APP_DIR_NAME
	app_dir.mkdir(parents=True, exist_ok=True)
	return app_dir


def get_default_config_path() -> Path:
	return get_app_dir() / "config.json"


def get_default_language() -> str:
	try:
		code, _ = locale.getlocale()
		if not code:
			code = os.environ.get("LANG", "")
		if code and code.lower().startswith("es"):
			return "es"
	except Exception:
		pass
	return "en"


@dataclass
class AppConfig:
	language: str = field(default_factory=get_default_language)
	hotkey: str = "<ctrl>+<alt>+<space>"
	backend: str = "local"
	local_model: str = "small"
	cloud_model: str = "deepgram"
	deepgram_api_key: str = ""
	openai_api_key: str = ""
	deepgram_key_status: str = "unchecked"
	openai_key_status: str = "unchecked"
	microphone_device: str | None = None
	output_device: str | None = None
	autostart: bool = True
	beep_start: bool = True
	beep_stop: bool = True
	history_enabled: bool = True
	history_retention_days: int = 7
	trailing_space: bool = True
	add_punctuation: bool = True
	text_formatting: str = "punctuated"
	transcription_language: str = "auto"
	gpu_mode: str = "auto"
	log_level: str = "INFO"
	wizard_completed: bool = False
	whisper_prompt: str = ""
	display_server: str = "auto"

	def to_dict(self) -> dict[str, Any]:
		return asdict(self)

	@classmethod
	def from_dict(cls, data: dict[str, Any]) -> "AppConfig":
		defaults = cls().to_dict()
		merged = {**defaults, **(data or {})}
		return cls(**merged)


def load_config(config_path: Path | None = None) -> AppConfig:
	global LAST_CONFIG_CORRUPT
	LAST_CONFIG_CORRUPT = False

	path = config_path or get_default_config_path()
	if not path.exists():
		return AppConfig()

	try:
		with path.open("r", encoding="utf-8") as f:
			data = json.load(f)
		if not isinstance(data, dict):
			raise ValueError("config must be a JSON object")
		return AppConfig.from_dict(data)
	except Exception:
		LAST_CONFIG_CORRUPT = True
		# Preserve the broken config for debugging before resetting to defaults.
		try:
			stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
			backup = path.with_name(f"config.corrupt.{stamp}.json")
			path.replace(backup)
		except Exception:
			pass

		defaults = AppConfig()
		defaults.wizard_completed = False
		return defaults


def save_config(config: AppConfig, config_path: Path | None = None) -> None:
	path = config_path or get_default_config_path()
	path.parent.mkdir(parents=True, exist_ok=True)
	with path.open("w", encoding="utf-8") as f:
		json.dump(config.to_dict(), f, indent=2, ensure_ascii=False)

