from __future__ import annotations

from abc import ABC, abstractmethod

import numpy as np


class BaseBackend(ABC):
	@abstractmethod
	def transcribe(self, audio_data: np.ndarray, sample_rate: int, language: str) -> str:
		raise NotImplementedError

	@abstractmethod
	def is_available(self) -> bool:
		"""Check whether this backend is ready to run."""
		raise NotImplementedError

	@abstractmethod
	def get_friendly_name(self) -> str:
		raise NotImplementedError

