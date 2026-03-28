from __future__ import annotations

import wave
from io import BytesIO
from urllib import request
from urllib.error import HTTPError, URLError

import numpy as np

from backends.base import BaseBackend


class OpenAIBackend(BaseBackend):
	def __init__(self, api_key: str, model_name: str = "gpt-4o-transcribe") -> None:
		self.api_key = api_key.strip()
		self.model_name = model_name
		self._client = None

	def _audio_to_wav_bytes(self, audio_data: np.ndarray, sample_rate: int) -> bytes:
		clipped = np.clip(audio_data, -1.0, 1.0)
		pcm = (clipped * 32767.0).astype(np.int16)

		bio = BytesIO()
		with wave.open(bio, "wb") as wf:
			wf.setnchannels(1)
			wf.setsampwidth(2)
			wf.setframerate(sample_rate)
			wf.writeframes(pcm.tobytes())
		return bio.getvalue()

	def _ensure_client(self):
		if self._client is not None:
			return self._client

		from openai import OpenAI

		self._client = OpenAI(api_key=self.api_key)
		return self._client

	def transcribe(self, audio_data: np.ndarray, sample_rate: int, language: str) -> str:
		if not self.api_key:
			raise RuntimeError("OpenAI API key is missing")

		wav_bytes = self._audio_to_wav_bytes(audio_data, sample_rate)
		client = self._ensure_client()

		audio_file = BytesIO(wav_bytes)
		audio_file.name = "audio.wav"
		kwargs = {
			"model": self.model_name,
			"file": audio_file,
		}
		if language and language != "auto":
			kwargs["language"] = language

		response = client.audio.transcriptions.create(**kwargs)

		if hasattr(response, "text"):
			return str(response.text).strip()
		if isinstance(response, dict):
			return str(response.get("text", "")).strip()
		return ""

	def is_available(self) -> bool:
		if not self.api_key:
			return False
		try:
			import openai  # noqa: F401

			return True
		except Exception:
			return False

	def verify_api_key(self, timeout: float = 5.0) -> tuple[bool, str]:
		if not self.api_key:
			return False, "API key missing"

		req = request.Request(
			"https://api.openai.com/v1/models",
			headers={"Authorization": f"Bearer {self.api_key}"},
		)
		try:
			with request.urlopen(req, timeout=timeout) as resp:
				if 200 <= resp.status < 300:
					return True, "Valid"
				return False, f"Unexpected status: {resp.status}"
		except HTTPError as exc:
			if exc.code in {401, 403}:
				return False, "Invalid API key"
			return False, f"HTTP error: {exc.code}"
		except URLError:
			return False, "Network error"
		except Exception as exc:
			return False, str(exc)

	def get_friendly_name(self) -> str:
		return "Accurate Cloud (OpenAI)"

