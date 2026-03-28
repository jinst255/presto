from __future__ import annotations

import json
from pathlib import Path

from config import AppConfig, load_config, save_config


def test_config_roundtrip(tmp_path: Path) -> None:
    config_path = tmp_path / "config.json"
    cfg = AppConfig(
        language="es",
        hotkey="<ctrl>+<shift>+space",
        backend="openai",
        local_model="medium",
        deepgram_api_key="dg-test",
        openai_api_key="oa-test",
        microphone_device="Mic 1",
        output_device="Speaker 1",
        history_retention_days=30,
        wizard_completed=True,
    )

    save_config(cfg, config_path)
    loaded = load_config(config_path)

    assert loaded.language == "es"
    assert loaded.hotkey == "<ctrl>+<shift>+space"
    assert loaded.backend == "openai"
    assert loaded.local_model == "medium"
    assert loaded.deepgram_api_key == "dg-test"
    assert loaded.openai_api_key == "oa-test"
    assert loaded.microphone_device == "Mic 1"
    assert loaded.output_device == "Speaker 1"
    assert loaded.history_retention_days == 30
    assert loaded.wizard_completed is True


def test_config_corrupt_file_falls_back_to_defaults(tmp_path: Path) -> None:
    config_path = tmp_path / "config.json"
    config_path.write_text("{not valid json", encoding="utf-8")

    loaded = load_config(config_path)
    assert isinstance(loaded, AppConfig)
    assert loaded.hotkey == "<ctrl>+<alt>+<space>"


def test_config_from_dict_merges_defaults() -> None:
    cfg = AppConfig.from_dict({"language": "es", "backend": "deepgram"})
    assert cfg.language == "es"
    assert cfg.backend == "deepgram"
    assert cfg.local_model == "small"


def test_save_config_writes_json_object(tmp_path: Path) -> None:
    config_path = tmp_path / "nested" / "config.json"
    cfg = AppConfig()
    save_config(cfg, config_path)

    payload = json.loads(config_path.read_text(encoding="utf-8"))
    assert isinstance(payload, dict)
    assert payload["hotkey"] == "<ctrl>+<alt>+<space>"
