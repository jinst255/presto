from __future__ import annotations

import datetime as dt
import logging
import threading
from collections.abc import Callable
from pathlib import Path

import pystray
from PIL import Image, ImageDraw

from history import TranscriptEntry
from ui_theme import apply_theme


class TrayManager:
	def __init__(
		self,
		i18n,
		hotkey: str,
		on_toggle_recording: Callable[[], None],
		on_open_settings: Callable[[], None],
		on_open_history: Callable[[], None],
		on_quit: Callable[[], None],
		on_select_model: Callable[[str, str], None],
		on_force_cpu_mode: Callable[[], None],
	) -> None:
		self.i18n = i18n
		self.hotkey = hotkey
		self.on_toggle_recording = on_toggle_recording
		self.on_open_settings = on_open_settings
		self.on_open_history = on_open_history
		self.on_quit = on_quit
		self.on_select_model = on_select_model
		self.on_force_cpu_mode = on_force_cpu_mode

		self.state = "idle"
		self.active_backend = "local"
		self.active_local_model = "small"
		self.recent_entries: list[TranscriptEntry] = []
		self._lock = threading.Lock()
		self._logger = logging.getLogger("presto.tray")

		self.icon = pystray.Icon(
			"presto",
			self._load_icon_asset() or self._build_icon_image("idle"),
			title=self._tooltip_text(),
			menu=self._build_menu(),
		)
		if not getattr(self.icon, "HAS_MENU", True):
			self.icon.menu = self._build_click_fallback_menu()

	def _load_icon_asset(self) -> Image.Image | None:
		asset_path = Path(__file__).resolve().parent / "assets" / "presto_tray.png"
		if not asset_path.exists():
			return None
		try:
			return Image.open(asset_path).convert("RGBA")
		except Exception:
			self._logger.exception("Failed to load tray icon asset")
			return None

	def _action(self, fn: Callable[[], None]) -> Callable[[pystray.Icon, pystray.MenuItem], None]:
		def wrapped(_icon, _item):
			try:
				fn()
			except Exception:
				self._logger.exception("Tray action failed")
				self._notify_internal("Tray action failed. Run 'python main.py --settings' to open Settings.")

		return wrapped

	def _state_color(self, state: str) -> tuple[int, int, int]:
		if state == "recording":
			return (220, 55, 55)
		if state == "transcribing":
			return (235, 191, 53)
		if state == "error":
			return (128, 128, 128)
		return (60, 156, 94)

	def _build_icon_image(self, state: str) -> Image.Image:
		size = 64
		image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
		draw = ImageDraw.Draw(image)
		color = self._state_color(state)

		draw.rounded_rectangle((8, 8, 56, 56), radius=12, fill=(32, 38, 47, 235), outline=(245, 245, 245, 170), width=2)
		draw.ellipse((21, 14, 43, 36), fill=color)
		draw.rounded_rectangle((27, 34, 37, 47), radius=4, fill=color)
		draw.rectangle((22, 48, 42, 51), fill=(220, 220, 220, 255))
		return image

	def _truncate(self, text: str, limit: int = 42) -> str:
		if len(text) <= limit:
			return text
		return text[: limit - 3] + "..."

	def _relative_time(self, timestamp: str) -> str:
		try:
			ts = dt.datetime.strptime(timestamp, "%Y-%m-%d %H:%M:%S")
		except Exception:
			return ""
		delta = dt.datetime.utcnow() - ts
		sec = int(delta.total_seconds())
		if sec < 60:
			return "just now"
		if sec < 3600:
			return f"{sec // 60} min ago"
		if sec < 86400:
			return f"{sec // 3600} hr ago"
		return "yesterday" if sec < 172800 else f"{sec // 86400} days ago"

	def _tooltip_text(self) -> str:
		if self.state == "recording":
			return self.i18n.t("tray.tooltip.recording", hotkey=self.hotkey)
		if self.state == "transcribing":
			return self.i18n.t("tray.tooltip.transcribing")
		return self.i18n.t("tray.tooltip.idle", hotkey=self.hotkey)

	def _local_model_label(self, model: str) -> str:
		labels = {
			"base": self.i18n.t("model.quick.name"),
			"small": self.i18n.t("model.balanced.name"),
			"medium": self.i18n.t("model.accurate.name"),
			"large-v3": self.i18n.t("model.best.name"),
		}
		return labels.get(model, model)

	def _active_model_label(self) -> str:
		if self.active_backend == "local":
			return self._local_model_label(self.active_local_model)
		if self.active_backend == "deepgram":
			return self.i18n.t("model.fast_cloud.name")
		return self.i18n.t("model.accurate_cloud.name")

	def _build_recent_menu(self) -> pystray.Menu:
		if not self.recent_entries:
			return pystray.Menu(
				pystray.MenuItem("(empty)", self._action(lambda: None), enabled=False),
				pystray.MenuItem(
					self.i18n.t("tray.menu.view_all"),
					self._action(self.on_open_history),
				),
			)

		items: list[pystray.MenuItem] = []
		for entry in self.recent_entries[:5]:
			short = self._truncate(entry.text)
			when = self._relative_time(entry.timestamp)
			label = f'"{short}" - {when}' if when else f'"{short}"'
			items.append(pystray.MenuItem(label, self._action(lambda: None), enabled=False))

		items.append(pystray.Menu.SEPARATOR)
		items.append(
			pystray.MenuItem(
				self.i18n.t("tray.menu.view_all"),
				self._action(self.on_open_history),
			)
		)
		return pystray.Menu(*items)

	def _build_menu(self) -> pystray.Menu:
		local_menu = pystray.Menu(
			pystray.MenuItem(
				self.i18n.t("model.quick.name"),
				self._action(lambda: self.on_select_model("local", "base")),
				checked=lambda item: self.active_backend == "local" and self.active_local_model == "base",
				radio=True,
			),
			pystray.MenuItem(
				self.i18n.t("model.balanced.name"),
				self._action(lambda: self.on_select_model("local", "small")),
				checked=lambda item: self.active_backend == "local" and self.active_local_model == "small",
				radio=True,
			),
			pystray.MenuItem(
				self.i18n.t("model.accurate.name"),
				self._action(lambda: self.on_select_model("local", "medium")),
				checked=lambda item: self.active_backend == "local" and self.active_local_model == "medium",
				radio=True,
			),
			pystray.MenuItem(
				self.i18n.t("model.best.name"),
				self._action(lambda: self.on_select_model("local", "large-v3")),
				checked=lambda item: self.active_backend == "local" and self.active_local_model == "large-v3",
				radio=True,
			),
			pystray.Menu.SEPARATOR,
			pystray.MenuItem(
				self.i18n.t("tray.menu.force_cpu"),
				self._action(self.on_force_cpu_mode),
			),
		)

		model_menu = pystray.Menu(
			pystray.MenuItem("On My Computer", local_menu),
			pystray.Menu.SEPARATOR,
			pystray.MenuItem(
				self.i18n.t("model.fast_cloud.name"),
				self._action(lambda: self.on_select_model("deepgram", "small")),
				checked=lambda item: self.active_backend == "deepgram",
				radio=True,
			),
			pystray.MenuItem(
				self.i18n.t("model.accurate_cloud.name"),
				self._action(lambda: self.on_select_model("openai", "small")),
				checked=lambda item: self.active_backend == "openai",
				radio=True,
			),
		)

		entries: list[pystray.MenuItem] = []
		if self.state == "recording":
			entries.append(
				pystray.MenuItem(
					self.i18n.t("tray.menu.recording_active", hotkey=self.hotkey),
					self._action(lambda: None),
					enabled=False,
				)
			)
			entries.append(pystray.Menu.SEPARATOR)

		entries.extend(
			[
				pystray.MenuItem(
					self.i18n.t("tray.menu.model_label", model_name=self._active_model_label()),
					model_menu,
				),
				pystray.Menu.SEPARATOR,
				pystray.MenuItem(
					self.i18n.t("tray.menu.recent_transcriptions"),
					self._build_recent_menu(),
				),
				pystray.Menu.SEPARATOR,
				pystray.MenuItem(
					self.i18n.t("tray.menu.settings"),
					self._action(self.on_open_settings),
					default=True,
				),
				pystray.Menu.SEPARATOR,
				pystray.MenuItem(self.i18n.t("tray.menu.quit"), self._action(self.on_quit)),
			]
		)
		return pystray.Menu(*entries)

	def _build_click_fallback_menu(self) -> pystray.Menu:
		return pystray.Menu(
			pystray.MenuItem(
				self.i18n.t("tray.menu.settings"),
				self._action(self.on_open_settings),
				default=True,
			),
			pystray.MenuItem(self.i18n.t("tray.menu.quit"), self._action(self.on_quit)),
		)

	def _refresh(self) -> None:
		with self._lock:
			self.icon.icon = self._build_icon_image(self.state)
			self.icon.title = self._tooltip_text()
			if getattr(self.icon, "HAS_MENU", True):
				self.icon.menu = self._build_menu()
			else:
				self.icon.menu = self._build_click_fallback_menu()
			try:
				self.icon.update_menu()
			except Exception:
				pass

	def set_hotkey(self, hotkey: str) -> None:
		self.hotkey = hotkey
		self._refresh()

	def set_state(self, state: str) -> None:
		self.state = state
		self._refresh()

	def set_active_model(self, backend: str, local_model: str) -> None:
		self.active_backend = backend
		self.active_local_model = local_model
		self._refresh()

	def set_recent_entries(self, entries: list[TranscriptEntry]) -> None:
		self.recent_entries = entries
		self._refresh()

	def notify(self, message: str, title: str = "Presto") -> None:
		self._notify_internal(message, title)

	def _notify_internal(self, message: str, title: str = "Presto") -> None:
		try:
			self.icon.notify(message, title)
		except Exception:
			pass

	def notify_with_action(
		self,
		message: str,
		action_label: str,
		action_callback: Callable[[], None],
		title: str = "Presto",
	) -> None:
		self._notify_internal(message, title)

		def _show_action_dialog() -> None:
			try:
				import tkinter as tk
				from tkinter import ttk

				root = tk.Tk()
				apply_theme(root)
				root.title(title)
				root.geometry("460x140")
				frame = ttk.Frame(root, padding=12)
				frame.pack(fill=tk.BOTH, expand=True)
				ttk.Label(frame, text=message, wraplength=420, justify=tk.LEFT).pack(anchor=tk.W, pady=(0, 10))

				buttons = ttk.Frame(frame)
				buttons.pack(fill=tk.X)

				def run_action() -> None:
					action_callback()
					root.destroy()

				ttk.Button(buttons, text="Dismiss", command=root.destroy).pack(side=tk.RIGHT)
				ttk.Button(buttons, text=action_label, style="Primary.TButton", command=run_action).pack(side=tk.RIGHT, padx=(0, 8))
				root.mainloop()
			except Exception:
				pass

		threading.Thread(target=_show_action_dialog, daemon=True).start()

	def run(self) -> None:
		if not getattr(self.icon, "HAS_MENU", True):
			self._logger.warning("System tray backend reports no menu support")
			self._notify_internal("Tray menu is limited on this desktop. Click the tray icon or press Ctrl+Alt+S to open Settings.")
		self.icon.run()

	def stop(self) -> None:
		self.icon.stop()

