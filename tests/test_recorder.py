from __future__ import annotations

import numpy as np

from recorder import AudioRecorder


class _FakeInputStream:
    def __init__(self, samplerate, channels, dtype, callback, device=None):
        self.callback = callback
        self.started = False

    def start(self):
        self.started = True
        indata = np.ones((8, 1), dtype=np.float32) * 0.25
        self.callback(indata, 8, None, None)

    def stop(self):
        self.started = False

    def close(self):
        self.started = False


class _FakeSD:
    InputStream = _FakeInputStream

    def __init__(self):
        self.default = type("D", (), {"device": (0, 1)})
        self.play_calls = []

    def query_devices(self, idx=None):
        devices = [
            {"name": "Mic A", "max_input_channels": 1, "default_samplerate": 48000},
            {"name": "Speaker", "max_input_channels": 0, "default_samplerate": 48000},
        ]
        if idx is None:
            return devices
        return devices[idx]

    def check_input_settings(self, device=None, channels=None, dtype=None, samplerate=None):
        if int(samplerate) == 16000:
            raise RuntimeError("unsupported sample rate")
        return None

    def check_output_settings(self, channels=None, dtype=None, samplerate=None):
        if int(samplerate) == 16000:
            raise RuntimeError("unsupported output rate")
        return None

    def play(self, audio, samplerate, blocking=True):
        self.play_calls.append((len(audio), int(samplerate), blocking))

    def wait(self):
        return None


def test_list_input_devices_and_recording(monkeypatch) -> None:
    rec = AudioRecorder(sample_rate=16000, channels=1)
    fake_sd = _FakeSD()
    monkeypatch.setattr(rec, "_sd", lambda: fake_sd)

    devices = rec.list_input_devices()
    assert len(devices) == 1
    assert devices[0].name == "Mic A"

    rec.start(device_name="Mic A")
    snapshot, _ = rec.get_audio_snapshot()
    assert len(snapshot) == 8
    audio, sr = rec.stop()

    assert sr == 48000
    assert len(audio) == 8
    assert np.isclose(audio.mean(), 0.25)


def test_recording_falls_back_to_device_default_rate(monkeypatch) -> None:
    rec = AudioRecorder(sample_rate=16000, channels=1)
    fake_sd = _FakeSD()
    monkeypatch.setattr(rec, "_sd", lambda: fake_sd)

    rec.start(device_name="Mic A")
    _audio, sr = rec.stop()

    assert sr == 48000


def test_default_input_device_name(monkeypatch) -> None:
    rec = AudioRecorder(sample_rate=16000, channels=1)
    fake_sd = _FakeSD()
    monkeypatch.setattr(rec, "_sd", lambda: fake_sd)

    assert rec.get_default_input_device_name() == "Mic A"


def test_play_audio_falls_back_to_supported_output_rate(monkeypatch) -> None:
    rec = AudioRecorder(sample_rate=16000, channels=1)
    fake_sd = _FakeSD()
    monkeypatch.setattr(rec, "_sd", lambda: fake_sd)

    audio = np.ones(800, dtype=np.float32) * 0.05
    rate = rec.play_audio(audio, 16000, blocking=True)

    assert rate == 48000
    assert fake_sd.play_calls
    assert fake_sd.play_calls[-1][1] == 48000


def test_recording_falls_back_to_default_input_device_when_selected_fails(monkeypatch) -> None:
    rec = AudioRecorder(sample_rate=16000, channels=1)

    class _SDSelectedDeviceFails:
        def __init__(self):
            self.default = type("D", (), {"device": (1, 1)})

        def query_devices(self, idx=None):
            devices = [
                {"name": "Mic A", "max_input_channels": 1, "default_samplerate": 16000},
                {"name": "Mic B", "max_input_channels": 1, "default_samplerate": 16000},
            ]
            if idx is None:
                return devices
            return devices[idx]

        def check_input_settings(self, device=None, channels=None, dtype=None, samplerate=None):
            return None

        def InputStream(self, samplerate, channels, dtype, callback, device=None):
            if device == 0:
                raise RuntimeError("selected mic cannot be opened")

            class _Stream:
                def __init__(self):
                    self._callback = callback

                def start(self):
                    indata = np.ones((8, 1), dtype=np.float32) * 0.3
                    self._callback(indata, 8, None, None)

                def stop(self):
                    return None

                def close(self):
                    return None

            return _Stream()

    fake_sd = _SDSelectedDeviceFails()
    monkeypatch.setattr(rec, "_sd", lambda: fake_sd)

    rec.start(device_name="Mic A")
    audio, sr = rec.stop()

    assert sr == 16000
    assert len(audio) == 8
    assert np.isclose(audio.mean(), 0.3)
