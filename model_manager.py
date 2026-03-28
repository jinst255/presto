from __future__ import annotations

import threading
import time
from pathlib import Path

from backends.local import LocalBackend
from gpu import resolve_runtime_device
from ui_theme import apply_theme


MODEL_SIZE_LABELS = {
	"base": "~150 MB",
	"small": "~500 MB",
	"medium": "~1.5 GB",
	"large-v3": "~3.1 GB",
}


MODEL_SIZE_BYTES = {
	"base": int(150 * 1024 * 1024),
	"small": int(500 * 1024 * 1024),
	"medium": int(1.5 * 1024 * 1024 * 1024),
	"large-v3": int(3.1 * 1024 * 1024 * 1024),
}


MODEL_TIME_ESTIMATES = {
	"base": "1-2 minutes",
	"small": "2-5 minutes",
	"medium": "5-12 minutes",
	"large-v3": "12-25 minutes",
}


MODEL_REPOS = {
	"base": "models--Systran--faster-whisper-base",
	"small": "models--Systran--faster-whisper-small",
	"medium": "models--Systran--faster-whisper-medium",
	"large-v3": "models--Systran--faster-whisper-large-v3",
}


def model_size_label(model_name: str) -> str:
	return MODEL_SIZE_LABELS.get(model_name, "unknown")


def model_time_estimate(model_name: str) -> str:
	return MODEL_TIME_ESTIMATES.get(model_name, "a few minutes")


def is_local_model_downloaded(model_name: str) -> bool:
	repo_dir = local_model_repo_dir(model_name)
	if not repo_dir.exists():
		return False
	snapshots_dir = repo_dir / "snapshots"
	if not snapshots_dir.exists():
		return False
	for snapshot in snapshots_dir.iterdir():
		if snapshot.is_dir() and any(snapshot.iterdir()):
			return True
	return False


def local_model_repo_dir(model_name: str) -> Path:
	cache_dir = Path.home() / ".cache" / "huggingface" / "hub"
	return cache_dir / MODEL_REPOS.get(model_name, "")


def local_model_downloaded_size_bytes(model_name: str) -> int:
	return _dir_size(local_model_repo_dir(model_name))


def delete_local_model(model_name: str) -> bool:
	repo_dir = local_model_repo_dir(model_name)
	if not repo_dir.exists():
		return False
	for child in sorted(repo_dir.rglob("*"), key=lambda p: len(p.parts), reverse=True):
		try:
			if child.is_file() or child.is_symlink():
				child.unlink(missing_ok=True)
			elif child.is_dir():
				child.rmdir()
		except OSError:
			pass
	try:
		repo_dir.rmdir()
	except OSError:
		pass
	return not repo_dir.exists()


def _dir_size(path: Path) -> int:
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


def _human_size(num_bytes: int) -> str:
	mb = num_bytes / (1024 * 1024)
	if mb < 1024:
		return f"{mb:.1f} MB"
	return f"{mb / 1024:.2f} GB"


def download_local_model_with_progress(i18n, parent, model_name: str, gpu_mode: str) -> bool:
	import tkinter as tk
	from tkinter import messagebox, ttk

	progress = tk.Toplevel(parent)
	apply_theme(progress)
	progress.title(i18n.t("wizard.download.progress.title"))
	progress.geometry("620x190")
	progress.transient(parent)
	progress.grab_set()

	ttk.Label(
		progress,
		text=i18n.t("wizard.download.progress.subtitle"),
		style="Card.TLabel",
		wraplength=580,
	).pack(anchor=tk.W, padx=14, pady=(14, 8))

	status_var = tk.StringVar(
		value=i18n.t(
			"wizard.download.progress.status",
			percent=0,
			downloaded="0 MB",
			total=model_size_label(model_name),
		)
	)
	ttk.Label(progress, textvariable=status_var, style="Muted.TLabel").pack(anchor=tk.W, padx=14, pady=(0, 8))

	bar = ttk.Progressbar(progress, mode="determinate", maximum=100)
	bar.pack(fill=tk.X, padx=14, pady=(0, 12))

	status: dict[str, object] = {"done": False, "error": None}
	cache_dir = Path.home() / ".cache" / "huggingface" / "hub"
	baseline_bytes = _dir_size(cache_dir)
	expected_total = MODEL_SIZE_BYTES.get(model_name, 500 * 1024 * 1024)

	def preload_worker() -> None:
		try:
			device, device_index = resolve_runtime_device(gpu_mode)
			backend_loader = LocalBackend(
				model_name=model_name,
				device=device,
				device_index=device_index,
			)
			backend_loader._ensure_model()  # type: ignore[attr-defined]
		except Exception as exc:  # pragma: no cover - interactive path
			status["error"] = exc
		finally:
			status["done"] = True

	worker = threading.Thread(target=preload_worker, daemon=True)
	worker.start()

	while not status["done"]:
		current_bytes = _dir_size(cache_dir)
		downloaded = max(0, current_bytes - baseline_bytes)
		percent = min(99, int((downloaded / max(1, expected_total)) * 100))
		bar.configure(value=percent)
		status_var.set(
			i18n.t(
				"wizard.download.progress.status",
				percent=percent,
				downloaded=_human_size(downloaded),
				total=model_size_label(model_name),
			)
		)
		progress.update_idletasks()
		time.sleep(0.08)

	bar.configure(value=100)
	status_var.set(
		i18n.t(
			"wizard.download.progress.status",
			percent=100,
			downloaded=model_size_label(model_name),
			total=model_size_label(model_name),
		)
	)
	progress.destroy()

	if status["error"] is not None:
		messagebox.showerror("Presto", str(status["error"]), parent=parent)
		return False
	return True
