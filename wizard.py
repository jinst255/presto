from __future__ import annotations

import threading
import time
import webbrowser
from pathlib import Path

from backends.deepgram import DeepgramBackend
from backends.local import LocalBackend
from backends.openai import OpenAIBackend
from config import AppConfig
from gpu import GPUDevice
from gpu import resolve_runtime_device
from hotkey import detect_hotkey_conflict, normalize_hotkey, pretty_hotkey
from recorder import AudioRecorder
from ui_theme import apply_theme


class SetupWizard:
	def __init__(self, i18n, config: AppConfig, recorder: AudioRecorder, gpu_devices: list[GPUDevice]) -> None:
		self.i18n = i18n
		self.config = config
		self.recorder = recorder
		self.gpu_devices = gpu_devices
		self.result: AppConfig | None = None

	def run(self) -> AppConfig | None:
		import tkinter as tk
		from tkinter import messagebox, simpledialog, ttk

		root = tk.Tk()
		apply_theme(root)
		root.title("Presto Setup")
		root.geometry("980x760")
		root.minsize(860, 690)

		language_var = tk.StringVar(value=self.config.language)
		local_model_var = tk.StringVar(value=self.config.local_model)
		deepgram_key_var = tk.StringVar(value=self.config.deepgram_api_key)
		openai_key_var = tk.StringVar(value=self.config.openai_api_key)

		default_mic = self.config.microphone_device or self.recorder.get_default_input_device_name() or ""
		default_output = self.config.output_device or self.recorder.get_default_output_device_name() or ""
		mic_var = tk.StringVar(value=default_mic)
		output_var = tk.StringVar(value=default_output)

		hotkey_var = tk.StringVar(value=normalize_hotkey(self.config.hotkey))
		autostart_var = tk.BooleanVar(value=self.config.autostart)
		gpu_mode_var = tk.StringVar(value=self.config.gpu_mode)
		gpu_mode_display_var = tk.StringVar(value="")

		local_enabled_default = self.config.backend == "local" or (not self.config.deepgram_api_key and not self.config.openai_api_key)
		deepgram_enabled_default = self.config.backend == "deepgram" or bool(self.config.deepgram_api_key)
		openai_enabled_default = self.config.backend == "openai" or bool(self.config.openai_api_key)
		if not any([local_enabled_default, deepgram_enabled_default, openai_enabled_default]):
			local_enabled_default = True

		local_enabled_var = tk.BooleanVar(value=local_enabled_default)
		deepgram_enabled_var = tk.BooleanVar(value=deepgram_enabled_default)
		openai_enabled_var = tk.BooleanVar(value=openai_enabled_default)

		active_backend_default = self.config.backend if self.config.backend in {"local", "deepgram", "openai"} else "local"
		active_backend_var = tk.StringVar(value=active_backend_default)
		view_mode_var = tk.StringVar(value="simple")

		deepgram_key_state = {"value": self.config.deepgram_key_status if self.config.deepgram_key_status in {"valid", "invalid", "unchecked"} else "unchecked"}
		openai_key_state = {"value": self.config.openai_key_status if self.config.openai_key_status in {"valid", "invalid", "unchecked"} else "unchecked"}
		autostart_warning_seen = {"value": False}
		download_prompt_state: dict[str, str | None] = {"model": None}

		model_sizes = {
			"base": "~150 MB",
			"small": "~500 MB",
			"medium": "~1.5 GB",
			"large-v3": "~3.1 GB",
		}
		model_size_bytes = {
			"base": int(150 * 1024 * 1024),
			"small": int(500 * 1024 * 1024),
			"medium": int(1.5 * 1024 * 1024 * 1024),
			"large-v3": int(3.1 * 1024 * 1024 * 1024),
		}
		model_time_estimates = {
			"base": "1-2 minutes",
			"small": "2-5 minutes",
			"medium": "5-12 minutes",
			"large-v3": "12-25 minutes",
		}

		outer = ttk.Frame(root, padding=14)
		outer.pack(fill=tk.BOTH, expand=True)

		header = ttk.Frame(outer, style="Card.TFrame", padding=(18, 16))
		header.pack(fill=tk.X)

		step_label = ttk.Label(header, style="Step.TLabel")
		step_label.pack(anchor=tk.W)

		title_label = ttk.Label(header, style="Title.TLabel")
		title_label.pack(anchor=tk.W, pady=(4, 0))

		scroll_host = ttk.Frame(outer, style="Card.TFrame")
		scroll_host.pack(fill=tk.BOTH, expand=True, pady=(12, 0))

		content_canvas = tk.Canvas(scroll_host, highlightthickness=0, borderwidth=0)
		content_canvas.configure(background=root.cget("bg"))
		content_scrollbar = ttk.Scrollbar(scroll_host, orient=tk.VERTICAL, command=content_canvas.yview)
		content_canvas.configure(yscrollcommand=content_scrollbar.set)

		content_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
		content_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

		content = ttk.Frame(content_canvas, style="Card.TFrame", padding=(18, 14))
		content_window = content_canvas.create_window((0, 0), window=content, anchor=tk.NW)
		scroll_active = {"value": False}

		def sync_scrollregion(_event=None) -> None:
			content_canvas.configure(scrollregion=content_canvas.bbox("all"))

		def sync_content_width(event) -> None:  # noqa: ANN001
			content_canvas.itemconfigure(content_window, width=event.width)

		def on_mousewheel(event) -> None:  # noqa: ANN001
			if not scroll_active["value"]:
				return

			direction = 0
			delta = int(getattr(event, "delta", 0) or 0)
			if delta > 0:
				direction = -1
			elif delta < 0:
				direction = 1
			elif getattr(event, "num", None) == 4:
				direction = -1
			elif getattr(event, "num", None) == 5:
				direction = 1

			if direction == 0:
				return

			first, last = content_canvas.yview()
			if direction < 0 and first <= 0.0:
				content_canvas.yview_moveto(0.0)
				return
			if direction > 0 and last >= 1.0:
				return

			content_canvas.yview_scroll(direction, "units")

		def bind_mousewheel(_event=None) -> None:
			scroll_active["value"] = True
			content_canvas.bind_all("<MouseWheel>", on_mousewheel)
			content_canvas.bind_all("<Button-4>", on_mousewheel)
			content_canvas.bind_all("<Button-5>", on_mousewheel)

		def unbind_mousewheel(_event=None) -> None:
			scroll_active["value"] = False
			content_canvas.unbind_all("<MouseWheel>")
			content_canvas.unbind_all("<Button-4>")
			content_canvas.unbind_all("<Button-5>")

		content.bind("<Configure>", sync_scrollregion)
		content_canvas.bind("<Configure>", sync_content_width)
		content_canvas.bind("<Enter>", bind_mousewheel)
		content_canvas.bind("<Leave>", unbind_mousewheel)
		root.bind("<Destroy>", unbind_mousewheel)

		nav = ttk.Frame(outer, padding=(0, 12, 0, 0))
		nav.pack(fill=tk.X)

		back_btn = ttk.Button(nav)
		back_btn.pack(side=tk.LEFT)
		cancel_btn = ttk.Button(nav)
		cancel_btn.pack(side=tk.RIGHT)
		next_btn = ttk.Button(nav, style="Primary.TButton")
		next_btn.pack(side=tk.RIGHT, padx=(0, 8))

		current_step = {"index": 0}

		def selected_backends() -> list[str]:
			result: list[str] = []
			if local_enabled_var.get():
				result.append("local")
			if deepgram_enabled_var.get():
				result.append("deepgram")
			if openai_enabled_var.get():
				result.append("openai")
			return result

		def status_text(state: str) -> str:
			if state == "valid":
				return self.i18n.t("settings.backend.apikeys.status.valid")
			if state == "invalid":
				return self.i18n.t("settings.backend.apikeys.status.invalid")
			return self.i18n.t("settings.backend.apikeys.status.unchecked")

		def backend_display_name(backend: str) -> str:
			if backend == "local":
				return self.i18n.t("wizard.model.option.local")
			if backend == "deepgram":
				return self.i18n.t("model.fast_cloud.name")
			return self.i18n.t("model.accurate_cloud.name")

		def normalize_selected_backend() -> None:
			selected = selected_backends()
			if not selected:
				return
			if active_backend_var.get() not in selected:
				active_backend_var.set(selected[0])

		def build_steps() -> list[str]:
			steps = ["language", "welcome", "model"]
			if deepgram_enabled_var.get() or openai_enabled_var.get():
				steps.append("apikey")
			steps.extend(["microphone", "hotkey", "autostart"])
			if self.gpu_devices and local_enabled_var.get():
				steps.append("gpu")
			steps.append("done")
			return steps

		def step_title(step_id: str) -> str:
			keys = {
				"language": "wizard.language.title",
				"welcome": "wizard.welcome.title",
				"model": "wizard.model.title",
				"apikey": "wizard.apikey.title",
				"microphone": "wizard.mic.title",
				"hotkey": "wizard.hotkey.title",
				"autostart": "wizard.autostart.title",
				"gpu": "wizard.gpu.title",
				"done": "wizard.done.title",
			}
			return self.i18n.t(keys.get(step_id, "wizard.welcome.title"))

		def current_step_id() -> str:
			steps = build_steps()
			if current_step["index"] >= len(steps):
				current_step["index"] = max(0, len(steps) - 1)
			return steps[current_step["index"]]

		def clear_content() -> None:
			for child in content.winfo_children():
				child.destroy()

		def maybe_download_local_model() -> str:
			download_choice = {"value": "skip"}

			dialog = tk.Toplevel(root)
			apply_theme(dialog)
			dialog.title(self.i18n.t("wizard.download.title"))
			dialog.geometry("640x290")
			dialog.transient(root)
			dialog.grab_set()
			dialog.protocol("WM_DELETE_WINDOW", lambda: choose("skip"))

			body = self.i18n.t(
				"wizard.download.body",
				model_name=local_model_var.get(),
				size=model_sizes.get(local_model_var.get(), "unknown"),
				time_estimate=model_time_estimates.get(local_model_var.get(), "a few minutes"),
			)
			ttk.Label(dialog, text=body, style="Card.TLabel", wraplength=600, justify=tk.LEFT).pack(anchor=tk.W, padx=14, pady=(14, 10))

			buttons = ttk.Frame(dialog, style="Card.TFrame")
			buttons.pack(fill=tk.X, padx=14, pady=(8, 0))

			def choose(value: str) -> None:
				download_choice["value"] = value
				dialog.destroy()

			ttk.Button(buttons, text=self.i18n.t("wizard.download.btn.change_model"), command=lambda: choose("change")).pack(side=tk.LEFT)
			ttk.Button(buttons, text=self.i18n.t("wizard.download.btn.skip"), command=lambda: choose("skip")).pack(side=tk.RIGHT)
			ttk.Button(
				buttons,
				style="Primary.TButton",
				text=self.i18n.t("wizard.download.btn.proceed"),
				command=lambda: choose("proceed"),
			).pack(side=tk.RIGHT, padx=(0, 8))

			root.wait_window(dialog)

			if download_choice["value"] == "change":
				return "change"
			if download_choice["value"] != "proceed":
				return "ok"

			progress = tk.Toplevel(root)
			apply_theme(progress)
			progress.title(self.i18n.t("wizard.download.progress.title"))
			progress.geometry("620x190")
			progress.transient(root)
			progress.grab_set()

			ttk.Label(
				progress,
				text=self.i18n.t("wizard.download.progress.subtitle"),
				style="Card.TLabel",
				wraplength=580,
			).pack(anchor=tk.W, padx=14, pady=(14, 8))

			status_var = tk.StringVar(
				value=self.i18n.t(
					"wizard.download.progress.status",
					percent=0,
					downloaded="0 MB",
					total=model_sizes.get(local_model_var.get(), "unknown"),
				)
			)
			ttk.Label(progress, textvariable=status_var, style="Muted.TLabel").pack(anchor=tk.W, padx=14, pady=(0, 8))

			bar = ttk.Progressbar(progress, mode="determinate", maximum=100)
			bar.pack(fill=tk.X, padx=14, pady=(0, 12))

			status: dict[str, object] = {"done": False, "error": None}

			def dir_size(path: Path) -> int:
				total = 0
				if not path.exists():
					return 0
				for file_path in path.rglob("*"):
					if file_path.is_file():
						try:
							total += file_path.stat().st_size
						except OSError:
							pass
				return total

			def human_size(num_bytes: int) -> str:
				mb = num_bytes / (1024 * 1024)
				if mb < 1024:
					return f"{mb:.1f} MB"
				return f"{mb / 1024:.2f} GB"

			cache_dir = Path.home() / ".cache" / "huggingface" / "hub"
			baseline_bytes = dir_size(cache_dir)
			expected_total = model_size_bytes.get(local_model_var.get(), 500 * 1024 * 1024)

			def preload_worker() -> None:
				try:
					device, device_index = resolve_runtime_device(gpu_mode_var.get())
					backend_loader = LocalBackend(
						model_name=local_model_var.get(),
						device=device,
						device_index=device_index,
					)
					backend_loader._ensure_model()  # type: ignore[attr-defined]
				except Exception as exc:  # pragma: no cover - exercised manually
					status["error"] = exc
				finally:
					status["done"] = True

			worker = threading.Thread(target=preload_worker, daemon=True)
			worker.start()

			while not status["done"]:
				current_bytes = dir_size(cache_dir)
				downloaded = max(0, current_bytes - baseline_bytes)
				percent = min(99, int((downloaded / max(1, expected_total)) * 100))
				bar.configure(value=percent)
				status_var.set(
					self.i18n.t(
						"wizard.download.progress.status",
						percent=percent,
						downloaded=human_size(downloaded),
						total=model_sizes.get(local_model_var.get(), "unknown"),
					)
				)
				progress.update_idletasks()
				time.sleep(0.08)

			bar.configure(value=100)
			status_var.set(
				self.i18n.t(
					"wizard.download.progress.status",
					percent=100,
					downloaded=model_sizes.get(local_model_var.get(), "unknown"),
					total=model_sizes.get(local_model_var.get(), "unknown"),
				)
			)
			progress.destroy()

			if status["error"] is not None:
				messagebox.showerror("Presto", str(status["error"]), parent=root)
				return "error"
			return "ok"

		def finalize_config() -> bool:
			selected = selected_backends()
			if not selected:
				return False

			auto_device_label = self.i18n.t("settings.audio.device.auto")
			selected_mic = mic_var.get().strip()
			selected_output = output_var.get().strip()
			if selected_mic == auto_device_label:
				selected_mic = ""
			if selected_output == auto_device_label:
				selected_output = ""

			def has_provider_key(provider: str) -> bool:
				if provider == "deepgram":
					return bool(deepgram_key_var.get().strip())
				if provider == "openai":
					return bool(openai_key_var.get().strip())
				return local_enabled_var.get()

			backend_choice = active_backend_var.get()
			if backend_choice not in selected or not has_provider_key(backend_choice):
				for candidate in ("local", "deepgram", "openai"):
					if candidate in selected and has_provider_key(candidate):
						backend_choice = candidate
						break
				else:
					backend_choice = selected[0]

			hotkey_value = normalize_hotkey(hotkey_var.get().strip())
			hotkey_var.set(hotkey_value)

			deepgram_state = deepgram_key_state["value"] if deepgram_key_var.get().strip() else "unchecked"
			openai_state = openai_key_state["value"] if openai_key_var.get().strip() else "unchecked"

			self.result = AppConfig(
				language=language_var.get(),
				hotkey=hotkey_value,
				backend=backend_choice,
				local_model=local_model_var.get(),
				cloud_model=self.config.cloud_model,
				deepgram_api_key=deepgram_key_var.get().strip(),
				openai_api_key=openai_key_var.get().strip(),
				deepgram_key_status=deepgram_state,
				openai_key_status=openai_state,
				microphone_device=selected_mic or None,
				output_device=selected_output or None,
				autostart=autostart_var.get(),
				beep_start=self.config.beep_start,
				beep_stop=self.config.beep_stop,
				history_enabled=self.config.history_enabled,
				history_retention_days=self.config.history_retention_days,
				trailing_space=self.config.trailing_space,
				add_punctuation=self.config.add_punctuation,
				text_formatting=self.config.text_formatting,
				transcription_language=self.config.transcription_language,
				gpu_mode=gpu_mode_var.get(),
				log_level=self.config.log_level,
				wizard_completed=True,
				whisper_prompt=self.config.whisper_prompt,
				display_server=self.config.display_server,
			)
			root.destroy()
			return True

		def validate_before_next(step_id: str) -> bool:
			if step_id == "model":
				selected = selected_backends()
				if not selected:
					messagebox.showwarning("Presto", self.i18n.t("wizard.model.at_least_one"), parent=root)
					return False
				normalize_selected_backend()

				if local_enabled_var.get() and local_model_var.get() == "large-v3":
					confirm_large = messagebox.askyesno("Presto", self.i18n.t("model.best.warning"), parent=root)
					if not confirm_large:
						return False

				if local_enabled_var.get():
					model_name = local_model_var.get()
					if download_prompt_state["model"] != model_name:
						download_outcome = maybe_download_local_model()
						if download_outcome in {"change", "error"}:
							return False
						download_prompt_state["model"] = model_name
				else:
					download_prompt_state["model"] = None

			if step_id == "apikey":
				deep_selected = deepgram_enabled_var.get()
				openai_selected = openai_enabled_var.get()
				deep_has_key = bool(deepgram_key_var.get().strip())
				openai_has_key = bool(openai_key_var.get().strip())

				if not deep_has_key:
					deepgram_key_state["value"] = "unchecked"
				if not openai_has_key:
					openai_key_state["value"] = "unchecked"

				cloud_has_any_key = (deep_selected and deep_has_key) or (openai_selected and openai_has_key)
				if not local_enabled_var.get() and not cloud_has_any_key:
					messagebox.showwarning("Presto", self.i18n.t("wizard.apikey.local_or_key_required"), parent=root)
					return False

				selected_backend = active_backend_var.get()
				if selected_backend == "deepgram" and deep_selected and not deep_has_key:
					switch_local = messagebox.askyesno(
						"Presto",
						self.i18n.t("wizard.apikey.selected_missing.switch_local", provider="Deepgram"),
						parent=root,
					)
					if switch_local and local_enabled_var.get():
						active_backend_var.set("local")
					else:
						return False
				if selected_backend == "openai" and openai_selected and not openai_has_key:
					switch_local = messagebox.askyesno(
						"Presto",
						self.i18n.t("wizard.apikey.selected_missing.switch_local", provider="OpenAI"),
						parent=root,
					)
					if switch_local and local_enabled_var.get():
						active_backend_var.set("local")
					else:
						return False

			if step_id == "hotkey":
				normalized = normalize_hotkey(hotkey_var.get())
				hotkey_var.set(normalized)
				conflict_app = detect_hotkey_conflict(normalized)
				if conflict_app:
					confirm = messagebox.askyesno(
						"Presto",
						self.i18n.t("wizard.hotkey.change.conflict", app_name=conflict_app),
						parent=root,
					)
					if not confirm:
						return False

			return True

		def render_language() -> None:
			detected_language = "Español" if self.config.language == "es" else "English"
			ttk.Label(content, style="Card.TLabel", text=self.i18n.t("wizard.language.detected", language=detected_language)).pack(anchor=tk.W, pady=(4, 6))
			ttk.Label(content, style="Muted.TLabel", text=self.i18n.t("wizard.language.prompt")).pack(anchor=tk.W, pady=(0, 14))

			choices = ttk.Frame(content, style="Card.TFrame")
			choices.pack(anchor=tk.W, fill=tk.X)
			ttk.Radiobutton(choices, text=self.i18n.t("wizard.language.btn.english"), value="en", variable=language_var).pack(anchor=tk.W, pady=2)
			ttk.Radiobutton(choices, text=self.i18n.t("wizard.language.btn.spanish"), value="es", variable=language_var).pack(anchor=tk.W, pady=2)

		def render_welcome() -> None:
			ttk.Label(content, style="Card.TLabel", text=self.i18n.t("wizard.welcome.body"), justify=tk.LEFT, wraplength=820).pack(anchor=tk.W, pady=(6, 0))

		def render_model() -> None:
			ttk.Label(content, style="Muted.TLabel", text=self.i18n.t("wizard.model.local.tip"), wraplength=820, justify=tk.LEFT).pack(anchor=tk.W, pady=(2, 10))
			if not self.gpu_devices:
				ttk.Label(content, style="Warning.TLabel", text=self.i18n.t("wizard.model.no_gpu_detected"), wraplength=820, justify=tk.LEFT).pack(anchor=tk.W, pady=(0, 10))

			view_row = ttk.Frame(content, style="Card.TFrame")
			view_row.pack(fill=tk.X, pady=(0, 10))
			ttk.Label(view_row, text=self.i18n.t("wizard.model.view.label"), style="Card.TLabel").pack(side=tk.LEFT)
			ttk.Radiobutton(
				view_row,
				text=self.i18n.t("wizard.model.toggle.simple"),
				value="simple",
				variable=view_mode_var,
				command=render_step,
			).pack(side=tk.LEFT, padx=(12, 8))
			ttk.Radiobutton(
				view_row,
				text=self.i18n.t("wizard.model.toggle.advanced"),
				value="advanced",
				variable=view_mode_var,
				command=render_step,
			).pack(side=tk.LEFT)

			is_advanced = view_mode_var.get() == "advanced"

			local_section = ttk.LabelFrame(content, text=self.i18n.t("wizard.model.section.local"), padding=10)
			local_section.pack(fill=tk.X, pady=(0, 10))
			ttk.Checkbutton(
				local_section,
				text=self.i18n.t("wizard.model.option.local"),
				variable=local_enabled_var,
				command=lambda: (normalize_selected_backend(), render_step()),
			).pack(anchor=tk.W)

			if local_enabled_var.get():
				local_models = [
					("base", "model.quick.name", "model.quick.description", "model.quick.speed_label", "model.quick.accuracy_label", "model.advanced.quick"),
					("small", "model.balanced.name", "model.balanced.description", "model.balanced.speed_label", "model.balanced.accuracy_label", "model.advanced.balanced"),
					("medium", "model.accurate.name", "model.accurate.description", "model.accurate.speed_label", "model.accurate.accuracy_label", "model.advanced.accurate"),
					("large-v3", "model.best.name", "model.best.description", "model.best.speed_label", "model.best.accuracy_label", "model.advanced.best"),
				]
				for model_id, name_k, desc_k, speed_k, acc_k, adv_k in local_models:
					row = ttk.Frame(local_section, style="Card.TFrame")
					row.pack(fill=tk.X, pady=(8, 0))
					ttk.Radiobutton(
						row,
						text=self.i18n.t(name_k),
						value=model_id,
						variable=local_model_var,
						command=render_step,
					).pack(anchor=tk.W)
					ttk.Label(row, style="Muted.TLabel", text=self.i18n.t(desc_k), wraplength=760, justify=tk.LEFT).pack(anchor=tk.W)
					ttk.Label(row, style="Muted.TLabel", text=f"{self.i18n.t(speed_k)} | {self.i18n.t(acc_k)}").pack(anchor=tk.W)
					if is_advanced:
						ttk.Label(row, style="Muted.TLabel", text=self.i18n.t(adv_k), wraplength=760, justify=tk.LEFT).pack(anchor=tk.W)
				ttk.Label(local_section, style="Muted.TLabel", text=self.i18n.t("wizard.model.download.estimate", size=model_sizes.get(local_model_var.get(), "unknown"))).pack(anchor=tk.W, pady=(8, 0))

			cloud_section = ttk.LabelFrame(content, text=self.i18n.t("wizard.model.section.cloud"), padding=10)
			cloud_section.pack(fill=tk.X)

			deepgram_row = ttk.Frame(cloud_section, style="Card.TFrame")
			deepgram_row.pack(fill=tk.X, pady=(0, 8))
			ttk.Checkbutton(
				deepgram_row,
				text=self.i18n.t("wizard.model.option.deepgram"),
				variable=deepgram_enabled_var,
				command=lambda: (normalize_selected_backend(), render_step()),
			).pack(anchor=tk.W)
			ttk.Label(deepgram_row, style="Muted.TLabel", text=self.i18n.t("model.fast_cloud.description")).pack(anchor=tk.W)
			ttk.Label(deepgram_row, style="Muted.TLabel", text=f"{self.i18n.t('model.fast_cloud.speed_label')} | {self.i18n.t('model.fast_cloud.accuracy_label')}").pack(anchor=tk.W)
			if is_advanced:
				ttk.Label(deepgram_row, style="Muted.TLabel", text=self.i18n.t("model.fast_cloud.advanced"), wraplength=760, justify=tk.LEFT).pack(anchor=tk.W)

			openai_row = ttk.Frame(cloud_section, style="Card.TFrame")
			openai_row.pack(fill=tk.X)
			ttk.Checkbutton(
				openai_row,
				text=self.i18n.t("wizard.model.option.openai"),
				variable=openai_enabled_var,
				command=lambda: (normalize_selected_backend(), render_step()),
			).pack(anchor=tk.W)
			ttk.Label(openai_row, style="Muted.TLabel", text=self.i18n.t("model.accurate_cloud.description")).pack(anchor=tk.W)
			ttk.Label(openai_row, style="Muted.TLabel", text=f"{self.i18n.t('model.accurate_cloud.speed_label')} | {self.i18n.t('model.accurate_cloud.accuracy_label')}").pack(anchor=tk.W)
			if is_advanced:
				ttk.Label(openai_row, style="Muted.TLabel", text=self.i18n.t("model.accurate_cloud.advanced"), wraplength=760, justify=tk.LEFT).pack(anchor=tk.W)

			ttk.Label(cloud_section, style="Muted.TLabel", text=self.i18n.t("wizard.model.cloud.pricing_note"), wraplength=760, justify=tk.LEFT).pack(anchor=tk.W, pady=(10, 0))

			normalize_selected_backend()
			selected = selected_backends()
			if selected:
				backend_frame = ttk.Frame(content, style="Card.TFrame")
				backend_frame.pack(fill=tk.X, pady=(12, 0))
				ttk.Label(backend_frame, style="Card.TLabel", text=self.i18n.t("wizard.model.default_backend.label")).pack(anchor=tk.W)
				for backend in selected:
					ttk.Radiobutton(
						backend_frame,
						text=backend_display_name(backend),
						value=backend,
						variable=active_backend_var,
					).pack(anchor=tk.W)

		def render_apikey() -> None:
			ttk.Label(content, style="Card.TLabel", text=self.i18n.t("wizard.apikey.body"), wraplength=820, justify=tk.LEFT).pack(anchor=tk.W, pady=(4, 8))
			ttk.Label(content, style="Muted.TLabel", text=self.i18n.t("wizard.apikey.multi.note"), wraplength=820, justify=tk.LEFT).pack(anchor=tk.W, pady=(0, 12))

			deepgram_status_var = tk.StringVar(value=status_text(deepgram_key_state["value"]))
			openai_status_var = tk.StringVar(value=status_text(openai_key_state["value"]))

			def verify_provider(provider: str) -> None:
				if provider == "deepgram":
					key = deepgram_key_var.get().strip()
					if not key:
						deepgram_key_state["value"] = "unchecked"
						deepgram_status_var.set(status_text("unchecked"))
						messagebox.showwarning("Presto", self.i18n.t("wizard.apikey.enter_key_first"), parent=root)
						return
					ok, _msg = DeepgramBackend(key).verify_api_key()
					if ok:
						deepgram_key_state["value"] = "valid"
						deepgram_status_var.set(status_text("valid"))
						messagebox.showinfo("Presto", self.i18n.t("wizard.apikey.verify.success"), parent=root)
					else:
						deepgram_key_state["value"] = "invalid"
						deepgram_status_var.set(status_text("invalid"))
						messagebox.showwarning("Presto", self.i18n.t("wizard.apikey.verify.fail"), parent=root)
					return

				key = openai_key_var.get().strip()
				if not key:
					openai_key_state["value"] = "unchecked"
					openai_status_var.set(status_text("unchecked"))
					messagebox.showwarning("Presto", self.i18n.t("wizard.apikey.enter_key_first"), parent=root)
					return
				ok, _msg = OpenAIBackend(key).verify_api_key()
				if ok:
					openai_key_state["value"] = "valid"
					openai_status_var.set(status_text("valid"))
					messagebox.showinfo("Presto", self.i18n.t("wizard.apikey.verify.success"), parent=root)
				else:
					openai_key_state["value"] = "invalid"
					openai_status_var.set(status_text("invalid"))
					messagebox.showwarning("Presto", self.i18n.t("wizard.apikey.verify.fail"), parent=root)

			def skip_for_now() -> None:
				confirm_skip = messagebox.askyesno(
					"Presto",
					self.i18n.t("wizard.apikey.skip.warning"),
					parent=root,
				)
				if not confirm_skip:
					return

				if active_backend_var.get() in {"deepgram", "openai"} and local_enabled_var.get():
					active_backend_var.set("local")

				if not validate_before_next("apikey"):
					return

				current_step["index"] += 1
				render_step()

			if deepgram_enabled_var.get():
				deepgram_section = ttk.LabelFrame(content, text=self.i18n.t("settings.backend.apikeys.deepgram.label"), padding=10)
				deepgram_section.pack(fill=tk.X, pady=(0, 10))
				ttk.Label(deepgram_section, style="Muted.TLabel", text=self.i18n.t("wizard.apikey.howto.deepgram"), wraplength=780, justify=tk.LEFT).pack(anchor=tk.W, pady=(0, 6))
				ttk.Entry(deepgram_section, textvariable=deepgram_key_var, show="*").pack(fill=tk.X)
				ttk.Label(deepgram_section, textvariable=deepgram_status_var).pack(anchor=tk.W, pady=(6, 6))
				buttons = ttk.Frame(deepgram_section, style="Card.TFrame")
				buttons.pack(fill=tk.X)
				ttk.Button(buttons, text=self.i18n.t("wizard.apikey.howto.btn"), command=lambda: webbrowser.open("https://console.deepgram.com/signup")).pack(side=tk.LEFT)
				ttk.Button(buttons, text=self.i18n.t("wizard.apikey.btn.verify"), style="Primary.TButton", command=lambda: verify_provider("deepgram")).pack(side=tk.RIGHT)

			if openai_enabled_var.get():
				openai_section = ttk.LabelFrame(content, text=self.i18n.t("settings.backend.apikeys.openai.label"), padding=10)
				openai_section.pack(fill=tk.X)
				ttk.Label(openai_section, style="Muted.TLabel", text=self.i18n.t("wizard.apikey.howto.openai"), wraplength=780, justify=tk.LEFT).pack(anchor=tk.W, pady=(0, 6))
				ttk.Entry(openai_section, textvariable=openai_key_var, show="*").pack(fill=tk.X)
				ttk.Label(openai_section, textvariable=openai_status_var).pack(anchor=tk.W, pady=(6, 6))
				buttons = ttk.Frame(openai_section, style="Card.TFrame")
				buttons.pack(fill=tk.X)
				ttk.Button(buttons, text=self.i18n.t("wizard.apikey.howto.btn"), command=lambda: webbrowser.open("https://platform.openai.com/signup")).pack(side=tk.LEFT)
				ttk.Button(buttons, text=self.i18n.t("wizard.apikey.btn.verify"), style="Primary.TButton", command=lambda: verify_provider("openai")).pack(side=tk.RIGHT)

			ttk.Label(content, style="Muted.TLabel", text=self.i18n.t("wizard.apikey.security_note"), wraplength=820, justify=tk.LEFT).pack(anchor=tk.W, pady=(10, 8))
			ttk.Button(content, text=self.i18n.t("wizard.apikey.btn.later"), command=skip_for_now).pack(anchor=tk.W)

		def render_microphone() -> None:
			auto_device_label = self.i18n.t("settings.audio.device.auto")
			input_devices = self.recorder.list_input_devices()
			input_names = [d.name for d in input_devices]
			mic_choices = [auto_device_label, *input_names]
			if mic_var.get().strip() not in input_names:
				mic_var.set(auto_device_label)

			output_devices = self.recorder.list_output_devices()
			output_names = [d.name for d in output_devices]
			output_choices = [auto_device_label, *output_names]
			if output_var.get().strip() not in output_names:
				output_var.set(auto_device_label)

			if default_mic:
				ttk.Label(content, style="Muted.TLabel", text=self.i18n.t("wizard.mic.auto_label", device_name=default_mic), wraplength=820).pack(anchor=tk.W, pady=(2, 8))

			ttk.Label(content, style="Card.TLabel", text=self.i18n.t("settings.audio.mic.label")).pack(anchor=tk.W)
			ttk.Combobox(content, textvariable=mic_var, values=mic_choices, state="readonly").pack(fill=tk.X, pady=(0, 10))

			ttk.Label(content, style="Card.TLabel", text=self.i18n.t("settings.audio.speaker.label")).pack(anchor=tk.W)
			ttk.Combobox(content, textvariable=output_var, values=output_choices, state="readonly").pack(fill=tk.X, pady=(0, 10))
			ttk.Label(content, style="Muted.TLabel", text=self.i18n.t("settings.audio.speaker.tip"), wraplength=820, justify=tk.LEFT).pack(anchor=tk.W, pady=(0, 8))

			ttk.Label(content, style="Muted.TLabel", text=self.i18n.t("wizard.mic.tip"), wraplength=820, justify=tk.LEFT).pack(anchor=tk.W, pady=(0, 10))

			status_var = tk.StringVar(value="")
			ttk.Label(content, style="Muted.TLabel", textvariable=status_var).pack(anchor=tk.W, pady=(0, 10))

			def test_mic() -> None:
				status_var.set(self.i18n.t("wizard.mic.test.recording"))
				root.update_idletasks()
				try:
					selected_mic = mic_var.get().strip()
					if selected_mic == auto_device_label:
						selected_mic = ""
					audio, sample_rate = self.recorder.record_for_seconds(3.0, device_name=selected_mic or None)
					status_var.set(self.i18n.t("wizard.mic.test.playing"))
					root.update_idletasks()
					selected_output = output_var.get().strip()
					if selected_output == auto_device_label:
						selected_output = ""
					played_rate = self.recorder.play_audio(
						audio,
						sample_rate,
						blocking=True,
						output_device_name=selected_output or None,
					)
					if played_rate != sample_rate:
						status_var.set(f"{self.i18n.t('wizard.mic.test.done')} ({played_rate} Hz)")
					else:
						status_var.set(self.i18n.t("wizard.mic.test.done"))
				except Exception as exc:
					status_var.set("")
					messagebox.showerror("Presto", str(exc), parent=root)

			ttk.Button(content, text=self.i18n.t("wizard.mic.btn.test"), command=test_mic).pack(anchor=tk.W)

		def render_hotkey() -> None:
			ttk.Label(content, style="Card.TLabel", text=self.i18n.t("wizard.hotkey.body"), wraplength=820, justify=tk.LEFT).pack(anchor=tk.W, pady=(4, 6))
			ttk.Label(content, style="Muted.TLabel", text=self.i18n.t("wizard.hotkey.current", hotkey=pretty_hotkey(hotkey_var.get()))).pack(anchor=tk.W, pady=(0, 6))
			ttk.Entry(content, textvariable=hotkey_var).pack(fill=tk.X)

			def prompt_hotkey_change() -> None:
				value = simpledialog.askstring(
					"Presto",
					self.i18n.t("wizard.hotkey.change.prompt"),
					initialvalue=hotkey_var.get(),
					parent=root,
				)
				if value:
					hotkey_var.set(normalize_hotkey(value))
					render_step()

			ttk.Button(content, text=self.i18n.t("wizard.hotkey.btn.change"), command=prompt_hotkey_change).pack(anchor=tk.W, pady=(10, 0))
			ttk.Label(content, style="Muted.TLabel", text=self.i18n.t("wizard.hotkey.tip"), wraplength=820, justify=tk.LEFT).pack(anchor=tk.W, pady=(10, 0))

		def render_autostart() -> None:
			warning_var = tk.StringVar(value="")

			def on_toggle() -> None:
				if autostart_var.get():
					warning_var.set("")
					return
				warning_text = self.i18n.t("wizard.autostart.warning")
				warning_var.set(warning_text)
				if not autostart_warning_seen["value"]:
					autostart_warning_seen["value"] = True
					messagebox.showwarning("Presto", warning_text, parent=root)

			ttk.Checkbutton(
				content,
				text=self.i18n.t("wizard.autostart.checkbox"),
				variable=autostart_var,
				command=on_toggle,
			).pack(anchor=tk.W, pady=(4, 8))
			ttk.Label(content, style="Muted.TLabel", text=self.i18n.t("wizard.autostart.explanation"), wraplength=820, justify=tk.LEFT).pack(anchor=tk.W)

			if not autostart_var.get():
				warning_var.set(self.i18n.t("wizard.autostart.warning"))
			ttk.Label(content, style="Warning.TLabel", textvariable=warning_var, wraplength=820, justify=tk.LEFT).pack(anchor=tk.W, pady=(10, 0))

		def render_gpu() -> None:
			best_gpu = self.gpu_devices[0] if self.gpu_devices else None
			if best_gpu is not None:
				ttk.Label(
					content,
					style="Card.TLabel",
					text=self.i18n.t("wizard.gpu.auto", gpu_name=best_gpu.name, vram=best_gpu.total_memory_gb),
					wraplength=820,
					justify=tk.LEFT,
				).pack(anchor=tk.W, pady=(4, 6))
			ttk.Label(content, style="Muted.TLabel", text=self.i18n.t("wizard.gpu.cpu_option"), wraplength=820, justify=tk.LEFT).pack(anchor=tk.W, pady=(0, 10))

			gpu_mode_to_label: dict[str, str] = {
				"auto": self.i18n.t("wizard.gpu.option.auto"),
				"cpu": self.i18n.t("wizard.gpu.cpu_option"),
			}
			for device in self.gpu_devices:
				mode = f"cuda:{device.index}"
				gpu_mode_to_label[mode] = self.i18n.t("wizard.gpu.option.device", gpu_name=device.name, vram=device.total_memory_gb)
			gpu_label_to_mode = {label: mode for mode, label in gpu_mode_to_label.items()}
			gpu_modes = list(gpu_mode_to_label.keys())
			if gpu_mode_var.get() not in gpu_modes:
				gpu_mode_var.set("auto")
			gpu_mode_display_var.set(gpu_mode_to_label[gpu_mode_var.get()])

			gpu_combo = ttk.Combobox(content, textvariable=gpu_mode_display_var, values=list(gpu_mode_to_label.values()), state="readonly")
			gpu_combo.pack(anchor=tk.W)

			def on_gpu_selected(_event):  # noqa: ANN001
				selected_label = gpu_mode_display_var.get()
				gpu_mode_var.set(gpu_label_to_mode.get(selected_label, "auto"))

			gpu_combo.bind("<<ComboboxSelected>>", on_gpu_selected)
			ttk.Label(content, style="Muted.TLabel", text=self.i18n.t("wizard.gpu.tip"), wraplength=820, justify=tk.LEFT).pack(anchor=tk.W, pady=(10, 0))

		def render_done() -> None:
			ttk.Label(
				content,
				style="Card.TLabel",
				text=self.i18n.t("wizard.done.body", hotkey=pretty_hotkey(hotkey_var.get())),
				wraplength=820,
				justify=tk.LEFT,
			).pack(anchor=tk.W, pady=(4, 8))
			backend_summary = ", ".join(backend_display_name(b) for b in selected_backends())
			ttk.Label(content, style="Muted.TLabel", text=self.i18n.t("wizard.done.backends", backends=backend_summary), wraplength=820, justify=tk.LEFT).pack(anchor=tk.W)

		def render_step() -> None:
			clear_content()
			normalize_selected_backend()
			steps = build_steps()
			if current_step["index"] >= len(steps):
				current_step["index"] = len(steps) - 1
			step_id = steps[current_step["index"]]

			step_label.configure(text=f"Step {current_step['index'] + 1} of {len(steps)}")
			title_label.configure(text=step_title(step_id))

			if step_id == "language":
				render_language()
			elif step_id == "welcome":
				render_welcome()
			elif step_id == "model":
				render_model()
			elif step_id == "apikey":
				render_apikey()
			elif step_id == "microphone":
				render_microphone()
			elif step_id == "hotkey":
				render_hotkey()
			elif step_id == "autostart":
				render_autostart()
			elif step_id == "gpu":
				render_gpu()
			elif step_id == "done":
				render_done()

			content_canvas.yview_moveto(0.0)

			back_btn.configure(text=self.i18n.t("wizard.nav.back"), state=tk.DISABLED if current_step["index"] == 0 else tk.NORMAL)
			cancel_btn.configure(text=self.i18n.t("settings.btn.cancel"), command=root.destroy)

			next_text = self.i18n.t("wizard.nav.next")
			if step_id == "welcome":
				next_text = self.i18n.t("wizard.welcome.btn.start")
			elif step_id == "done":
				next_text = self.i18n.t("wizard.done.btn")
			next_btn.configure(text=next_text)

		def on_back() -> None:
			if current_step["index"] <= 0:
				return
			current_step["index"] -= 1
			render_step()

		def on_next() -> None:
			step_id = current_step_id()
			if step_id == "done":
				finalize_config()
				return

			if not validate_before_next(step_id):
				return

			current_step["index"] += 1
			render_step()

		def on_language_changed(*_args) -> None:
			self.i18n.set_language(language_var.get())
			render_step()

		back_btn.configure(command=on_back)
		next_btn.configure(command=on_next)
		language_var.trace_add("write", on_language_changed)

		render_step()
		root.mainloop()
		return self.result
