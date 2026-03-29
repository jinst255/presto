from __future__ import annotations

import threading
import logging

import numpy as np


_LOGGER = logging.getLogger("presto.audio.beep")


def _resolve_output_device_index(output_device_name: str | None) -> int | None:
	if not output_device_name:
		return None

	import sounddevice as sd

	needle = output_device_name.strip().lower()
	if not needle:
		return None

	try:
		devices = sd.query_devices()
	except Exception:
		return None

	for idx, device in enumerate(devices):
		if int(device.get("max_output_channels", 0)) <= 0:
			continue
		if str(device.get("name", "")) == output_device_name:
			return idx

	for idx, device in enumerate(devices):
		if int(device.get("max_output_channels", 0)) <= 0:
			continue
		name = str(device.get("name", "")).lower()
		if name == needle or needle in name or name in needle:
			return idx

	return None


def _resample_audio(audio: np.ndarray, src_rate: int, dst_rate: int) -> np.ndarray:
	if src_rate <= 0 or dst_rate <= 0 or src_rate == dst_rate:
		return audio.astype(np.float32)

	duration = len(audio) / float(src_rate)
	new_length = max(1, int(round(duration * dst_rate)))
	src_x = np.linspace(0.0, duration, num=len(audio), endpoint=False)
	dst_x = np.linspace(0.0, duration, num=new_length, endpoint=False)
	resampled = np.interp(dst_x, src_x, audio)
	return resampled.astype(np.float32)


def _play_tone(
	freq_hz: float,
	duration_ms: int,
	fade_ms: int = 12,
	sample_rate: int = 44100,
	output_device_name: str | None = None,
) -> None:
	import sounddevice as sd

	try:
		duration = duration_ms / 1000.0
		t = np.linspace(0, duration, int(sample_rate * duration), endpoint=False, dtype=np.float32)
		wave = 0.15 * np.sin(2 * np.pi * freq_hz * t)

		fade_samples = int(sample_rate * (fade_ms / 1000.0))
		if 0 < fade_samples < len(wave) // 2:
			fade_in = np.linspace(0, 1, fade_samples, dtype=np.float32)
			fade_out = np.linspace(1, 0, fade_samples, dtype=np.float32)
			wave[:fade_samples] *= fade_in
			wave[-fade_samples:] *= fade_out

		selected_output = _resolve_output_device_index(output_device_name)
		output_info: dict = {}
		if selected_output is not None:
			try:
				output_info = dict(sd.query_devices(selected_output))
			except Exception:
				output_info = {}

		candidates: list[int] = []

		def add_rate(rate: int | float | None) -> None:
			if rate is None:
				return
			try:
				value = int(rate)
			except Exception:
				return
			if value <= 0:
				return
			if value not in candidates:
				candidates.append(value)

		add_rate(output_info.get("default_samplerate"))
		add_rate(sample_rate)
		for rate in (48000, 44100, 32000, 22050, 16000):
			add_rate(rate)

		last_error: Exception | None = None
		for rate in candidates:
			candidate_wave = wave if rate == sample_rate else _resample_audio(wave, sample_rate, rate)
			try:
				if selected_output is not None:
					sd.play(candidate_wave, samplerate=rate, device=selected_output, blocking=True)
				else:
					sd.play(candidate_wave, samplerate=rate, blocking=True)
				return
			except Exception as exc:
				last_error = exc

		if last_error is not None:
			raise last_error
	except Exception:
		# Beep failures should never break recording. Keep this debug-only.
		_LOGGER.debug("Beep playback failed", exc_info=True)


def play_start_beep(async_play: bool = True, output_device_name: str | None = None) -> None:
	if async_play:
		# Run beep in a daemon worker so hotkey flow never blocks the UI thread.
		threading.Thread(
			target=_play_tone,
			args=(800.0, 100),
			kwargs={"output_device_name": output_device_name},
			daemon=True,
		).start()
	else:
		_play_tone(800.0, 100, output_device_name=output_device_name)


def play_stop_beep(async_play: bool = True, output_device_name: str | None = None) -> None:
	if async_play:
		# Run beep in a daemon worker so hotkey flow never blocks the UI thread.
		threading.Thread(
			target=_play_tone,
			args=(500.0, 100),
			kwargs={"output_device_name": output_device_name},
			daemon=True,
		).start()
	else:
		_play_tone(500.0, 100, output_device_name=output_device_name)

