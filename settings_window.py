from __future__ import annotations

from collections.abc import Callable

from backends.deepgram import DeepgramBackend
from backends.openai import OpenAIBackend
from config import AppConfig
from gpu import GPUDevice
from hotkey import detect_hotkey_conflict, normalize_hotkey
from model_manager import (
	delete_local_model,
	download_local_model_with_progress,
	is_local_model_downloaded,
	local_model_downloaded_size_bytes,
	model_size_label,
)
from recorder import AudioRecorder
from ui_theme import apply_theme


class SettingsWindow:
	def __init__(
		self,
		i18n,
		config: AppConfig,
		recorder: AudioRecorder,
		gpu_devices: list[GPUDevice],
		on_open_history,
		on_clear_history,
		on_open_log,
		on_rerun_wizard,
		on_uninstall,
		on_auto_save: Callable[[AppConfig], None] | None = None,
	) -> None:
		self.i18n = i18n
		self.config = config
		self.recorder = recorder
		self.gpu_devices = gpu_devices
		self.on_open_history = on_open_history
		self.on_clear_history = on_clear_history
		self.on_open_log = on_open_log
		self.on_rerun_wizard = on_rerun_wizard
		self.on_uninstall = on_uninstall
		self.on_auto_save = on_auto_save
		self.result: AppConfig | None = None

	def show(self) -> AppConfig | None:
		import tkinter as tk
		from tkinter import messagebox, ttk

		root = tk.Tk()
		apply_theme(root)
		root.title(self.i18n.t("settings.title"))

		screen_width = root.winfo_screenwidth()
		screen_height = root.winfo_screenheight()
		window_width = min(920, max(720, int(screen_width * 0.8)))
		window_height = min(760, max(560, int(screen_height * 0.82)))
		root.geometry(f"{window_width}x{window_height}")
		root.minsize(680, 520)

		root.grid_columnconfigure(0, weight=1)
		root.grid_rowconfigure(0, weight=1)

		notebook = ttk.Notebook(root)
		notebook.grid(row=0, column=0, sticky=tk.NSEW, padx=10, pady=(10, 0))

		tab_canvas_by_id: dict[str, tk.Canvas] = {}

		def make_scrollable_tab(title: str) -> ttk.Frame:
			container = ttk.Frame(notebook)
			canvas = tk.Canvas(container, highlightthickness=0, borderwidth=0)
			scrollbar = ttk.Scrollbar(container, orient=tk.VERTICAL, command=canvas.yview)
			canvas.configure(yscrollcommand=scrollbar.set)

			canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
			scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

			content = ttk.Frame(canvas, padding=10)
			window_id = canvas.create_window((0, 0), window=content, anchor=tk.NW)

			def _sync_scroll_region(_event) -> None:  # noqa: ANN001
				canvas.configure(scrollregion=canvas.bbox("all"))

			def _fit_content_width(event) -> None:  # noqa: ANN001
				canvas.itemconfigure(window_id, width=event.width)

			content.bind("<Configure>", _sync_scroll_region)
			canvas.bind("<Configure>", _fit_content_width)

			notebook.add(container, text=title)
			tab_canvas_by_id[str(container)] = canvas
			return content

		def _on_mouse_wheel(event) -> None:  # noqa: ANN001
			canvas = tab_canvas_by_id.get(notebook.select())
			if canvas is None:
				return

			if hasattr(event, "num") and event.num in (4, 5):
				canvas.yview_scroll(-1 if event.num == 4 else 1, "units")
				return

			delta = int(getattr(event, "delta", 0))
			if delta == 0:
				return
			canvas.yview_scroll(-1 if delta > 0 else 1, "units")

		root.bind_all("<MouseWheel>", _on_mouse_wheel, add="+")
		root.bind_all("<Button-4>", _on_mouse_wheel, add="+")
		root.bind_all("<Button-5>", _on_mouse_wheel, add="+")

		hotkey_var = tk.StringVar(value=normalize_hotkey(self.config.hotkey))
		autostart_var = tk.BooleanVar(value=self.config.autostart)
		language_var = tk.StringVar(value=self.config.language)

		punctuation_var = tk.BooleanVar(value=self.config.add_punctuation)
		trailing_var = tk.BooleanVar(value=self.config.trailing_space)
		formatting_var = tk.StringVar(value=self.config.text_formatting)
		tx_language_var = tk.StringVar(value=self.config.transcription_language)

		backend_var = tk.StringVar(value=self.config.backend)
		local_model_var = tk.StringVar(value=self.config.local_model)
		deepgram_key_var = tk.StringVar(value=self.config.deepgram_api_key)
		openai_key_var = tk.StringVar(value=self.config.openai_api_key)
		deepgram_status_code = self.config.deepgram_key_status if self.config.deepgram_key_status in {"valid", "invalid", "unchecked"} else "unchecked"
		openai_status_code = self.config.openai_key_status if self.config.openai_key_status in {"valid", "invalid", "unchecked"} else "unchecked"

		def status_label(code: str) -> str:
			if code == "valid":
				return self.i18n.t("settings.backend.apikeys.status.valid")
			if code == "invalid":
				return self.i18n.t("settings.backend.apikeys.status.invalid")
			return self.i18n.t("settings.backend.apikeys.status.unchecked")

		deepgram_status_value = status_label(deepgram_status_code)
		openai_status_value = status_label(openai_status_code)
		deepgram_status_var = tk.StringVar(value=deepgram_status_value)
		openai_status_var = tk.StringVar(value=openai_status_value)

		mic_var = tk.StringVar(value=self.config.microphone_device or "")
		default_output = self.config.output_device or self.recorder.get_default_output_device_name() or ""
		output_var = tk.StringVar(value=default_output)
		beep_start_var = tk.BooleanVar(value=self.config.beep_start)
		beep_stop_var = tk.BooleanVar(value=self.config.beep_stop)

		history_enabled_var = tk.BooleanVar(value=self.config.history_enabled)
		history_retention_var = tk.IntVar(value=self.config.history_retention_days)

		gpu_mode_var = tk.StringVar(value=self.config.gpu_mode)
		gpu_mode_display_var = tk.StringVar(value="")
		whisper_prompt_var = tk.StringVar(value=self.config.whisper_prompt)
		display_server_var = tk.StringVar(value=self.config.display_server)
		log_level_var = tk.StringVar(value=self.config.log_level)

		def normalize_choice(value: str, choices: list[str], fallback: str) -> str:
			cleaned = (value or "").strip()
			return cleaned if cleaned in choices else fallback

		def _human_size(num_bytes: int) -> str:
			mb = num_bytes / (1024 * 1024)
			if mb < 1024:
				return f"{mb:.1f} MB"
			return f"{mb / 1024:.2f} GB"

		def fit_combobox(combo: ttk.Combobox, values: list[str], min_chars: int = 14, max_chars: int = 52) -> None:
			longest = max([len(v) for v in values], default=min_chars)
			combo.configure(width=max(min_chars, min(max_chars, longest + 2)))

		language_choices = ["en", "es"]
		language_var.set(normalize_choice(language_var.get(), language_choices, "en"))

		formatting_choices = ["plain", "punctuated", "smart"]
		formatting_var.set(normalize_choice(formatting_var.get(), formatting_choices, "punctuated"))

		transcription_language_choices = ["auto", "en", "es"]
		tx_language_var.set(normalize_choice(tx_language_var.get(), transcription_language_choices, "auto"))

		backend_choices = ["local", "deepgram", "openai"]
		backend_var.set(normalize_choice(backend_var.get(), backend_choices, "local"))

		local_model_choices = ["base", "small", "medium", "large-v3"]
		local_model_var.set(normalize_choice(local_model_var.get(), local_model_choices, "small"))

		display_server_choices = ["auto", "x11", "wayland"]
		display_server_var.set(normalize_choice(display_server_var.get(), display_server_choices, "auto"))

		log_level_choices = ["DEBUG", "INFO", "WARNING", "ERROR"]
		log_level_var.set(normalize_choice(log_level_var.get().upper(), log_level_choices, "INFO"))

		# General tab
		tab_general = make_scrollable_tab(self.i18n.t("settings.tab.general"))
		ttk.Label(tab_general, text=self.i18n.t("settings.general.hotkey.label")).pack(anchor=tk.W)
		ttk.Entry(tab_general, textvariable=hotkey_var).pack(fill=tk.X, pady=(0, 8))
		ttk.Checkbutton(
			tab_general,
			text=self.i18n.t("settings.general.autostart.label"),
			variable=autostart_var,
		).pack(anchor=tk.W, pady=4)
		autostart_warning_var = tk.StringVar(value="")
		ttk.Label(
			tab_general,
			textvariable=autostart_warning_var,
			style="Warning.TLabel",
			wraplength=640,
			justify=tk.LEFT,
		).pack(anchor=tk.W)

		def refresh_autostart_warning(*_args) -> None:
			if autostart_var.get():
				autostart_warning_var.set("")
			else:
				autostart_warning_var.set(self.i18n.t("settings.general.autostart.warning"))

		autostart_var.trace_add("write", refresh_autostart_warning)
		refresh_autostart_warning()
		ttk.Label(tab_general, text=self.i18n.t("settings.general.language.label")).pack(anchor=tk.W, pady=(12, 0))
		language_combo = ttk.Combobox(tab_general, textvariable=language_var, values=language_choices, state="readonly")
		fit_combobox(language_combo, language_choices)
		language_combo.pack(anchor=tk.W)
		ttk.Label(tab_general, text=self.i18n.t("settings.general.language.restart_note")).pack(anchor=tk.W, pady=(6, 0))

		# Transcription tab
		tab_transcription = make_scrollable_tab(self.i18n.t("settings.tab.transcription"))
		ttk.Checkbutton(
			tab_transcription,
			text=self.i18n.t("settings.transcription.punctuation.label"),
			variable=punctuation_var,
		).pack(anchor=tk.W, pady=4)
		ttk.Checkbutton(
			tab_transcription,
			text=self.i18n.t("settings.transcription.trailing_space.label"),
			variable=trailing_var,
		).pack(anchor=tk.W, pady=4)
		ttk.Label(tab_transcription, text=self.i18n.t("settings.transcription.formatting.label")).pack(anchor=tk.W, pady=(10, 0))
		formatting_combo = ttk.Combobox(
			tab_transcription,
			textvariable=formatting_var,
			values=formatting_choices,
			state="readonly",
		)
		fit_combobox(formatting_combo, formatting_choices)
		formatting_combo.pack(anchor=tk.W)
		ttk.Label(tab_transcription, text=self.i18n.t("settings.transcription.language.label")).pack(anchor=tk.W, pady=(10, 0))
		tx_language_combo = ttk.Combobox(
			tab_transcription,
			textvariable=tx_language_var,
			values=transcription_language_choices,
			state="readonly",
		)
		fit_combobox(tx_language_combo, transcription_language_choices)
		tx_language_combo.pack(anchor=tk.W)

		# Backend tab
		tab_backend = make_scrollable_tab(self.i18n.t("settings.tab.backend"))
		ttk.Label(tab_backend, text=self.i18n.t("settings.backend.active_model.label")).pack(anchor=tk.W)
		backend_combo = ttk.Combobox(
			tab_backend,
			textvariable=backend_var,
			values=backend_choices,
			state="readonly",
		)
		fit_combobox(backend_combo, backend_choices)
		backend_combo.pack(anchor=tk.W, pady=(0, 10))

		ttk.Label(tab_backend, text=self.i18n.t("settings.backend.local_model.label")).pack(anchor=tk.W)
		local_model_combo = ttk.Combobox(
			tab_backend,
			textvariable=local_model_var,
			values=local_model_choices,
			state="readonly",
		)
		fit_combobox(local_model_combo, local_model_choices)
		local_model_combo.pack(anchor=tk.W, pady=(0, 4))

		previous_local_model = {"value": local_model_var.get()}
		model_status_var = tk.StringVar(value="")
		download_in_progress = {"model": ""}
		no_models_warning_var = tk.StringVar(value="")

		style = ttk.Style(root)
		style.configure("ModelDownloaded.TLabel", foreground="#1A7F37")
		style.configure("ModelMissing.TLabel", foreground="#6B7280")
		style.configure("ModelDownloading.TLabel", foreground="#A16207")

		model_state_rows: dict[str, tuple[tk.StringVar, ttk.Label]] = {}
		model_state_box = ttk.Frame(tab_backend)
		model_state_box.pack(anchor=tk.W, fill=tk.X, pady=(2, 6))
		for model_name in local_model_choices:
			row = ttk.Frame(model_state_box)
			row.pack(anchor=tk.W, fill=tk.X, pady=1)
			name_text = f"{model_name} ({model_size_label(model_name)})"
			ttk.Label(row, text=name_text, style="Muted.TLabel").pack(side=tk.LEFT)
			state_var = tk.StringVar(value="")
			state_label = ttk.Label(row, textvariable=state_var, style="ModelMissing.TLabel")
			state_label.pack(side=tk.RIGHT)
			model_state_rows[model_name] = (state_var, state_label)

		def refresh_local_model_status() -> None:
			selected_model = local_model_var.get()
			downloaded_count = 0

			for model_name, (state_var, state_label) in model_state_rows.items():
				is_downloading = download_in_progress["model"] == model_name
				if is_downloading:
					state_var.set(self.i18n.t("settings.backend.local_model.state.downloading"))
					state_label.configure(style="ModelDownloading.TLabel")
					continue

				if is_local_model_downloaded(model_name):
					downloaded_count += 1
					state_var.set(self.i18n.t("settings.backend.local_model.state.downloaded"))
					state_label.configure(style="ModelDownloaded.TLabel")
				else:
					state_var.set(self.i18n.t("settings.backend.local_model.state.missing"))
					state_label.configure(style="ModelMissing.TLabel")

			if downloaded_count == 0:
				no_models_warning_var.set(
					self.i18n.t(
						"settings.backend.local_model.warning.none_downloaded",
						smallest_model="base",
						size=model_size_label("base"),
					)
				)
			else:
				no_models_warning_var.set("")

			if download_in_progress["model"] == selected_model:
				model_status_var.set(self.i18n.t("settings.backend.local_model.status.downloading"))
				return

			if is_local_model_downloaded(selected_model):
				size_text = _human_size(local_model_downloaded_size_bytes(selected_model))
				model_status_var.set(
					self.i18n.t(
						"settings.backend.local_model.status.downloaded",
						size=size_text,
					)
				)
				return
			model_status_var.set(
				self.i18n.t(
					"settings.backend.local_model.status.missing",
					size=model_size_label(selected_model),
				)
			)

		def prompt_download_selected_model(revert_on_skip: bool) -> bool:
			selected_model = local_model_var.get()
			if is_local_model_downloaded(selected_model):
				previous_local_model["value"] = selected_model
				refresh_local_model_status()
				return True

			confirmed = messagebox.askyesno(
				"Presto",
				self.i18n.t(
					"settings.backend.local_model.download.confirm",
					model_name=selected_model,
					size=model_size_label(selected_model),
				),
				parent=root,
			)
			if not confirmed:
				if revert_on_skip:
					local_model_var.set(previous_local_model["value"])
				messagebox.showinfo("Presto", self.i18n.t("settings.backend.local_model.download.skipped"), parent=root)
				refresh_local_model_status()
				return False

			download_in_progress["model"] = selected_model
			refresh_local_model_status()
			try:
				success = download_local_model_with_progress(
					self.i18n,
					root,
					selected_model,
					gpu_mode_var.get(),
				)
			finally:
				download_in_progress["model"] = ""
				refresh_local_model_status()
			if not success:
				if revert_on_skip:
					local_model_var.set(previous_local_model["value"])
				messagebox.showwarning("Presto", self.i18n.t("settings.backend.local_model.download.failed"), parent=root)
				refresh_local_model_status()
				return False

			previous_local_model["value"] = selected_model
			messagebox.showinfo("Presto", self.i18n.t("settings.backend.local_model.download.success"), parent=root)
			refresh_local_model_status()
			return True

		def on_local_model_selected(_event):  # noqa: ANN001
			selected_model = local_model_var.get()
			if selected_model == previous_local_model["value"]:
				refresh_local_model_status()
				return
			prompt_download_selected_model(revert_on_skip=True)

		def delete_selected_model() -> None:
			selected_model = local_model_var.get()
			if not is_local_model_downloaded(selected_model):
				messagebox.showinfo("Presto", self.i18n.t("settings.backend.local_model.delete.not_found"), parent=root)
				refresh_local_model_status()
				return

			size_text = _human_size(local_model_downloaded_size_bytes(selected_model))
			confirm = messagebox.askyesno(
				"Presto",
				self.i18n.t(
					"settings.backend.local_model.delete.confirm",
					model_name=selected_model,
					size=size_text,
				),
				parent=root,
			)
			if not confirm:
				return

			if delete_local_model(selected_model):
				messagebox.showinfo("Presto", self.i18n.t("settings.backend.local_model.delete.success"), parent=root)
			else:
				messagebox.showwarning("Presto", self.i18n.t("settings.backend.local_model.delete.failed"), parent=root)
			refresh_local_model_status()

		model_actions = ttk.Frame(tab_backend)
		model_actions.pack(anchor=tk.W, fill=tk.X, pady=(0, 10))
		model_status_label = ttk.Label(tab_backend, textvariable=model_status_var, style="Muted.TLabel", wraplength=680, justify=tk.LEFT)
		model_status_label.pack(anchor=tk.W, pady=(0, 6))
		ttk.Label(tab_backend, textvariable=no_models_warning_var, style="Warning.TLabel", wraplength=680, justify=tk.LEFT).pack(anchor=tk.W, pady=(0, 8))
		ttk.Button(
			model_actions,
			text=self.i18n.t("settings.backend.local_model.btn.download"),
			command=lambda: prompt_download_selected_model(revert_on_skip=False),
		).pack(side=tk.LEFT)
		ttk.Button(
			model_actions,
			text=self.i18n.t("settings.backend.local_model.btn.delete"),
			style="Danger.TButton",
			command=delete_selected_model,
		).pack(side=tk.LEFT, padx=(8, 0))
		local_model_combo.bind("<<ComboboxSelected>>", on_local_model_selected)
		refresh_local_model_status()

		ttk.Label(tab_backend, text=self.i18n.t("settings.backend.apikeys.deepgram.label")).pack(anchor=tk.W)
		ttk.Entry(tab_backend, textvariable=deepgram_key_var, show="*").pack(fill=tk.X, pady=(0, 8))
		ttk.Label(tab_backend, textvariable=deepgram_status_var).pack(anchor=tk.W, pady=(0, 6))

		def verify_deepgram() -> None:
			nonlocal deepgram_status_code
			ok, msg = DeepgramBackend(deepgram_key_var.get().strip()).verify_api_key()
			if ok:
				deepgram_status_code = "valid"
				deepgram_status_var.set(status_label(deepgram_status_code))
			else:
				deepgram_status_code = "invalid"
				deepgram_status_var.set(f"{status_label(deepgram_status_code)}: {msg}")

		ttk.Button(
			tab_backend,
			text=self.i18n.t("settings.backend.apikeys.btn.verify"),
			command=verify_deepgram,
		).pack(anchor=tk.W, pady=(0, 10))

		ttk.Label(tab_backend, text=self.i18n.t("settings.backend.apikeys.openai.label")).pack(anchor=tk.W)
		ttk.Entry(tab_backend, textvariable=openai_key_var, show="*").pack(fill=tk.X)
		ttk.Label(tab_backend, textvariable=openai_status_var).pack(anchor=tk.W, pady=(6, 6))

		def verify_openai() -> None:
			nonlocal openai_status_code
			ok, msg = OpenAIBackend(openai_key_var.get().strip()).verify_api_key()
			if ok:
				openai_status_code = "valid"
				openai_status_var.set(status_label(openai_status_code))
			else:
				openai_status_code = "invalid"
				openai_status_var.set(f"{status_label(openai_status_code)}: {msg}")

		ttk.Button(
			tab_backend,
			text=self.i18n.t("settings.backend.apikeys.btn.verify"),
			command=verify_openai,
		).pack(anchor=tk.W, pady=(0, 10))

		# Audio tab
		tab_audio = make_scrollable_tab(self.i18n.t("settings.tab.audio"))
		auto_device_label = self.i18n.t("settings.audio.device.auto")
		ttk.Label(tab_audio, text=self.i18n.t("settings.audio.mic.label")).pack(anchor=tk.W)
		devices = self.recorder.list_input_devices()
		device_names = [d.name for d in devices]
		mic_choices = [auto_device_label, *device_names]
		if mic_var.get().strip() not in device_names:
			mic_var.set(auto_device_label)
		mic_combo = ttk.Combobox(tab_audio, textvariable=mic_var, values=mic_choices, state="readonly")
		fit_combobox(mic_combo, mic_choices)
		mic_combo.pack(fill=tk.X, pady=(0, 8))

		ttk.Label(tab_audio, text=self.i18n.t("settings.audio.speaker.label")).pack(anchor=tk.W)
		output_devices = self.recorder.list_output_devices()
		output_names = [d.name for d in output_devices]
		output_choices = [auto_device_label, *output_names]
		if output_var.get().strip() not in output_names:
			output_var.set(auto_device_label)
		output_combo = ttk.Combobox(tab_audio, textvariable=output_var, values=output_choices, state="readonly")
		fit_combobox(output_combo, output_choices)
		output_combo.pack(fill=tk.X, pady=(0, 8))
		ttk.Label(tab_audio, text=self.i18n.t("settings.audio.speaker.tip"), style="Muted.TLabel", wraplength=680, justify=tk.LEFT).pack(anchor=tk.W, pady=(0, 8))

		def test_mic() -> None:
			try:
				selected_mic = mic_var.get().strip()
				if selected_mic == auto_device_label:
					selected_mic = ""
				audio, sample_rate = self.recorder.record_for_seconds(3.0, device_name=selected_mic or None)
				selected_output = output_var.get().strip()
				if selected_output == auto_device_label:
					selected_output = ""
				self.recorder.play_audio(
					audio,
					sample_rate,
					blocking=True,
					output_device_name=selected_output or None,
				)
			except Exception as exc:
				messagebox.showerror("Presto", str(exc), parent=root)

		ttk.Button(tab_audio, text=self.i18n.t("settings.audio.mic.btn.test"), command=test_mic).pack(anchor=tk.W)
		ttk.Checkbutton(tab_audio, text=self.i18n.t("settings.audio.beep_start.label"), variable=beep_start_var).pack(anchor=tk.W, pady=(12, 4))
		ttk.Checkbutton(tab_audio, text=self.i18n.t("settings.audio.beep_stop.label"), variable=beep_stop_var).pack(anchor=tk.W)

		# History tab
		tab_history = make_scrollable_tab(self.i18n.t("settings.tab.history"))
		ttk.Checkbutton(tab_history, text=self.i18n.t("settings.history.enable.label"), variable=history_enabled_var).pack(anchor=tk.W)
		ttk.Label(tab_history, text=self.i18n.t("settings.history.retention.label")).pack(anchor=tk.W, pady=(12, 0))
		ttk.Spinbox(tab_history, from_=1, to=365, textvariable=history_retention_var, width=6).pack(anchor=tk.W)
		ttk.Button(tab_history, text=self.i18n.t("settings.history.btn.view"), command=self.on_open_history).pack(anchor=tk.W, pady=(12, 4))

		def clear_history() -> None:
			if messagebox.askyesno(
				self.i18n.t("settings.history.btn.clear"),
				self.i18n.t("settings.history.clear.confirm"),
				parent=root,
			):
				self.on_clear_history()

		ttk.Button(tab_history, text=self.i18n.t("settings.history.btn.clear"), command=clear_history).pack(anchor=tk.W)

		# GPU tab
		tab_gpu = make_scrollable_tab(self.i18n.t("settings.tab.gpu"))
		gpu_mode_to_label: dict[str, str] = {
			"auto": self.i18n.t("settings.gpu.option.auto"),
			"cpu": self.i18n.t("settings.gpu.cpu_only"),
		}
		for device in self.gpu_devices:
			mode = f"cuda:{device.index}"
			gpu_mode_to_label[mode] = self.i18n.t("settings.gpu.option.device", gpu_name=device.name, vram=device.total_memory_gb)
		gpu_label_to_mode = {label: mode for mode, label in gpu_mode_to_label.items()}
		gpu_modes = list(gpu_mode_to_label.keys())
		gpu_mode_var.set(normalize_choice(gpu_mode_var.get(), gpu_modes, "auto"))
		gpu_mode_display_var.set(gpu_mode_to_label[gpu_mode_var.get()])
		ttk.Label(tab_gpu, text=self.i18n.t("settings.gpu.title")).pack(anchor=tk.W)
		gpu_combo = ttk.Combobox(tab_gpu, textvariable=gpu_mode_display_var, values=list(gpu_mode_to_label.values()), state="readonly")
		fit_combobox(gpu_combo, list(gpu_mode_to_label.values()))
		gpu_combo.pack(anchor=tk.W, pady=(6, 0))

		def on_gpu_selected(_event):  # noqa: ANN001
			selected_label = gpu_mode_display_var.get()
			gpu_mode_var.set(gpu_label_to_mode.get(selected_label, "auto"))

		gpu_combo.bind("<<ComboboxSelected>>", on_gpu_selected)
		ttk.Label(tab_gpu, text=self.i18n.t("settings.gpu.tip")).pack(anchor=tk.W, pady=(8, 0))
		if not self.gpu_devices:
			ttk.Label(tab_gpu, text=self.i18n.t("settings.gpu.none_detected"), style="Warning.TLabel", wraplength=680, justify=tk.LEFT).pack(anchor=tk.W, pady=(8, 0))

		# Advanced tab
		tab_advanced = make_scrollable_tab(self.i18n.t("settings.tab.advanced"))
		ttk.Label(tab_advanced, text=self.i18n.t("settings.advanced.whisper_prompt.label")).pack(anchor=tk.W)
		ttk.Entry(tab_advanced, textvariable=whisper_prompt_var).pack(fill=tk.X, pady=(0, 8))
		ttk.Label(tab_advanced, text=self.i18n.t("settings.advanced.display_server.label")).pack(anchor=tk.W)
		display_combo = ttk.Combobox(tab_advanced, textvariable=display_server_var, values=display_server_choices, state="readonly")
		fit_combobox(display_combo, display_server_choices)
		display_combo.pack(anchor=tk.W, pady=(0, 8))
		ttk.Label(tab_advanced, text=self.i18n.t("settings.advanced.log.level.label")).pack(anchor=tk.W)
		log_combo = ttk.Combobox(
			tab_advanced,
			textvariable=log_level_var,
			values=log_level_choices,
			state="readonly",
		)
		fit_combobox(log_combo, log_level_choices)
		log_combo.pack(anchor=tk.W, pady=(0, 8))
		ttk.Button(tab_advanced, text=self.i18n.t("settings.advanced.log.btn.open"), command=self.on_open_log).pack(anchor=tk.W, pady=(6, 4))
		ttk.Button(tab_advanced, text=self.i18n.t("settings.advanced.wizard.btn"), command=self.on_rerun_wizard).pack(anchor=tk.W)

		button_row = ttk.Frame(root, padding=(10, 6, 10, 10))
		button_row.grid(row=1, column=0, sticky=tk.EW)
		button_row.grid_columnconfigure(0, weight=1)

		def build_config() -> AppConfig:
			hotkey_value = normalize_hotkey(hotkey_var.get().strip())
			return AppConfig(
				language=language_var.get(),
				hotkey=hotkey_value,
				backend=backend_var.get(),
				local_model=local_model_var.get(),
				cloud_model=self.config.cloud_model,
				deepgram_api_key=deepgram_key_var.get().strip(),
				openai_api_key=openai_key_var.get().strip(),
				deepgram_key_status=deepgram_status_code if deepgram_key_var.get().strip() else "unchecked",
				openai_key_status=openai_status_code if openai_key_var.get().strip() else "unchecked",
				microphone_device=None if mic_var.get().strip() == auto_device_label else (mic_var.get().strip() or None),
				output_device=None if output_var.get().strip() == auto_device_label else (output_var.get().strip() or None),
				autostart=autostart_var.get(),
				beep_start=beep_start_var.get(),
				beep_stop=beep_stop_var.get(),
				history_enabled=history_enabled_var.get(),
				history_retention_days=max(1, int(history_retention_var.get())),
				trailing_space=trailing_var.get(),
				add_punctuation=punctuation_var.get(),
				text_formatting=formatting_var.get(),
				transcription_language=tx_language_var.get(),
				gpu_mode=gpu_mode_var.get(),
				log_level=log_level_var.get(),
				wizard_completed=self.config.wizard_completed,
				whisper_prompt=whisper_prompt_var.get().strip(),
				display_server=display_server_var.get(),
			)

		def apply_autosave() -> None:
			if self.on_auto_save is None:
				return
			try:
				updated = build_config()
				self.on_auto_save(updated)
				self.config = updated
			except Exception:
				pass

		tab_change_armed = {"ready": False}

		def on_tab_changed(_event) -> None:  # noqa: ANN001
			if tab_change_armed["ready"]:
				apply_autosave()

		notebook.bind("<<NotebookTabChanged>>", on_tab_changed)
		root.after(250, lambda: tab_change_armed.__setitem__("ready", True))

		def close_window() -> None:
			apply_autosave()
			root.destroy()

		def save() -> None:
			hotkey_value = normalize_hotkey(hotkey_var.get().strip())
			conflict_app = detect_hotkey_conflict(hotkey_value)
			if conflict_app:
				confirm = messagebox.askyesno(
					"Presto",
					self.i18n.t("wizard.hotkey.change.conflict", app_name=conflict_app),
					parent=root,
				)
				if not confirm:
					return

			self.result = build_config()
			apply_autosave()
			root.destroy()

		root.protocol("WM_DELETE_WINDOW", close_window)

		ttk.Button(button_row, text=self.i18n.t("settings.btn.uninstall"), style="Danger.TButton", command=self.on_uninstall).pack(side=tk.LEFT)
		ttk.Button(button_row, text=self.i18n.t("settings.btn.cancel"), command=close_window).pack(side=tk.RIGHT)
		ttk.Button(button_row, text=self.i18n.t("settings.btn.save"), style="Primary.TButton", command=save).pack(side=tk.RIGHT, padx=(0, 8))

		root.mainloop()
		return self.result

