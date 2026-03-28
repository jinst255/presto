from __future__ import annotations

import wave
from io import BytesIO
from urllib import request
from urllib.error import HTTPError, URLError

import numpy as np

from backends.base import BaseBackend


class DeepgramBackend(BaseBackend):
	def __init__(self, api_key: str, model_name: str = "nova-3") -> None:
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

		from deepgram import DeepgramClient

		self._client = DeepgramClient(self.api_key)
		return self._client

	def transcribe(self, audio_data: np.ndarray, sample_rate: int, language: str) -> str:
		if not self.api_key:
			raise RuntimeError("Deepgram API key is missing")

		from deepgram import PrerecordedOptions

		wav_bytes = self._audio_to_wav_bytes(audio_data, sample_rate)
		client = self._ensure_client()
		payload = {"buffer": wav_bytes}

		options_kwargs = {
			"model": self.model_name,
			"smart_format": True,
			"punctuate": True,
		}
		if language and language != "auto":
			options_kwargs["language"] = language
		options = PrerecordedOptions(**options_kwargs)

		response = client.listen.prerecorded.v("1").transcribe_file(payload, options)

		if hasattr(response, "to_dict"):
			data = response.to_dict()
		elif isinstance(response, dict):
			data = response
		else:
			data = {}

		try:
			return (
				data["results"]["channels"][0]["alternatives"][0]["transcript"].strip()
			)
		except Exception as exc:
			raise RuntimeError("Unexpected Deepgram response format") from exc

	def is_available(self) -> bool:
		if not self.api_key:
			return False
		try:
			import deepgram  # noqa: F401

			return True
		except Exception:
			return False

	def verify_api_key(self, timeout: float = 5.0) -> tuple[bool, str]:
		if not self.api_key:
			return False, "API key missing"

		req = request.Request(
			"https://api.deepgram.com/v1/projects",
			headers={"Authorization": f"Token {self.api_key}", "Accept": "application/json"},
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
		return "Fast Cloud (Deepgram)"

