from __future__ import annotations

import platform
import sys
from pathlib import Path


def _linux_autostart_file() -> Path:
    return Path.home() / ".config" / "autostart" / "presto.desktop"


def _app_command() -> str:
    script = Path(__file__).resolve().parent / "main.py"
    return f'"{sys.executable}" "{script}"'


def enable_autostart(command: str | None = None) -> None:
    cmd = command or _app_command()
    system = platform.system()

    if system == "Linux":
        target = _linux_autostart_file()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            "\n".join(
                [
                    "[Desktop Entry]",
                    "Type=Application",
                    "Name=Presto",
                    f"Exec={cmd}",
                    "X-GNOME-Autostart-enabled=true",
                    "Terminal=false",
                ]
            )
            + "\n",
            encoding="utf-8",
        )
        return

    if system == "Windows":
        winreg = __import__("winreg")
        open_key = getattr(winreg, "OpenKey")
        hkey_current_user = getattr(winreg, "HKEY_CURRENT_USER")
        key_set_value = getattr(winreg, "KEY_SET_VALUE")
        set_value_ex = getattr(winreg, "SetValueEx")
        reg_sz = getattr(winreg, "REG_SZ")
        close_key = getattr(winreg, "CloseKey")

        key = open_key(
            hkey_current_user,
            r"Software\\Microsoft\\Windows\\CurrentVersion\\Run",
            0,
            key_set_value,
        )
        try:
            set_value_ex(key, "Presto", 0, reg_sz, cmd)
        finally:
            close_key(key)


def disable_autostart() -> None:
    system = platform.system()

    if system == "Linux":
        _linux_autostart_file().unlink(missing_ok=True)
        return

    if system == "Windows":
        winreg = __import__("winreg")
        open_key = getattr(winreg, "OpenKey")
        hkey_current_user = getattr(winreg, "HKEY_CURRENT_USER")
        key_set_value = getattr(winreg, "KEY_SET_VALUE")
        delete_value = getattr(winreg, "DeleteValue")
        close_key = getattr(winreg, "CloseKey")

        key = open_key(
            hkey_current_user,
            r"Software\\Microsoft\\Windows\\CurrentVersion\\Run",
            0,
            key_set_value,
        )
        try:
            try:
                delete_value(key, "Presto")
            except FileNotFoundError:
                pass
        finally:
            close_key(key)


def is_autostart_enabled() -> bool:
    system = platform.system()

    if system == "Linux":
        return _linux_autostart_file().exists()

    if system == "Windows":
        winreg = __import__("winreg")
        open_key = getattr(winreg, "OpenKey")
        hkey_current_user = getattr(winreg, "HKEY_CURRENT_USER")
        key_read = getattr(winreg, "KEY_READ")
        query_value_ex = getattr(winreg, "QueryValueEx")
        close_key = getattr(winreg, "CloseKey")

        key = open_key(
            hkey_current_user,
            r"Software\\Microsoft\\Windows\\CurrentVersion\\Run",
            0,
            key_read,
        )
        try:
            try:
                query_value_ex(key, "Presto")
                return True
            except FileNotFoundError:
                return False
        finally:
            close_key(key)

    return False
