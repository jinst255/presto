from __future__ import annotations

import tempfile
import wave
from pathlib import Path

import numpy as np

from backends.base import BaseBackend


MODEL_ALIASES = {
	"quick": "base",
	"base": "base",
	"balanced": "small",
	"small": "small",
	"accurate": "medium",
	"medium": "medium",
	"best": "large-v3",
	"large-v3": "large-v3",
}


class LocalBackend(BaseBackend):
	def __init__(
		self,
		model_name: str = "small",
		device: str = "cpu",
		device_index: int | None = None,
		compute_type: str = "auto",
		initial_prompt: str = "",
	) -> None:
		self.model_name = MODEL_ALIASES.get(model_name, model_name)
		self.device = device
		self.device_index = device_index
		self.compute_type = compute_type
		self.initial_prompt = initial_prompt.strip()
		self._model = None

	def _audio_to_wav_path(self, audio_data: np.ndarray, sample_rate: int) -> Path:
		clipped = np.clip(audio_data, -1.0, 1.0)
		pcm = (clipped * 32767.0).astype(np.int16)

		with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
			wav_path = Path(tmp.name)

		with wave.open(str(wav_path), "wb") as wf:
			wf.setnchannels(1)
			wf.setsampwidth(2)
			wf.setframerate(sample_rate)
			wf.writeframes(pcm.tobytes())

		return wav_path

	def _ensure_model(self) -> None:
		if self._model is not None:
			return

		from faster_whisper import WhisperModel

		kwargs = {
			"model_size_or_path": self.model_name,
			"device": self.device,
			"compute_type": self.compute_type,
		}
		if self.device == "cuda" and self.device_index is not None:
			kwargs["device_index"] = self.device_index

		self._model = WhisperModel(**kwargs)

	def transcribe(self, audio_data: np.ndarray, sample_rate: int, language: str) -> str:
		self._ensure_model()
		wav_path = self._audio_to_wav_path(audio_data, sample_rate)
		try:
			lang = None if not language or language == "auto" else language
			segments, _info = self._model.transcribe(
				str(wav_path),
				language=lang,
				initial_prompt=self.initial_prompt or None,
				vad_filter=False,
			)
			text = "".join(segment.text for segment in segments).strip()
			return text
		finally:
			try:
				wav_path.unlink(missing_ok=True)
			except Exception:
				pass

	def is_available(self) -> bool:
		try:
			import faster_whisper  # noqa: F401

			return True
		except Exception:
			return False

	def get_friendly_name(self) -> str:
		return "On My Computer"

