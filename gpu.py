from __future__ import annotations

import warnings
from dataclasses import dataclass


@dataclass
class GPUDevice:
	index: int
	name: str
	total_memory_gb: float


def _get_torch_module():
	try:
		import torch

		return torch
	except Exception:
		return None


def list_cuda_devices() -> list[GPUDevice]:
	torch = _get_torch_module()
	if torch is None:
		return []

	with warnings.catch_warnings():
		warnings.filterwarnings(
			"ignore",
			message="CUDA initialization: The NVIDIA driver on your system is too old",
		)
		if not torch.cuda.is_available():
			return []

	devices: list[GPUDevice] = []
	for idx in range(torch.cuda.device_count()):
		props = torch.cuda.get_device_properties(idx)
		devices.append(
			GPUDevice(
				index=idx,
				name=props.name,
				total_memory_gb=round(props.total_memory / (1024**3), 2),
			)
		)
	return devices


def get_best_device() -> tuple[str, int | None]:
	devices = list_cuda_devices()
	if not devices:
		return "cpu", None

	best = max(devices, key=lambda d: d.total_memory_gb)
	return "cuda", best.index


def resolve_runtime_device(gpu_mode: str) -> tuple[str, int | None]:
	mode = (gpu_mode or "auto").lower().strip()
	if mode == "cpu":
		return "cpu", None

	if mode.startswith("cuda:"):
		try:
			idx = int(mode.split(":", 1)[1])
		except ValueError:
			return get_best_device()

		available = {d.index for d in list_cuda_devices()}
		if idx in available:
			return "cuda", idx
		return get_best_device()

	return get_best_device()

