from __future__ import annotations

import re


def _collapse_spaces(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _capitalize_sentences(text: str) -> str:
    if not text:
        return text
    text = text[0].upper() + text[1:]

    def repl(match):
        return match.group(1) + match.group(2).upper()

    return re.sub(r"([.!?]\s+)([a-z])", repl, text)


def _ensure_terminal_punctuation(text: str) -> str:
    if not text:
        return text
    if text[-1] in ".!?":
        return text
    return text + "."


def format_transcript(text: str, mode: str, add_punctuation: bool) -> str:
    normalized = _collapse_spaces(text)
    if not normalized:
        return ""

    selected = (mode or "punctuated").lower().strip()

    if selected == "plain":
        return normalized

    if selected == "smart":
        smart = _capitalize_sentences(normalized)
        if add_punctuation:
            smart = _ensure_terminal_punctuation(smart)
        return smart

    # Default: punctuated
    punctuated = normalized
    punctuated = _capitalize_sentences(punctuated)
    if add_punctuation:
        punctuated = _ensure_terminal_punctuation(punctuated)
    return punctuated
