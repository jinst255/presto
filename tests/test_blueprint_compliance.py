from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_required_file_structure_exists() -> None:
    required = [
        "main.py",
        "config.py",
        "hotkey.py",
        "recorder.py",
        "vad.py",
        "paste.py",
        "tray.py",
        "history.py",
        "gpu.py",
        "logger.py",
        "i18n.py",
        "wizard.py",
        "settings_window.py",
        "history_window.py",
        "backends/base.py",
        "backends/local.py",
        "backends/deepgram.py",
        "backends/openai.py",
        "audio/beep.py",
        "strings/en.json",
        "strings/es.json",
        "config.example.json",
        "requirements.txt",
        "build/build_linux.sh",
        "build/build_windows.bat",
        ".github/workflows/release.yml",
        ".gitignore",
        "LICENSE",
        "README.md",
        "CONTRIBUTING.md",
    ]
    missing = [p for p in required if not (ROOT / p).exists()]
    assert not missing, f"Missing required files: {missing}"


def test_gitignore_has_secret_and_model_protection() -> None:
    content = _read(".gitignore")
    assert "config.json" in content
    assert ".env" in content
    assert "models/" in content


def test_contributing_has_api_key_warning() -> None:
    content = _read("CONTRIBUTING.md")
    assert "NEVER commit your API keys" in content


def test_requirements_include_blueprint_dependencies() -> None:
    req = _read("requirements.txt")
    expected = [
        "faster-whisper",
        "torch",
        "sounddevice",
        "numpy",
        "pynput",
        "pystray",
        "pillow",
        "pyperclip",
        "pyautogui",
        "silero-vad",
        "deepgram-sdk",
        "openai",
        "pyinstaller",
    ]
    for dep in expected:
        assert dep in req


def test_config_example_has_placeholder_keys() -> None:
    payload = json.loads(_read("config.example.json"))
    assert payload["deepgram_api_key"] == "YOUR_DEEPGRAM_API_KEY_HERE"
    assert payload["openai_api_key"] == "YOUR_OPENAI_API_KEY_HERE"


def test_strings_files_are_valid_json_and_have_core_keys() -> None:
    en = json.loads(_read("strings/en.json"))
    es = json.loads(_read("strings/es.json"))
    keys = [
        "settings.title",
        "tray.tooltip.idle",
        "tray.menu.settings",
        "notif.transcribed",
        "wizard.welcome.title",
        "wizard.download.title",
        "wizard.download.body",
        "model.best.warning",
    ]
    for key in keys:
        assert key in en
        assert key in es
