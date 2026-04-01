from __future__ import annotations

import argparse
import config as config_module
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

import numpy as np

from audio.beep import play_start_beep, play_stop_beep
from autostart import disable_autostart, enable_autostart
from backends.base import BaseBackend
from backends.deepgram import DeepgramBackend
from backends.local import LocalBackend
from backends.openai import OpenAIBackend
from config import AppConfig, get_app_dir, get_default_config_path, load_config, save_config
from formatting import format_transcript
from gpu import list_cuda_devices, resolve_runtime_device
from history import HistoryStore
from history_window import HistoryWindow
from hotkey import HotkeyManager, normalize_hotkey, pretty_hotkey
from i18n import I18N
from logger import open_log_file, setup_logging
from paste import deliver_text
from recorder import AudioRecorder
from settings_window import SettingsWindow
from tray import TrayManager
from uninstall_window import show_uninstall_dialog
from vad import has_voice_activity, trim_trailing_silence
from wizard import SetupWizard


class PrestoApp:
	def __init__(self) -> None:
		self.config_path = get_default_config_path()
		self.config = load_config(self.config_path)
		normalized_hotkey = normalize_hotkey(self.config.hotkey)
		if normalized_hotkey != self.config.hotkey:
			self.config.hotkey = normalized_hotkey
			save_config(self.config, self.config_path)
		self.log_path = setup_logging(self.config.log_level)
		self.logger = logging.getLogger("presto")

		self.i18n = I18N(base_dir=Path(__file__).resolve().parent, language=self.config.language)
		self.history = HistoryStore()
		self.recorder = AudioRecorder(sample_rate=16000, channels=1)
		self.gpu_devices = list_cuda_devices()

		self.device, self.device_index = resolve_runtime_device(self.config.gpu_mode)
		self._backend_lock = threading.Lock()
		self._local_backend: LocalBackend | None = None
		self._vad_stop_event = threading.Event()
		self._vad_monitor_thread: threading.Thread | None = None
		self._last_hotkey_toggle_at = 0.0
		self._hotkey_toggle_debounce_seconds = 0.45

		self.hotkey_manager = HotkeyManager(self.config.hotkey, self.on_hotkey_toggle)
		if hasattr(self.hotkey_manager, "set_settings_callback"):
			self.hotkey_manager.set_settings_callback(self.open_settings_from_tray)
		self.tray = TrayManager(
			i18n=self.i18n,
			hotkey=pretty_hotkey(self.config.hotkey),
			on_toggle_recording=self.on_hotkey_toggle,
			on_open_settings=self.open_settings_from_tray,
			on_open_history=self.open_history_from_tray,
			on_quit=self.quit,
			on_select_model=self.on_select_model,
			on_force_cpu_mode=self.force_cpu_mode,
		)
		self.tray.set_active_model(self.config.backend, self.config.local_model)
		self.tray.set_recent_entries(self.history.list_recent())
		self._sync_autostart(self.config.autostart)

		self._is_quitting = False

	def _sync_autostart(self, enabled: bool) -> None:
		try:
			if enabled:
				enable_autostart()
			else:
				disable_autostart()
		except Exception:
			self.logger.exception("Autostart sync failed")

	def _next_smaller_model(self, model_name: str) -> str | None:
		order = ["base", "small", "medium", "large-v3"]
		if model_name not in order:
			return None
		idx = order.index(model_name)
		if idx <= 0:
			return None
		return order[idx - 1]

	def _classify_cloud_error(self, backend_name: str, exc: Exception) -> str:
		msg = str(exc).lower()
		provider = "Deepgram" if backend_name == "deepgram" else "OpenAI"
		if any(token in msg for token in ["timeout", "timed out", "network", "connection", "dns", "unreachable"]):
			self.tray.notify(self.i18n.t("notif.no_internet", provider=provider))
			return "network"
		if "rate limit" in msg or "429" in msg:
			self.tray.notify(self.i18n.t("notif.api_rate_limit"))
			return "rate_limit"
		if any(token in msg for token in ["api key", "unauthorized", "401", "403", "forbidden"]):
			self.tray.notify(self.i18n.t("notif.api_key_invalid"))
			return "invalid_key"
		return "generic"

	def _ensure_local_backend(self) -> LocalBackend:
		with self._backend_lock:
			if self._local_backend is None:
				self._local_backend = LocalBackend(
					model_name=self.config.local_model,
					device=self.device,
					device_index=self.device_index,
					initial_prompt=self.config.whisper_prompt,
				)
			return self._local_backend

	def _reset_local_backend(self) -> None:
		with self._backend_lock:
			self._local_backend = None

	def _build_backend(self, backend_name: str) -> BaseBackend:
		if backend_name == "local":
			return self._ensure_local_backend()
		if backend_name == "deepgram":
			return DeepgramBackend(api_key=self.config.deepgram_api_key)
		if backend_name == "openai":
			return OpenAIBackend(api_key=self.config.openai_api_key)
		raise ValueError(f"Unknown backend: {backend_name}")

	def _transcribe_with_fallback(self, audio: np.ndarray, sample_rate: int) -> tuple[str, str]:
		backend_order = [self.config.backend]
		if self.config.backend != "local":
			backend_order.append("local")

		last_error: Exception | None = None
		for backend_name in backend_order:
			backend = self._build_backend(backend_name)
			if not backend.is_available():
				last_error = RuntimeError(f"Backend not available: {backend_name}")
				if backend_name in {"deepgram", "openai"}:
					self.tray.notify(self.i18n.t("notif.no_api_key"))
				continue

			try:
				text = backend.transcribe(audio, sample_rate, self.config.transcription_language)
				return text, backend_name
			except Exception as exc:
				last_error = exc
				self.logger.exception("Backend failed: %s", backend_name)

				if backend_name in {"deepgram", "openai"}:
					self._classify_cloud_error(backend_name, exc)
					continue

				if backend_name == "local":
					msg = str(exc).lower()
					if "memory" in msg and "cuda" in msg:
						smaller = self._next_smaller_model(self.config.local_model)
						if smaller:
							self.config.local_model = smaller
							save_config(self.config, self.config_path)
							self._reset_local_backend()
							self.tray.set_active_model(self.config.backend, self.config.local_model)
							self.tray.notify(self.i18n.t("notif.gpu_fallback"))
							try:
								fallback_backend = self._build_backend("local")
								text = fallback_backend.transcribe(audio, sample_rate, self.config.transcription_language)
								return text, "local"
							except Exception:
								self.logger.exception("Smaller-model fallback failed")

		if last_error is not None:
			raise last_error
		raise RuntimeError("No backend available")

	def on_hotkey_toggle(self) -> None:
		try:
			now = time.monotonic()
			if now - self._last_hotkey_toggle_at < self._hotkey_toggle_debounce_seconds:
				return
			self._last_hotkey_toggle_at = now

			if self.recorder.is_recording():
				self.stop_recording()
			else:
				self.start_recording()
		except Exception:
			self.logger.exception("Hotkey toggle failed")
			self.tray.set_state("error")

	def start_recording(self) -> None:
		if self.config.beep_start:
			try:
				play_start_beep(output_device_name=self.config.output_device)
			except Exception:
				self.logger.exception("Failed to play start beep")

		try:
			self.recorder.start(device_name=self.config.microphone_device)
		except Exception as exc:
			self.logger.exception("No microphone or failed to start recorder")
			if "sample rate" in str(exc).lower():
				self.tray.notify(self.i18n.t("notif.mic_sample_rate"))
			else:
				self.tray.notify(self.i18n.t("notif.no_mic"))
			self.tray.set_state("error")
			raise RuntimeError("Recorder start failed") from exc

		if self.config.backend == "local":
			self._start_vad_auto_stop_monitor()

		self.tray.set_state("recording")

	def _start_vad_auto_stop_monitor(self) -> None:
		self._vad_stop_event.clear()

		def _monitor() -> None:
			speech_detected = False
			speech_started_at: float | None = None
			silent_windows = 0
			silence_threshold = 0.004
			speech_start_threshold = 0.015
			window_seconds = 0.35
			silence_windows_required = 6
			min_recording_seconds_before_autostop = 2.0
			min_speech_seconds_before_autostop = 0.35
			recording_started_at = time.monotonic()

			while self.recorder.is_recording() and not self._vad_stop_event.is_set():
				audio, sample_rate = self.recorder.get_audio_snapshot()
				if audio.size == 0:
					time.sleep(0.15)
					continue

				now = time.monotonic()
				elapsed = now - recording_started_at

				max_amp = float(np.max(np.abs(audio)))
				if max_amp >= speech_start_threshold:
					if not speech_detected:
						speech_started_at = now
					speech_detected = True

				recent_count = max(1, int(sample_rate * window_seconds))
				recent = audio[-recent_count:]
				recent_amp = float(np.max(np.abs(recent))) if recent.size else 0.0

				if not speech_detected or elapsed < min_recording_seconds_before_autostop:
					silent_windows = 0
					time.sleep(0.2)
					continue

				if speech_started_at is not None and (now - speech_started_at) < min_speech_seconds_before_autostop:
					silent_windows = 0
					time.sleep(0.2)
					continue

				if speech_detected and recent_amp < silence_threshold:
					silent_windows += 1
					if silent_windows >= silence_windows_required:
						self.stop_recording()
						return
				else:
					silent_windows = 0

				time.sleep(0.2)

		self._vad_monitor_thread = threading.Thread(target=_monitor, daemon=True)
		self._vad_monitor_thread.start()

	def stop_recording(self) -> None:
		self._vad_stop_event.set()
		audio, sample_rate = self.recorder.stop()
		duration = float(len(audio) / sample_rate) if sample_rate > 0 else 0.0

		if self.config.beep_stop:
			try:
				play_stop_beep(output_device_name=self.config.output_device)
			except Exception:
				self.logger.exception("Failed to play stop beep")

		if duration < 0.5:
			self.tray.set_state("idle")
			return

		self.tray.set_state("transcribing")
		threading.Thread(
			target=self._process_recording,
			args=(audio, sample_rate, duration),
			daemon=True,
		).start()

	def _process_recording(self, audio: np.ndarray, sample_rate: int, duration: float) -> None:
		try:
			audio = trim_trailing_silence(audio, sample_rate)
			if not has_voice_activity(audio):
				self.tray.set_state("idle")
				return

			text, backend_used = self._transcribe_with_fallback(audio, sample_rate)
			text = (text or "").strip()
			text = format_transcript(
				text,
				mode=self.config.text_formatting,
				add_punctuation=self.config.add_punctuation,
			)
			if not text:
				self.tray.set_state("idle")
				return

			result = deliver_text(
				text,
				trailing_space=self.config.trailing_space,
				display_server=self.config.display_server,
			)
			if not result.success and result.warning:
				if result.error_code == "missing_xdotool":
					self.tray.notify(self.i18n.t("error.xdotool_missing.body"))
				elif result.error_code == "missing_wtype":
					self.tray.notify(self.i18n.t("error.wtype_missing.body"))
				else:
					self.tray.notify(result.warning)

			if self.config.history_enabled:
				self.history.add_entry(
					text=text,
					backend_used=backend_used,
					language=self.config.transcription_language,
					duration_seconds=duration,
				)
				self.tray.set_recent_entries(self.history.list_recent())

			self.tray.notify(self.i18n.t("notif.transcribed"))
			self.tray.set_state("idle")
		except Exception:
			self.logger.error("Processing error:\n%s", traceback.format_exc())
			self.tray.notify(self.i18n.t("notif.transcription_failed"))
			self.tray.set_state("error")

	def _prompt_model_download_retry(self) -> None:
		try:
			self.tray.notify_with_action(
				self.i18n.t("notif.model_missing_download"),
				action_label=self.i18n.t("wizard.download.btn.proceed"),
				action_callback=self._preload_local_model_async,
			)
		except Exception:
			self.logger.exception("Failed to show actionable model download prompt")

	def on_select_model(self, backend: str, local_model: str) -> None:
		self.config.backend = backend
		self.config.local_model = local_model
		self._reset_local_backend()
		self.tray.set_active_model(self.config.backend, self.config.local_model)
		save_config(self.config, self.config_path)

	def force_cpu_mode(self) -> None:
		if self.config.gpu_mode == "cpu":
			self.tray.notify(self.i18n.t("notif.cpu_mode_already"))
			return

		self.config.gpu_mode = "cpu"
		self.device, self.device_index = resolve_runtime_device("cpu")
		self._reset_local_backend()
		try:
			import torch

			if hasattr(torch, "cuda"):
				torch.cuda.empty_cache()
		except Exception:
			pass
		save_config(self.config, self.config_path)
		self.tray.notify(self.i18n.t("notif.switched_cpu_mode"))

	def _launch_detached_ui(self, arg: str, on_success=None) -> None:  # noqa: ANN001
		script = Path(__file__).resolve()

		def _runner() -> None:
			try:
				proc = subprocess.Popen([sys.executable, str(script), arg], cwd=str(script.parent))
				proc.wait()
				if proc.returncode == 0 and on_success is not None:
					on_success()
			except Exception:
				self.logger.exception("Detached UI launch failed: %s", arg)

		threading.Thread(target=_runner, daemon=True).start()

	def _reload_config_from_disk(self) -> None:
		try:
			updated = load_config(self.config_path)
			self._apply_updated_config(updated)
			self.tray.notify(self.i18n.t("notif.settings_reloaded"))
		except Exception:
			self.logger.exception("Failed to reload config after settings process")
			self.tray.notify(self.i18n.t("notif.settings_open_failed"))

	def open_settings_from_tray(self) -> None:
		self._launch_detached_ui("--settings", on_success=self._reload_config_from_disk)

	def open_history_from_tray(self) -> None:
		self._launch_detached_ui("--history")

	def _apply_updated_config(self, updated: AppConfig) -> None:
		old_hotkey = self.config.hotkey
		old_gpu_mode = self.config.gpu_mode
		old_model = self.config.local_model
		old_autostart = self.config.autostart

		self.config = updated
		save_config(self.config, self.config_path)

		self.i18n.set_language(self.config.language)
		self.tray.i18n = self.i18n

		if self.config.hotkey != old_hotkey:
			self.hotkey_manager.update_hotkey(self.config.hotkey)
			self.tray.set_hotkey(pretty_hotkey(self.config.hotkey))

		if self.config.gpu_mode != old_gpu_mode or self.config.local_model != old_model:
			self.device, self.device_index = resolve_runtime_device(self.config.gpu_mode)
			self._reset_local_backend()

		if self.config.autostart != old_autostart:
			self._sync_autostart(self.config.autostart)

		setup_logging(self.config.log_level)
		self.tray.set_active_model(self.config.backend, self.config.local_model)

	def open_settings(self, background: bool = False) -> None:
		def _open() -> None:
			window = SettingsWindow(
				i18n=self.i18n,
				config=self.config,
				recorder=self.recorder,
				gpu_devices=self.gpu_devices,
				on_open_history=self.open_history,
				on_clear_history=self.history.clear_all,
				on_open_log=lambda: open_log_file(self.log_path),
				on_rerun_wizard=self.run_wizard,
				on_uninstall=self.open_uninstall,
				on_auto_save=self._apply_updated_config,
			)
			updated = window.show()
			if updated is not None:
				self._apply_updated_config(updated)

		if background:
			threading.Thread(target=_open, daemon=True).start()
		else:
			_open()

	def open_history(self, background: bool = False) -> None:
		def _open() -> None:
			HistoryWindow(self.i18n, self.history, pretty_hotkey(self.config.hotkey)).show()

		if background:
			threading.Thread(target=_open, daemon=True).start()
		else:
			_open()

	def run_wizard(self) -> None:
		wizard = SetupWizard(
			i18n=self.i18n,
			config=self.config,
			recorder=self.recorder,
			gpu_devices=self.gpu_devices,
		)
		updated = wizard.run()
		if updated is not None:
			self._apply_updated_config(updated)
			self.logger.info(
				"Wizard completed: backend=%s model=%s hotkey=%s mic=%s",
				self.config.backend,
				self.config.local_model,
				self.config.hotkey,
				self.config.microphone_device,
			)

	def open_uninstall(self) -> None:
		options = show_uninstall_dialog(self.i18n)
		if not options:
			return
		remove_config, remove_history, remove_models = options
		uninstall_app(remove_config, remove_history, remove_models)
		self.quit()

	def _preload_local_model_async(self) -> None:
		if self.config.backend != "local":
			return

		def _load() -> None:
			try:
				self.tray.notify(self.i18n.t("notif.model_loading"))
				backend = self._ensure_local_backend()
				backend._ensure_model()  # type: ignore[attr-defined]
				if backend.is_available() and self.config.beep_stop:
					play_stop_beep(output_device_name=self.config.output_device)
			except Exception:
				self.logger.exception("Local model preload failed")
				self._prompt_model_download_retry()

		threading.Thread(target=_load, daemon=True).start()

	def quit(self) -> None:
		if self._is_quitting:
			return
		self._is_quitting = True
		try:
			self.hotkey_manager.stop()
		except Exception:
			self.logger.exception("Failed to stop hotkey manager")
		self.tray.stop()

	def run(self) -> None:
		try:
			self.history.delete_older_than(self.config.history_retention_days)
		except Exception:
			self.logger.exception("Failed to prune history")

		session_type = os.environ.get("XDG_SESSION_TYPE", "").strip().lower()
		if session_type == "wayland":
			self.logger.warning("Wayland session detected; global hotkeys may be restricted in KDE/GNOME.")
			warning_text = self.i18n.t("warn.wayland.hotkey_limit")
			print(warning_text, flush=True)
			self.tray.notify(warning_text)

		if not self.config.wizard_completed:
			self.run_wizard()

		if config_module.LAST_CONFIG_CORRUPT:
			self.tray.notify(self.i18n.t("notif.config_corrupt_reset"))

		if self.config.backend == "local" and self.device == "cpu" and self.config.gpu_mode != "cpu":
			self.logger.info("No CUDA GPU detected; local transcription will run on CPU")
			self.tray.notify(self.i18n.t("notif.no_gpu_detected"))

		self.tray.notify(self.i18n.t("notif.settings_hotkey_hint"))

		self._preload_local_model_async()

		self.hotkey_manager.start()
		self.tray.run()


def uninstall_app(remove_config: bool, remove_history: bool, remove_models: bool) -> None:
	app_dir = get_app_dir()
	disable_autostart()

	if remove_config:
		(app_dir / "config.json").unlink(missing_ok=True)
	if remove_history:
		(app_dir / "history.db").unlink(missing_ok=True)
	if remove_models:
		shutil.rmtree(app_dir / "models", ignore_errors=True)

	print("Presto uninstall complete")


def parse_args() -> argparse.Namespace:
	parser = argparse.ArgumentParser(description="Presto dictation app")
	parser.add_argument("--uninstall", action="store_true", help="Run uninstall flow")
	parser.add_argument("--remove-config", action="store_true", help="Delete config.json")
	parser.add_argument("--remove-history", action="store_true", help="Delete history.db")
	parser.add_argument("--remove-models", action="store_true", help="Delete downloaded models")
	parser.add_argument("--settings", action="store_true", help="Open settings window and exit")
	parser.add_argument("--history", action="store_true", help="Open history window and exit")
	parser.add_argument("--wizard", action="store_true", help="Run setup wizard and exit")
	return parser.parse_args()


def run_wizard_standalone(config_path: Path | None = None) -> None:
	path = config_path or get_default_config_path()
	config = load_config(path)
	i18n = I18N(base_dir=Path(__file__).resolve().parent, language=config.language)
	recorder = AudioRecorder(sample_rate=16000, channels=1)
	gpu_devices = list_cuda_devices()
	wizard = SetupWizard(i18n=i18n, config=config, recorder=recorder, gpu_devices=gpu_devices)
	updated = wizard.run()
	if updated is not None:
		save_config(updated, path)


def open_history_standalone(config_path: Path | None = None) -> None:
	path = config_path or get_default_config_path()
	config = load_config(path)
	i18n = I18N(base_dir=Path(__file__).resolve().parent, language=config.language)
	history = HistoryStore()
	HistoryWindow(i18n, history, pretty_hotkey(config.hotkey)).show()


def open_settings_standalone(config_path: Path | None = None) -> None:
	path = config_path or get_default_config_path()
	config = load_config(path)
	i18n = I18N(base_dir=Path(__file__).resolve().parent, language=config.language)
	recorder = AudioRecorder(sample_rate=16000, channels=1)
	gpu_devices = list_cuda_devices()
	history = HistoryStore()
	log_path = setup_logging(config.log_level)

	def _uninstall() -> None:
		options = show_uninstall_dialog(i18n)
		if not options:
			return
		remove_config, remove_history, remove_models = options
		uninstall_app(remove_config, remove_history, remove_models)

	window = SettingsWindow(
		i18n=i18n,
		config=config,
		recorder=recorder,
		gpu_devices=gpu_devices,
		on_open_history=lambda: open_history_standalone(path),
		on_clear_history=history.clear_all,
		on_open_log=lambda: open_log_file(log_path),
		on_rerun_wizard=lambda: run_wizard_standalone(path),
		on_uninstall=_uninstall,
		on_auto_save=lambda updated: save_config(updated, path),
	)
	updated = window.show()
	if updated is not None:
		save_config(updated, path)


def main() -> None:
	args = parse_args()
	if args.uninstall:
		uninstall_app(args.remove_config, args.remove_history, args.remove_models)
		return
	if args.settings:
		open_settings_standalone()
		return
	if args.history:
		open_history_standalone()
		return
	if args.wizard:
		run_wizard_standalone()
		return

	app = PrestoApp()
	app.run()


if __name__ == "__main__":
	main()

