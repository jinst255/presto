from __future__ import annotations

from pathlib import Path

import autostart


def test_linux_autostart_enable_disable(monkeypatch, tmp_path: Path) -> None:
    target = tmp_path / "presto.desktop"

    monkeypatch.setattr(autostart.platform, "system", lambda: "Linux")
    monkeypatch.setattr(autostart, "_linux_autostart_file", lambda: target)

    autostart.enable_autostart(command='"/usr/bin/python3" "/tmp/main.py"')
    assert target.exists()
    content = target.read_text(encoding="utf-8")
    assert "[Desktop Entry]" in content
    assert "Exec=\"/usr/bin/python3\" \"/tmp/main.py\"" in content

    assert autostart.is_autostart_enabled() is True

    autostart.disable_autostart()
    assert target.exists() is False
    assert autostart.is_autostart_enabled() is False
