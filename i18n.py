from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class I18N:
	def __init__(self, base_dir: Path | None = None, language: str = "en") -> None:
		root = base_dir or Path(__file__).resolve().parent
		self._strings_dir = root / "strings"
		self._cache: dict[str, dict[str, str]] = {}
		self.language = "en"
		self.set_language(language)

	def _load_language(self, language: str) -> dict[str, str]:
		if language in self._cache:
			return self._cache[language]

		path = self._strings_dir / f"{language}.json"
		if not path.exists():
			self._cache[language] = {}
			return self._cache[language]

		try:
			with path.open("r", encoding="utf-8") as f:
				data = json.load(f)
			if not isinstance(data, dict):
				data = {}
		except Exception:
			data = {}

		normalized = {str(k): str(v) for k, v in data.items()}
		self._cache[language] = normalized
		return normalized

	def set_language(self, language: str) -> None:
		language = (language or "en").lower().strip()
		if language not in {"en", "es"}:
			language = "en"
		self.language = language

	def t(self, key: str, **kwargs: Any) -> str:
		lang_pack = self._load_language(self.language)
		fallback_pack = self._load_language("en")
		template = lang_pack.get(key) or fallback_pack.get(key) or key
		try:
			return template.format(**kwargs)
		except Exception:
			return template

