from __future__ import annotations

import numpy as np


def trim_trailing_silence(
	audio_data: np.ndarray,
	sample_rate: int,
	threshold: float = 0.004,
	min_silence_seconds: float = 0.45,
) -> np.ndarray:
	"""
	Trim trailing silence using a light energy-based heuristic.
	If the heuristic cannot find a clean boundary, original audio is returned.
	"""
	if audio_data.size == 0:
		return audio_data

	window = max(1, int(sample_rate * 0.02))
	silence_samples = int(sample_rate * min_silence_seconds)
	abs_audio = np.abs(audio_data)

	if len(abs_audio) < window:
		return audio_data

	# Moving-average envelope for robust silence detection.
	kernel = np.ones(window, dtype=np.float32) / window
	envelope = np.convolve(abs_audio, kernel, mode="same")

	tail = envelope[::-1]
	silent_run = 0
	cut_from_end = 0
	for i, v in enumerate(tail):
		if v < threshold:
			silent_run += 1
			if silent_run >= silence_samples:
				cut_from_end = i + 1
				break
		else:
			silent_run = 0

	if cut_from_end <= 0:
		return audio_data

	keep = max(0, len(audio_data) - cut_from_end)
	if keep < int(sample_rate * 0.2):
		return audio_data

	return audio_data[:keep]


def has_voice_activity(audio_data: np.ndarray, threshold: float = 0.004) -> bool:
	if audio_data.size == 0:
		return False
	return float(np.max(np.abs(audio_data))) >= threshold

