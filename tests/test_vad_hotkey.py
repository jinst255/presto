from __future__ import annotations

import numpy as np

from hotkey import normalize_hotkey, pretty_hotkey
from vad import has_voice_activity, trim_trailing_silence


def test_pretty_hotkey_formatting() -> None:
    assert pretty_hotkey("<ctrl>+<alt>+space") == "Ctrl + Alt + Space"


def test_normalize_hotkey_space_alias() -> None:
    assert normalize_hotkey("<ctrl>+<alt>+space") == "<ctrl>+<alt>+<space>"


def test_normalize_hotkey_period_alias() -> None:
    assert normalize_hotkey("<ctrl>+<alt>+<period>") == "<ctrl>+<alt>+."


def test_vad_has_voice_activity() -> None:
    quiet = np.zeros(32000, dtype=np.float32)
    loud = quiet.copy()
    loud[100] = 0.4

    assert has_voice_activity(quiet) is False
    assert has_voice_activity(loud) is True


def test_trim_trailing_silence_reduces_audio_length() -> None:
    sr = 16000
    voice = np.ones(sr, dtype=np.float32) * 0.1
    silence = np.zeros(sr, dtype=np.float32)
    audio = np.concatenate([voice, silence])

    trimmed = trim_trailing_silence(audio, sr, threshold=0.01, min_silence_seconds=0.25)
    assert len(trimmed) < len(audio)
    assert len(trimmed) >= sr // 2
