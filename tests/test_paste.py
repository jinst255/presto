from __future__ import annotations

import paste


def test_linux_short_text_prefers_direct_type(monkeypatch) -> None:
    monkeypatch.setattr(paste.platform, "system", lambda: "Linux")
    monkeypatch.setattr(paste.pyperclip, "copy", lambda text: None)

    called = {"type": 0, "paste": 0}

    def fake_type(text, display_server="auto"):
        called["type"] += 1
        return paste.DeliveryResult(True, "type")

    def fake_paste(display_server="auto"):
        called["paste"] += 1
        return paste.DeliveryResult(True, "clipboard")

    monkeypatch.setattr(paste, "_type_linux", fake_type)
    monkeypatch.setattr(paste, "_paste_linux_clipboard", fake_paste)

    result = paste.deliver_text("hello", trailing_space=True, direct_type_threshold=100)
    assert result.success is True
    assert result.method == "type"
    assert called["type"] == 1
    assert called["paste"] == 0


def test_linux_short_text_falls_back_to_clipboard(monkeypatch) -> None:
    monkeypatch.setattr(paste.platform, "system", lambda: "Linux")
    monkeypatch.setattr(paste.pyperclip, "copy", lambda text: None)

    monkeypatch.setattr(paste, "_type_linux", lambda text, display_server="auto": paste.DeliveryResult(False, "type", "x"))
    monkeypatch.setattr(paste, "_paste_linux_clipboard", lambda display_server="auto": paste.DeliveryResult(True, "clipboard"))

    result = paste.deliver_text("hello")
    assert result.success is True
    assert result.method == "clipboard"


def test_windows_long_text_uses_clipboard(monkeypatch) -> None:
    monkeypatch.setattr(paste.platform, "system", lambda: "Windows")
    monkeypatch.setattr(paste.pyperclip, "copy", lambda text: None)
    monkeypatch.setattr(paste, "_paste_windows_clipboard", lambda: paste.DeliveryResult(True, "clipboard"))

    result = paste.deliver_text("x" * 200)
    assert result.success is True
    assert result.method == "clipboard"


def test_clipboard_failure_returns_error(monkeypatch) -> None:
    monkeypatch.setattr(paste.platform, "system", lambda: "Linux")

    class FakeClipError(Exception):
        pass

    monkeypatch.setattr(paste.pyperclip, "PyperclipException", FakeClipError)

    def fail_copy(text):
        raise FakeClipError("copy failed")

    monkeypatch.setattr(paste.pyperclip, "copy", fail_copy)
    result = paste.deliver_text("text")

    assert result.success is False
    assert "copy failed" in (result.warning or "")
