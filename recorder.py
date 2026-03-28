from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass

import numpy as np


@dataclass
class AudioDevice:
	name: str
	index: int


class AudioRecorder:
	def __init__(self, sample_rate: int = 16000, channels: int = 1) -> None:
		self.sample_rate = sample_rate
		self.channels = channels
		self._active_sample_rate = sample_rate
		self._stream = None
		self._buffer: list[np.ndarray] = []
		self._lock = threading.Lock()
		self._recording = False
		self._logger = logging.getLogger("presto.audio")

	def _sd(self):
		import sounddevice as sd

		return sd

	def list_input_devices(self) -> list[AudioDevice]:
		sd = self._sd()
		devices = sd.query_devices()
		result: list[AudioDevice] = []
		for idx, device in enumerate(devices):
			if int(device.get("max_input_channels", 0)) > 0:
				result.append(AudioDevice(name=str(device.get("name", f"Mic {idx}")), index=idx))
		return result

	def list_output_devices(self) -> list[AudioDevice]:
		sd = self._sd()
		devices = sd.query_devices()
		result: list[AudioDevice] = []
		for idx, device in enumerate(devices):
			if int(device.get("max_output_channels", 0)) > 0:
				result.append(AudioDevice(name=str(device.get("name", f"Speaker {idx}")), index=idx))
		return result

	def get_default_input_device_name(self) -> str | None:
		sd = self._sd()
		try:
			default_input, _default_output = sd.default.device
			if default_input is None or default_input < 0:
				return None
			info = sd.query_devices(default_input)
			return str(info.get("name"))
		except Exception:
			return None

	def get_default_output_device_name(self) -> str | None:
		sd = self._sd()
		try:
			_default_input, default_output = sd.default.device
			if default_output is None or default_output < 0:
				raise RuntimeError("No valid default output")
			info = sd.query_devices(default_output)
			name = str(info.get("name", "")).strip()
			if name:
				return name
		except Exception:
			pass

		preferred_tokens = ("pipewire", "pulse", "default")
		outputs = self.list_output_devices()
		for token in preferred_tokens:
			for device in outputs:
				if token in device.name.lower():
					return device.name
		return outputs[0].name if outputs else None

	def _resolve_device_index(self, device_name: str | None) -> int | None:
		if not device_name:
			return None
		needle = device_name.strip().lower()
		for d in self.list_input_devices():
			if d.name == device_name:
				return d.index
		for d in self.list_input_devices():
			name = d.name.lower()
			if name == needle or needle in name or name in needle:
				return d.index
		return None

	def _resolve_output_device_index(self, device_name: str | None) -> int | None:
		if not device_name:
			return None
		needle = device_name.strip().lower()
		for d in self.list_output_devices():
			if d.name == device_name:
				return d.index
		for d in self.list_output_devices():
			name = d.name.lower()
			if name == needle or needle in name or name in needle:
				return d.index
		return None

	def _probe_device_info(self, device_index: int | None) -> dict:
		sd = self._sd()
		if device_index is not None:
			return dict(sd.query_devices(device_index))
		try:
			default_input, _default_output = sd.default.device
			if default_input is not None and default_input >= 0:
				return dict(sd.query_devices(default_input))
		except Exception:
			pass
		return {}

	def _sample_rate_candidates(self, device_index: int | None) -> list[int]:
		info = self._probe_device_info(device_index)
		candidates: list[int] = []

		def add(rate: int | float | None) -> None:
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

		add(self.sample_rate)
		add(self._active_sample_rate)
		add(info.get("default_samplerate"))

		for rate in (48000, 44100, 32000, 22050, 16000):
			add(rate)

		return candidates

	def _channel_candidates(self, device_index: int | None) -> list[int]:
		info = self._probe_device_info(device_index)
		max_input_channels = int(info.get("max_input_channels", 0) or 0)
		candidates: list[int] = []

		def add(channels: int | None) -> None:
			if channels is None:
				return
			if channels <= 0:
				return
			if max_input_channels > 0 and channels > max_input_channels:
				return
			if channels not in candidates:
				candidates.append(channels)

		add(self.channels)
		add(1)
		add(2)
		if max_input_channels > 0:
			add(max_input_channels)

		return candidates or [1]

	def _resample_audio(self, audio: np.ndarray, src_rate: int, dst_rate: int) -> np.ndarray:
		if src_rate <= 0 or dst_rate <= 0 or src_rate == dst_rate:
			return audio.astype(np.float32)

		duration = len(audio) / float(src_rate)
		new_length = max(1, int(round(duration * dst_rate)))
		src_x = np.linspace(0.0, duration, num=len(audio), endpoint=False)
		dst_x = np.linspace(0.0, duration, num=new_length, endpoint=False)
		resampled = np.interp(dst_x, src_x, audio)
		return resampled.astype(np.float32)

	def play_audio(
		self,
		audio: np.ndarray,
		sample_rate: int,
		blocking: bool = True,
		output_device_name: str | None = None,
	) -> int:
		sd = self._sd()
		audio = np.asarray(audio, dtype=np.float32).reshape(-1)
		if audio.size == 0:
			raise RuntimeError("No recorded audio to play")

		# Normalize quiet microphone captures (common on webcam mics) for an audible preview.
		peak = float(np.max(np.abs(audio))) if audio.size else 0.0
		if peak > 1e-6:
			gain = min(8.0, 0.9 / peak)
			audio = np.clip(audio * gain, -1.0, 1.0).astype(np.float32)

		selected_output = self._resolve_output_device_index(output_device_name)
		try:
			_default_input, default_output = sd.default.device
		except Exception:
			default_output = None
		if selected_output is None:
			selected_output = default_output

		output_info: dict = {}
		if selected_output is not None and selected_output >= 0:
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
			candidate_audio = audio if rate == sample_rate else self._resample_audio(audio, sample_rate, rate)

			if hasattr(sd, "check_output_settings"):
				try:
					if selected_output is not None and selected_output >= 0:
						try:
							sd.check_output_settings(device=selected_output, channels=1, dtype="float32", samplerate=rate)
						except TypeError:
							sd.check_output_settings(channels=1, dtype="float32", samplerate=rate)
					else:
						sd.check_output_settings(channels=1, dtype="float32", samplerate=rate)
				except Exception as exc:
					last_error = exc
					continue

			try:
				if selected_output is not None and selected_output >= 0:
					try:
						sd.play(candidate_audio, rate, device=selected_output, blocking=blocking)
					except TypeError:
						sd.play(candidate_audio, rate, blocking=blocking)
				else:
					sd.play(candidate_audio, rate, blocking=blocking)
				if not blocking and hasattr(sd, "wait"):
					sd.wait()
				return rate
			except Exception as exc:
				last_error = exc
				if selected_output is not None and selected_output >= 0:
					try:
						sd.play(candidate_audio, rate, blocking=blocking)
						if not blocking and hasattr(sd, "wait"):
							sd.wait()
						return rate
					except Exception as fallback_exc:
						last_error = fallback_exc

		if last_error is not None:
			raise RuntimeError("Could not play microphone test audio on this output device") from last_error
		raise RuntimeError("Could not play microphone test audio")

	def start(self, device_name: str | None = None) -> None:
		if self._recording:
			return

		sd = self._sd()
		self._buffer = []

		selected_device = self._resolve_device_index(device_name)

		def callback(indata, frames, _time_info, status):  # noqa: ANN001
			if status:
				pass
			with self._lock:
				self._buffer.append(np.copy(indata[:, 0]))

		last_error: Exception | None = None
		requested_rate = self.sample_rate

		device_candidates: list[int | None] = [selected_device]
		if selected_device is not None:
			device_candidates.append(None)

		for candidate_device in device_candidates:
			for candidate_rate in self._sample_rate_candidates(candidate_device):
				for candidate_channels in self._channel_candidates(candidate_device):
					if hasattr(sd, "check_input_settings"):
						try:
							sd.check_input_settings(
								device=candidate_device,
								channels=candidate_channels,
								dtype="float32",
								samplerate=candidate_rate,
							)
						except Exception as exc:
							last_error = exc
							continue

					try:
						stream = sd.InputStream(
							samplerate=candidate_rate,
							channels=candidate_channels,
							dtype="float32",
							callback=callback,
							device=candidate_device,
						)
						stream.start()
						self._stream = stream
						self._active_sample_rate = candidate_rate
						self.sample_rate = candidate_rate
						self._recording = True
						if selected_device is not None and candidate_device is None:
							self._logger.warning(
								"Selected microphone could not be opened; falling back to system default input device",
							)
						if candidate_rate != requested_rate:
							self._logger.warning(
								"Input sample rate %s unsupported by selected microphone; using %s instead",
								requested_rate,
								candidate_rate,
							)
						if candidate_channels != self.channels:
							self._logger.warning(
								"Input channel count %s unsupported by selected microphone; using %s instead",
								self.channels,
								candidate_channels,
							)
						return
					except Exception as exc:
						last_error = exc

		if last_error is not None:
			raise RuntimeError("Could not open the selected microphone with a supported sample rate") from last_error
		raise RuntimeError("Could not open the selected microphone")

	def stop(self) -> tuple[np.ndarray, int]:
		if not self._recording:
			return np.array([], dtype=np.float32), self._active_sample_rate

		assert self._stream is not None
		self._stream.stop()
		self._stream.close()
		self._stream = None
		self._recording = False

		with self._lock:
			if not self._buffer:
				return np.array([], dtype=np.float32), self._active_sample_rate
			audio = np.concatenate(self._buffer, axis=0)
			self._buffer.clear()
		return audio.astype(np.float32), self._active_sample_rate

	def is_recording(self) -> bool:
		return self._recording

	def get_audio_snapshot(self) -> tuple[np.ndarray, int]:
		with self._lock:
			if not self._buffer:
				return np.array([], dtype=np.float32), self._active_sample_rate
			audio = np.concatenate(self._buffer, axis=0)
		return audio.astype(np.float32), self._active_sample_rate

	def record_for_seconds(self, seconds: float, device_name: str | None = None) -> tuple[np.ndarray, int]:
		self.start(device_name=device_name)
		time.sleep(max(0.1, seconds))
		return self.stop()

