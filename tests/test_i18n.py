from __future__ import annotations

from pathlib import Path

from i18n import I18N


def test_i18n_loads_english_and_formats() -> None:
    i18n = I18N(base_dir=Path(__file__).resolve().parents[1], language="en")
    text = i18n.t("tray.tooltip.idle", hotkey="Ctrl + Alt + Space")
    assert "Presto" in text
    assert "Ctrl + Alt + Space" in text


def test_i18n_falls_back_for_unknown_language() -> None:
    i18n = I18N(base_dir=Path(__file__).resolve().parents[1], language="zz")
    assert i18n.language == "en"
    assert i18n.t("settings.title") == "Presto Settings"


def test_i18n_missing_key_returns_key() -> None:
    i18n = I18N(base_dir=Path(__file__).resolve().parents[1], language="en")
    assert i18n.t("missing.key.example") == "missing.key.example"
