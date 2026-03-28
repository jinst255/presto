from __future__ import annotations

import threading

import numpy as np


def _play_tone(freq_hz: float, duration_ms: int, fade_ms: int = 12, sample_rate: int = 44100) -> None:
	import sounddevice as sd

	duration = duration_ms / 1000.0
	t = np.linspace(0, duration, int(sample_rate * duration), endpoint=False, dtype=np.float32)
	wave = 0.15 * np.sin(2 * np.pi * freq_hz * t)

	fade_samples = int(sample_rate * (fade_ms / 1000.0))
	if 0 < fade_samples < len(wave) // 2:
		fade_in = np.linspace(0, 1, fade_samples, dtype=np.float32)
		fade_out = np.linspace(1, 0, fade_samples, dtype=np.float32)
		wave[:fade_samples] *= fade_in
		wave[-fade_samples:] *= fade_out

	sd.play(wave, samplerate=sample_rate, blocking=False)


def play_start_beep(async_play: bool = True) -> None:
	if async_play:
		threading.Thread(target=_play_tone, args=(800.0, 100), daemon=True).start()
	else:
		_play_tone(800.0, 100)


def play_stop_beep(async_play: bool = True) -> None:
	if async_play:
		threading.Thread(target=_play_tone, args=(500.0, 100), daemon=True).start()
	else:
		_play_tone(500.0, 100)

