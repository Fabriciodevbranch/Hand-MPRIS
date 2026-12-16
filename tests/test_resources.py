"""Unit tests for wheel-safe bundled assets and MediaPipe model auto-download."""

from __future__ import annotations

import hashlib
import io
from pathlib import Path

import pytest

from hand_mpris import resources


def test_get_app_icon_path_finds_bundled_icon() -> None:
    icon = resources.get_app_icon_path()
    assert icon is not None
    assert icon.is_file()
    assert icon.name == "icon.png"


def test_get_extension_dir_finds_bundled_extension_and_matches_source() -> None:
    ext_dir = resources.get_extension_dir()
    assert ext_dir is not None
    assert (ext_dir / "manifest.json").is_file()
    assert (ext_dir / "background.js").is_file()

    repo_ext = Path(__file__).resolve().parents[1] / "browser_extension"
    if repo_ext.is_dir():
        assert (ext_dir / "manifest.json").read_text(encoding="utf-8") == (
            repo_ext / "manifest.json"
        ).read_text(encoding="utf-8")
        assert (ext_dir / "background.js").read_text(encoding="utf-8") == (
            repo_ext / "background.js"
        ).read_text(encoding="utf-8")


def test_ensure_model_returns_existing_without_network(tmp_path: Path, monkeypatch) -> None:
    existing = tmp_path / "hand_landmarker.task"
    payload = b"x" * 150_000
    existing.write_bytes(payload)
    digest = hashlib.sha256(payload).hexdigest()

    def _fail_urlopen(*_args, **_kwargs):
        raise AssertionError("Should not download when model already exists")

    monkeypatch.setattr(resources.urllib.request, "urlopen", _fail_urlopen)
    assert resources.ensure_hand_landmarker_model(existing, expected_sha256=digest) == existing


def test_ensure_model_auto_downloads_atomically(tmp_path: Path, monkeypatch) -> None:
    target = tmp_path / "nested" / "hand_landmarker.task"
    payload = b"M" * 120_000
    digest = hashlib.sha256(payload).hexdigest()
    statuses: list[str] = []

    class _FakeResp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

    monkeypatch.setattr(resources.urllib.request, "urlopen", lambda _req, timeout=30.0: _FakeResp(payload))

    result = resources.ensure_hand_landmarker_model(
        target, expected_sha256=digest, on_status=statuses.append
    )
    assert result == target
    assert target.read_bytes() == payload
    assert not target.with_suffix(".task.tmp").exists()
    assert any("Downloading" in s for s in statuses)


def test_ensure_model_rejects_sha256_mismatch(tmp_path: Path, monkeypatch) -> None:
    target = tmp_path / "hand_landmarker.task"
    tampered = b"T" * 120_000

    class _FakeResp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

    monkeypatch.setattr(resources.urllib.request, "urlopen", lambda _req, timeout=30.0: _FakeResp(tampered))

    with pytest.raises(RuntimeError, match="SHA-256 mismatch"):
        resources.ensure_hand_landmarker_model(target)
    assert not target.exists()
    assert not target.with_suffix(".task.tmp").exists()


def test_ensure_model_redownloads_corrupted_cached_file(tmp_path: Path, monkeypatch) -> None:
    target = tmp_path / "hand_landmarker.task"
    target.write_bytes(b"corrupted" * 20_000)
    good = b"G" * 120_000
    good_digest = hashlib.sha256(good).hexdigest()

    class _FakeResp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

    monkeypatch.setattr(resources.urllib.request, "urlopen", lambda _req, timeout=30.0: _FakeResp(good))

    result = resources.ensure_hand_landmarker_model(target, expected_sha256=good_digest)
    assert result == target
    assert target.read_bytes() == good


def test_repo_hand_landmarker_matches_pinned_sha256() -> None:
    repo_model = Path(__file__).resolve().parents[1] / "assets" / "hand_landmarker.task"
    if repo_model.is_file():
        assert resources.verify_file_sha256(repo_model, resources.HAND_LANDMARKER_SHA256)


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


def test_hand_tracker_enforces_sha256_even_when_model_file_exists(
    tmp_path: Path, monkeypatch
) -> None:
    """HandTracker must verify existing files via resources.py, never bypassing SHA-256."""
    from hand_mpris import tracker as tracker_mod

    tampered = tmp_path / "hand_landmarker.task"
    tampered.write_bytes(b"tampered" * 20_000)

    create_called = False

    def _forbid_create(*_args, **_kwargs):
        nonlocal create_called
        create_called = True
        raise AssertionError("MediaPipe should never load an unverified model")

    monkeypatch.setattr(
        tracker_mod.mp_vision.HandLandmarker,
        "create_from_options",
        staticmethod(_forbid_create),
    )

    # 1. With auto_download=False, tampered existing file MUST be rejected before MediaPipe loads it
    with pytest.raises(RuntimeError, match="SHA-256"):
        tracker_mod.HandTracker(model_path=tampered, auto_download=False)
    assert create_called is False

    # 2. With auto_download=True, existing file STILL goes through ensure_hand_landmarker_model
    ensure_calls: list[Path] = []

    def _fake_ensure(path: Path, expected_sha256=None):
        ensure_calls.append(path)
        raise RuntimeError("Verified download required")

    monkeypatch.setattr(tracker_mod, "ensure_hand_landmarker_model", _fake_ensure)
    with pytest.raises(RuntimeError, match="Verified download required"):
        tracker_mod.HandTracker(model_path=tampered, auto_download=True)
    assert ensure_calls == [tampered]
    assert create_called is False
