from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

from history import HistoryStore


def test_history_add_list_search_clear(tmp_path: Path) -> None:
    db_path = tmp_path / "history.db"
    store = HistoryStore(db_path)

    store.add_entry("hello world", "local", "en", 1.2)
    store.add_entry("hola mundo", "openai", "es", 0.8)

    recent = store.list_recent(limit=5)
    assert len(recent) == 2
    assert recent[0].text in {"hello world", "hola mundo"}

    matches = store.search("hola")
    assert len(matches) == 1
    assert matches[0].text == "hola mundo"

    store.clear_all()
    assert store.list_all() == []


def test_history_delete_older_than(tmp_path: Path) -> None:
    db_path = tmp_path / "history.db"
    store = HistoryStore(db_path)
    store.add_entry("fresh", "local", "en", 0.5)

    old_ts = (datetime.now(UTC) - timedelta(days=20)).strftime("%Y-%m-%d %H:%M:%S")
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "INSERT INTO transcriptions (timestamp, text, backend_used, language, duration_seconds) VALUES (?, ?, ?, ?, ?)",
            (old_ts, "old", "local", "en", 1.0),
        )
        conn.commit()

    deleted = store.delete_older_than(7)
    assert deleted >= 1

    texts = [e.text for e in store.list_all(limit=10)]
    assert "old" not in texts
    assert "fresh" in texts
