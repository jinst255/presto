from __future__ import annotations

import hotkey


def test_hotkey_conflict_detected_on_linux(monkeypatch) -> None:
    monkeypatch.setattr(hotkey.platform, "system", lambda: "Linux")
    conflict = hotkey.detect_hotkey_conflict("<ctrl>+<alt>+t")
    assert conflict == "Terminal"


def test_hotkey_conflict_none(monkeypatch) -> None:
    monkeypatch.setattr(hotkey.platform, "system", lambda: "Linux")
    conflict = hotkey.detect_hotkey_conflict("<ctrl>+<alt>+space")
    assert conflict is None
