from __future__ import annotations

import os
import platform
import shutil
import subprocess
from dataclasses import dataclass

import pyperclip


@dataclass
class DeliveryResult:
	success: bool
	method: str
	warning: str | None = None
	error_code: str | None = None


def _run_command(args: list[str]) -> tuple[bool, str | None]:
	try:
		subprocess.run(args, check=True)
		return True, None
	except FileNotFoundError:
		return False, f"Missing command: {args[0]}"
	except subprocess.CalledProcessError:
		return False, f"Command failed: {' '.join(args)}"


def _linux_display_server(display_server: str = "auto") -> str:
	override = (display_server or "auto").lower().strip()
	if override in {"x11", "wayland"}:
		return override

	if os.environ.get("WAYLAND_DISPLAY"):
		return "wayland"
	return "x11"


def _paste_linux_clipboard(display_server: str = "auto") -> DeliveryResult:
	display = _linux_display_server(display_server)
	if display == "wayland":
		# Wayland clipboard paste simulation is not portable; type clipboard content instead.
		return _type_linux(pyperclip.paste(), display_server=display_server)

	if not shutil.which("xdotool"):
		return DeliveryResult(False, "clipboard", "xdotool is not installed", error_code="missing_xdotool")
	ok, warning = _run_command(["xdotool", "key", "--clearmodifiers", "ctrl+v"])
	return DeliveryResult(ok, "clipboard", warning, None if ok else "paste_failed")


def _type_linux(text: str, display_server: str = "auto") -> DeliveryResult:
	display = _linux_display_server(display_server)
	if display == "wayland":
		if not shutil.which("wtype"):
			return DeliveryResult(False, "type", "wtype is not installed", error_code="missing_wtype")
		ok, warning = _run_command(["wtype", "--", text])
		return DeliveryResult(ok, "type", warning, None if ok else "type_failed")

	if not shutil.which("xdotool"):
		return DeliveryResult(False, "type", "xdotool is not installed", error_code="missing_xdotool")
	ok, warning = _run_command(["xdotool", "type", "--clearmodifiers", "--delay", "0", text])
	return DeliveryResult(ok, "type", warning, None if ok else "type_failed")


def _paste_windows_clipboard() -> DeliveryResult:
	try:
		import pyautogui

		pyautogui.hotkey("ctrl", "v")
		return DeliveryResult(True, "clipboard")
	except Exception as exc:
		return DeliveryResult(False, "clipboard", str(exc), error_code="paste_failed")


def _type_windows(text: str) -> DeliveryResult:
	try:
		import pyautogui

		pyautogui.write(text, interval=0)
		return DeliveryResult(True, "type")
	except Exception as exc:
		return DeliveryResult(False, "type", str(exc), error_code="type_failed")


def deliver_text(
	text: str,
	trailing_space: bool = True,
	direct_type_threshold: int = 100,
	display_server: str = "auto",
) -> DeliveryResult:
	if not text:
		return DeliveryResult(False, "none", "No text to deliver", error_code="empty_text")

	payload = text + (" " if trailing_space else "")
	try:
		pyperclip.copy(payload)
	except pyperclip.PyperclipException as exc:
		return DeliveryResult(False, "clipboard", str(exc), error_code="clipboard_unavailable")

	system = platform.system()
	is_short = len(payload) < direct_type_threshold
	if system == "Linux":
		if is_short:
			result = _type_linux(payload, display_server=display_server)
			if result.success:
				return result
		return _paste_linux_clipboard(display_server=display_server)

	if system == "Windows":
		if is_short:
			result = _type_windows(payload)
			if result.success:
				return result
		return _paste_windows_clipboard()

	# Fallback for unsupported platforms: clipboard only.
	return DeliveryResult(True, "clipboard", "Copied to clipboard; manual paste may be needed")

