from __future__ import annotations

import sys

import main


def test_parse_args_settings(monkeypatch) -> None:
    monkeypatch.setattr(sys, "argv", ["main.py", "--settings"])
    args = main.parse_args()
    assert args.settings is True
    assert args.wizard is False


def test_parse_args_wizard(monkeypatch) -> None:
    monkeypatch.setattr(sys, "argv", ["main.py", "--wizard"])
    args = main.parse_args()
    assert args.wizard is True
    assert args.settings is False


def test_parse_args_history(monkeypatch) -> None:
    monkeypatch.setattr(sys, "argv", ["main.py", "--history"])
    args = main.parse_args()
    assert args.history is True
    assert args.settings is False
    assert args.wizard is False
