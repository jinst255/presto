from __future__ import annotations

from formatting import format_transcript


def test_formatting_plain() -> None:
    out = format_transcript("  hello   world  ", mode="plain", add_punctuation=False)
    assert out == "hello world"


def test_formatting_punctuated() -> None:
    out = format_transcript("hello world", mode="punctuated", add_punctuation=True)
    assert out == "Hello world."


def test_formatting_smart_capitalizes_sentences() -> None:
    out = format_transcript("hello world. this is presto", mode="smart", add_punctuation=True)
    assert out == "Hello world. This is presto."
