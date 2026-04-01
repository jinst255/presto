from __future__ import annotations

import types
from pathlib import Path

import numpy as np

import main
from config import AppConfig


class _DummyTray:
    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.states = []
        self.notifications = []
        self.active = None
        self.recent = []

    def set_active_model(self, backend, local_model):
        self.active = (backend, local_model)

    def set_recent_entries(self, entries):
        self.recent = entries

    def notify(self, message, title="Presto"):
        self.notifications.append((title, message))

    def set_state(self, state):
        self.states.append(state)

    def set_hotkey(self, hotkey):
        self.hotkey = hotkey

    def run(self):
        return None

    def stop(self):
        return None


class _DummyHotkey:
    def __init__(self, hotkey, on_toggle):
        self.hotkey = hotkey
        self.on_toggle = on_toggle

    def start(self):
        return None

    def stop(self):
        return None

    def update_hotkey(self, hotkey):
        self.hotkey = hotkey


class _DummyRecorder:
    def __init__(self, sample_rate=16000, channels=1):
        self.sample_rate = sample_rate
        self.channels = channels
        self._recording = False

    def start(self, device_name=None):
        self._recording = True

    def stop(self):
        self._recording = False
        return np.zeros(16000, dtype=np.float32), 16000

    def is_recording(self):
        return self._recording


class _DummyHistory:
    def __init__(self):
        self.entries = []

    def list_recent(self, limit=5):
        return self.entries[-limit:]

    def add_entry(self, text, backend_used, language, duration_seconds):
        self.entries.append(types.SimpleNamespace(text=text, backend_used=backend_used))

    def delete_older_than(self, days):
        return 0

    def clear_all(self):
        self.entries = []


def _build_app(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(main, "TrayManager", lambda **kwargs: _DummyTray(**kwargs))
    monkeypatch.setattr(main, "HotkeyManager", _DummyHotkey)
    monkeypatch.setattr(main, "AudioRecorder", _DummyRecorder)
    monkeypatch.setattr(main, "HistoryStore", lambda: _DummyHistory())
    monkeypatch.setattr(main, "list_cuda_devices", lambda: [])
    monkeypatch.setattr(main, "resolve_runtime_device", lambda mode: ("cpu", None))
    monkeypatch.setattr(main, "get_default_config_path", lambda: tmp_path / "config.json")
    monkeypatch.setattr(main, "load_config", lambda p: AppConfig())
    monkeypatch.setattr(main, "save_config", lambda *args, **kwargs: None)
    monkeypatch.setattr(main, "setup_logging", lambda level: tmp_path / "presto.log")
    monkeypatch.setattr(main, "enable_autostart", lambda *args, **kwargs: None)
    monkeypatch.setattr(main, "disable_autostart", lambda *args, **kwargs: None)
    return main.PrestoApp()


def test_transcribe_fallback_uses_local_when_primary_fails(monkeypatch, tmp_path: Path):
    app = _build_app(monkeypatch, tmp_path)

    class FailingBackend:
        def is_available(self):
            return True

        def transcribe(self, audio, sample_rate, language):
            raise RuntimeError("cloud failure")

    class LocalBackendOK:
        def is_available(self):
            return True

        def transcribe(self, audio, sample_rate, language):
            return "local text"

    def fake_build(name):
        return FailingBackend() if name == "openai" else LocalBackendOK()

    app.config.backend = "openai"
    monkeypatch.setattr(app, "_build_backend", fake_build)

    text, backend = app._transcribe_with_fallback(np.zeros(10, dtype=np.float32), 16000)
    assert text == "local text"
    assert backend == "local"


def test_process_recording_adds_history_and_notifies(monkeypatch, tmp_path: Path):
    app = _build_app(monkeypatch, tmp_path)

    monkeypatch.setattr(
        main,
        "deliver_text",
        lambda text, trailing_space=True, display_server="auto": types.SimpleNamespace(success=True, warning=None, method="type"),
    )
    monkeypatch.setattr(app, "_transcribe_with_fallback", lambda audio, sr: ("hello world", "local"))

    app._process_recording(np.zeros(16000, dtype=np.float32) + 0.2, 16000, 1.0)

    assert getattr(app.history, "entries")
    assert any("Transcription pasted" in msg for _, msg in getattr(app.tray, "notifications"))


def test_hotkey_toggle_debounces_rapid_repeat(monkeypatch, tmp_path: Path):
    app = _build_app(monkeypatch, tmp_path)

    toggles: list[str] = []

    def _start() -> None:
        toggles.append("start")

    monkeypatch.setattr(app, "start_recording", _start)
    monkeypatch.setattr(app.recorder, "is_recording", lambda: False)

    times = iter([100.0, 100.1])
    monkeypatch.setattr(main.time, "monotonic", lambda: next(times))

    app.on_hotkey_toggle()
    app.on_hotkey_toggle()

    assert toggles == ["start"]
