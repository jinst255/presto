from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from config import get_app_dir


@dataclass
class TranscriptEntry:
	id: int
	timestamp: str
	text: str
	backend_used: str | None
	language: str | None
	duration_seconds: float | None


class HistoryStore:
	def __init__(self, db_path: Path | None = None) -> None:
		self.db_path = db_path or (get_app_dir() / "history.db")
		self.db_path.parent.mkdir(parents=True, exist_ok=True)
		self._init_db()

	def _connect(self) -> sqlite3.Connection:
		return sqlite3.connect(self.db_path)

	def _init_db(self) -> None:
		with self._connect() as conn:
			conn.execute(
				"""
				CREATE TABLE IF NOT EXISTS transcriptions (
					id INTEGER PRIMARY KEY AUTOINCREMENT,
					timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
					text TEXT NOT NULL,
					backend_used TEXT,
					language TEXT,
					duration_seconds REAL
				)
				"""
			)
			conn.commit()

	def add_entry(
		self,
		text: str,
		backend_used: str | None,
		language: str | None,
		duration_seconds: float | None,
	) -> None:
		with self._connect() as conn:
			conn.execute(
				"""
				INSERT INTO transcriptions (text, backend_used, language, duration_seconds)
				VALUES (?, ?, ?, ?)
				""",
				(text, backend_used, language, duration_seconds),
			)
			conn.commit()

	def list_recent(self, limit: int = 5) -> list[TranscriptEntry]:
		with self._connect() as conn:
			rows = conn.execute(
				"""
				SELECT id, timestamp, text, backend_used, language, duration_seconds
				FROM transcriptions
				ORDER BY timestamp DESC
				LIMIT ?
				""",
				(limit,),
			).fetchall()
		return [TranscriptEntry(*row) for row in rows]

	def search(self, query: str, limit: int = 500) -> list[TranscriptEntry]:
		pattern = f"%{query}%"
		with self._connect() as conn:
			rows = conn.execute(
				"""
				SELECT id, timestamp, text, backend_used, language, duration_seconds
				FROM transcriptions
				WHERE text LIKE ?
				ORDER BY timestamp DESC
				LIMIT ?
				""",
				(pattern, limit),
			).fetchall()
		return [TranscriptEntry(*row) for row in rows]

	def list_all(self, limit: int = 1000) -> list[TranscriptEntry]:
		with self._connect() as conn:
			rows = conn.execute(
				"""
				SELECT id, timestamp, text, backend_used, language, duration_seconds
				FROM transcriptions
				ORDER BY timestamp DESC
				LIMIT ?
				""",
				(limit,),
			).fetchall()
		return [TranscriptEntry(*row) for row in rows]

	def clear_all(self) -> None:
		with self._connect() as conn:
			conn.execute("DELETE FROM transcriptions")
			conn.commit()

	def delete_older_than(self, days: int) -> int:
		cutoff = datetime.now(UTC) - timedelta(days=days)
		cutoff_str = cutoff.strftime("%Y-%m-%d %H:%M:%S")
		with self._connect() as conn:
			cursor = conn.execute(
				"DELETE FROM transcriptions WHERE timestamp < ?",
				(cutoff_str,),
			)
			conn.commit()
			return cursor.rowcount

