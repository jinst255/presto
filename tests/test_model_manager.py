from __future__ import annotations

from pathlib import Path

import model_manager


def test_is_local_model_downloaded_true_when_snapshot_has_files(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(model_manager.Path, "home", lambda: tmp_path)
    repo_dir = tmp_path / ".cache" / "huggingface" / "hub" / model_manager.MODEL_REPOS["small"]
    snapshot_dir = repo_dir / "snapshots" / "abc123"
    snapshot_dir.mkdir(parents=True)
    (snapshot_dir / "model.bin").write_bytes(b"ok")

    assert model_manager.is_local_model_downloaded("small") is True


def test_delete_local_model_removes_repo(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(model_manager.Path, "home", lambda: tmp_path)
    repo_dir = tmp_path / ".cache" / "huggingface" / "hub" / model_manager.MODEL_REPOS["base"]
    nested = repo_dir / "snapshots" / "s1"
    nested.mkdir(parents=True)
    (nested / "weights.bin").write_bytes(b"123")

    assert model_manager.delete_local_model("base") is True
    assert repo_dir.exists() is False


def test_delete_local_model_missing_returns_false(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setattr(model_manager.Path, "home", lambda: tmp_path)

    assert model_manager.delete_local_model("medium") is False
