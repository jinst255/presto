from __future__ import annotations

import threading
import platform
from collections.abc import Callable


DEFAULT_HOTKEY = "<ctrl>+<alt>+<space>"
DEFAULT_SETTINGS_HOTKEY = "<ctrl>+<alt>+s"

_TOKEN_ALIASES = {
	"ctrl": "<ctrl>",
	"control": "<ctrl>",
	"alt": "<alt>",
	"shift": "<shift>",
	"cmd": "<cmd>",
	"win": "<cmd>",
	"super": "<cmd>",
	"space": "<space>",
	"enter": "<enter>",
	"return": "<enter>",
	"tab": "<tab>",
	"esc": "<esc>",
	"escape": "<esc>",
	"backspace": "<backspace>",
	"delete": "<delete>",
	"up": "<up>",
	"down": "<down>",
	"left": "<left>",
	"right": "<right>",
	"period": ".",
	"dot": ".",
}


def normalize_hotkey(hotkey: str) -> str:
	raw = (hotkey or "").strip().lower().replace(" ", "")
	if not raw:
		return DEFAULT_HOTKEY

	parts = [part for part in raw.split("+") if part]
	if not parts:
		return DEFAULT_HOTKEY

	normalized: list[str] = []
	for part in parts:
		token = part
		if token.startswith("<") and token.endswith(">"):
			token = token[1:-1]

		mapped = _TOKEN_ALIASES.get(token)
		if mapped:
			normalized.append(mapped)
			continue

		if len(token) == 1 or token.startswith("f") and token[1:].isdigit():
			normalized.append(token)
			continue

		if token:
			normalized.append(token)

	if not normalized:
		return DEFAULT_HOTKEY

	return "+".join(normalized)


def _pretty_token(token: str) -> str:
	labels = {
		"<ctrl>": "Ctrl",
		"<alt>": "Alt",
		"<shift>": "Shift",
		"<cmd>": "Cmd",
		"<space>": "Space",
		"<enter>": "Enter",
		"<tab>": "Tab",
		"<esc>": "Esc",
		"<backspace>": "Backspace",
		"<delete>": "Delete",
		"<up>": "Up",
		"<down>": "Down",
		"<left>": "Left",
		"<right>": "Right",
	}
	if token in labels:
		return labels[token]
	if len(token) == 1:
		return token.upper()
	return token.replace("<", "").replace(">", "").title()


class HotkeyManager:
	def __init__(self, hotkey: str, on_toggle: Callable[[], None]) -> None:
		self.hotkey = normalize_hotkey(hotkey)
		self.on_toggle = on_toggle
		self.settings_hotkey = DEFAULT_SETTINGS_HOTKEY
		self.on_open_settings: Callable[[], None] | None = None
		self._listener = None
		self._lock = threading.Lock()

	def _build_listener(self, include_settings: bool = True):
		from pynput import keyboard

		combo = normalize_hotkey(self.hotkey)
		bindings: dict[str, Callable[[], None]] = {combo: self.on_toggle}

		if include_settings and self.on_open_settings is not None:
			settings_combo = normalize_hotkey(self.settings_hotkey)
			if settings_combo != combo:
				bindings[settings_combo] = self.on_open_settings

		return keyboard.GlobalHotKeys(bindings)

	def set_settings_callback(self, on_open_settings: Callable[[], None], settings_hotkey: str | None = None) -> None:
		with self._lock:
			self.on_open_settings = on_open_settings
			if settings_hotkey:
				self.settings_hotkey = normalize_hotkey(settings_hotkey)

			listener = self._listener
			if listener is not None:
				listener.stop()
				self._listener = None
				try:
					self._listener = self._build_listener(include_settings=True)
				except Exception:
					self._listener = self._build_listener(include_settings=False)
				self._listener.start()

	def start(self) -> None:
		with self._lock:
			if self._listener is not None:
				return
			try:
				self._listener = self._build_listener(include_settings=True)
			except Exception:
				try:
					self._listener = self._build_listener(include_settings=False)
				except Exception:
					self.hotkey = DEFAULT_HOTKEY
					self._listener = self._build_listener(include_settings=False)
			self._listener.start()

	def stop(self) -> None:
		with self._lock:
			if self._listener is not None:
				self._listener.stop()
				self._listener = None

	def update_hotkey(self, hotkey: str) -> None:
		with self._lock:
			listener = self._listener
			running = listener is not None
			if listener is not None:
				listener.stop()
				self._listener = None
			self.hotkey = normalize_hotkey(hotkey)
			if running:
				try:
					self._listener = self._build_listener(include_settings=True)
				except Exception:
					try:
						self._listener = self._build_listener(include_settings=False)
					except Exception:
						self.hotkey = DEFAULT_HOTKEY
						self._listener = self._build_listener(include_settings=False)
				self._listener.start()


def pretty_hotkey(hotkey: str) -> str:
	parts = normalize_hotkey(hotkey).split("+")
	return " + ".join(_pretty_token(part) for part in parts)


KNOWN_CONFLICTS = {
	"Linux": {
		"<ctrl>+<alt>+t": "Terminal",
		"<alt>+f4": "Window Manager",
		"<ctrl>+alt+left": "Workspace Navigation",
		"<ctrl>+alt+right": "Workspace Navigation",
	},
	"Windows": {
		"<ctrl>+<shift>+esc": "Task Manager",
		"<alt>+f4": "Windows Shell",
		"<ctrl>+<alt>+del": "Windows Security",
	},
}


def detect_hotkey_conflict(hotkey: str) -> str | None:
	def normalize(combo: str) -> str:
		return normalize_hotkey(combo)

	normalized = normalize(hotkey)
	system = platform.system()

	conflicts = KNOWN_CONFLICTS.get(system, {})
	for combo, app_name in conflicts.items():
		if normalized == normalize(combo):
			return app_name
	return None

