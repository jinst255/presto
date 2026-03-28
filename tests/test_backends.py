from __future__ import annotations

import sys
import types

import numpy as np

from backends.deepgram import DeepgramBackend
from backends.local import LocalBackend
from backends.openai import OpenAIBackend


class _Segment:
    def __init__(self, text: str) -> None:
        self.text = text


def test_local_backend_transcribe_with_mocked_whisper(monkeypatch) -> None:
    class FakeModel:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

        def transcribe(self, wav_path, language=None, initial_prompt=None, vad_filter=False):
            return ([_Segment("hello"), _Segment(" world")], {"language": language})

    fake_mod = types.SimpleNamespace(WhisperModel=FakeModel)
    monkeypatch.setitem(sys.modules, "faster_whisper", fake_mod)

    backend = LocalBackend(model_name="small", device="cpu")
    audio = np.zeros(16000, dtype=np.float32)
    text = backend.transcribe(audio, 16000, "en")

    assert text == "hello world"
    assert backend.is_available() is True


def test_deepgram_backend_transcribe_with_mocked_client(monkeypatch) -> None:
    class FakeResponse:
        def to_dict(self):
            return {
                "results": {
                    "channels": [
                        {
                            "alternatives": [
                                {"transcript": "deepgram text"}
                            ]
                        }
                    ]
                }
            }

    class FakeV:
        def transcribe_file(self, payload, options):
            assert "buffer" in payload
            return FakeResponse()

    class FakePrerecorded:
        def v(self, version):
            assert version == "1"
            return FakeV()

    class FakeListen:
        prerecorded = FakePrerecorded()

    class FakeClient:
        def __init__(self, key):
            self.key = key
            self.listen = FakeListen()

    class FakeOptions:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    fake_mod = types.SimpleNamespace(DeepgramClient=FakeClient, PrerecordedOptions=FakeOptions)
    monkeypatch.setitem(sys.modules, "deepgram", fake_mod)

    backend = DeepgramBackend(api_key="test")
    audio = np.zeros(16000, dtype=np.float32)
    out = backend.transcribe(audio, 16000, "en")
    assert out == "deepgram text"


def test_openai_backend_transcribe_with_mocked_client(monkeypatch) -> None:
    class FakeTranscriptions:
        def create(self, **kwargs):
            assert kwargs["model"] == "gpt-4o-transcribe"
            return types.SimpleNamespace(text="openai text")

    class FakeAudio:
        transcriptions = FakeTranscriptions()

    class FakeClient:
        def __init__(self, api_key):
            self.api_key = api_key
            self.audio = FakeAudio()

    fake_mod = types.SimpleNamespace(OpenAI=FakeClient)
    monkeypatch.setitem(sys.modules, "openai", fake_mod)

    backend = OpenAIBackend(api_key="test")
    audio = np.zeros(16000, dtype=np.float32)
    out = backend.transcribe(audio, 16000, "en")
    assert out == "openai text"


def test_cloud_backend_unavailable_without_key() -> None:
    assert DeepgramBackend(api_key="").is_available() is False
    assert OpenAIBackend(api_key="").is_available() is False
