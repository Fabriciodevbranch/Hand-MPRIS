"""Unit tests for wheel-safe bundled assets and MediaPipe model auto-download."""

from __future__ import annotations

import io
from pathlib import Path

import pytest

from hand_mpris import resources


def test_get_app_icon_path_finds_bundled_icon() -> None:
    icon = resources.get_app_icon_path()
    assert icon is not None
    assert icon.is_file()
    assert icon.name == "icon.png"


def test_ensure_model_returns_existing_without_network(tmp_path: Path, monkeypatch) -> None:
    existing = tmp_path / "hand_landmarker.task"
    existing.write_bytes(b"x" * 150_000)

    def _fail_urlopen(*_args, **_kwargs):
        raise AssertionError("Should not download when model already exists")

    monkeypatch.setattr(resources.urllib.request, "urlopen", _fail_urlopen)
    assert resources.ensure_hand_landmarker_model(existing) == existing


def test_ensure_model_auto_downloads_atomically(tmp_path: Path, monkeypatch) -> None:
    target = tmp_path / "nested" / "hand_landmarker.task"
    payload = b"M" * 120_000
    statuses: list[str] = []

    class _FakeResp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

    monkeypatch.setattr(resources.urllib.request, "urlopen", lambda _req, timeout=30.0: _FakeResp(payload))

    result = resources.ensure_hand_landmarker_model(target, on_status=statuses.append)
    assert result == target
    assert target.read_bytes() == payload
    assert not target.with_suffix(".task.tmp").exists()
    assert any("Downloading" in s for s in statuses)


def test_ensure_model_rejects_truncated_download(tmp_path: Path, monkeypatch) -> None:
    target = tmp_path / "hand_landmarker.task"

    class _FakeResp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

    monkeypatch.setattr(resources.urllib.request, "urlopen", lambda _req, timeout=30.0: _FakeResp(b"tiny"))

    with pytest.raises(RuntimeError, match="Could not download"):
        resources.ensure_hand_landmarker_model(target)
    assert not target.exists()
    assert not target.with_suffix(".task.tmp").exists()
