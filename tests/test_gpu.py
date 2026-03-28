from __future__ import annotations

from dataclasses import dataclass

import gpu


@dataclass
class _FakeProps:
    name: str
    total_memory: int


class _FakeCuda:
    def __init__(self, devices: list[_FakeProps]):
        self._devices = devices

    def is_available(self) -> bool:
        return bool(self._devices)

    def device_count(self) -> int:
        return len(self._devices)

    def get_device_properties(self, idx: int) -> _FakeProps:
        return self._devices[idx]


class _FakeTorch:
    def __init__(self, devices: list[_FakeProps]):
        self.cuda = _FakeCuda(devices)


def test_list_cuda_devices_and_best(monkeypatch) -> None:
    fake_torch = _FakeTorch(
        [
            _FakeProps("GPU-A", 4 * 1024**3),
            _FakeProps("GPU-B", 10 * 1024**3),
        ]
    )
    monkeypatch.setattr(gpu, "_get_torch_module", lambda: fake_torch)

    devices = gpu.list_cuda_devices()
    assert len(devices) == 2
    assert devices[1].name == "GPU-B"

    device, index = gpu.get_best_device()
    assert device == "cuda"
    assert index == 1


def test_resolve_runtime_device_with_invalid_index_falls_back(monkeypatch) -> None:
    fake_torch = _FakeTorch([_FakeProps("GPU-A", 2 * 1024**3)])
    monkeypatch.setattr(gpu, "_get_torch_module", lambda: fake_torch)

    device, index = gpu.resolve_runtime_device("cuda:9")
    assert device == "cuda"
    assert index == 0


def test_resolve_runtime_cpu(monkeypatch) -> None:
    monkeypatch.setattr(gpu, "_get_torch_module", lambda: None)
    device, index = gpu.resolve_runtime_device("cpu")
    assert device == "cpu"
    assert index is None
