"""Bundled resource lookup and SHA-256-verified MediaPipe model download helpers."""

from __future__ import annotations

import hashlib
import logging
import os
import urllib.request
from pathlib import Path
from typing import Callable

from hand_mpris import __version__
from hand_mpris.config import default_model_path
from hand_mpris.platform_info import is_windows

logger = logging.getLogger(__name__)

HAND_LANDMARKER_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
)
# Pinned SHA-256 digest of the official MediaPipe float16/1 hand_landmarker.task model
HAND_LANDMARKER_SHA256 = (
    "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1"
)
_MIN_VALID_MODEL_BYTES = 100_000  # Sanity check against truncated/HTML error pages


def compute_sha256(path: Path) -> str:
    """Compute lowercase hexadecimal SHA-256 digest of a file."""
    hasher = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def verify_file_sha256(path: Path, expected_sha256: str) -> bool:
    """Return True if file exists and its SHA-256 matches expected_sha256."""
    if not path.is_file():
        return False
    return compute_sha256(path).lower() == expected_sha256.strip().lower()


def user_data_dir() -> Path:
    """Return the writable per-user data directory for Hand MPRIS."""
    if is_windows():
        local_appdata = os.environ.get("LOCALAPPDATA")
        base = Path(local_appdata) if local_appdata else Path.home() / "AppData" / "Local"
        return base / "hand-mpris"
    xdg_data = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg_data) if xdg_data else Path.home() / ".local" / "share"
    return base / "hand-mpris"


def get_app_icon_path() -> Path | None:
    """Locate the bundled app icon (works both in editable repos and wheel installs)."""
    pkg_icon = Path(__file__).resolve().parent / "data" / "icon.png"
    if pkg_icon.is_file():
        return pkg_icon
    repo_icon = Path(__file__).resolve().parents[2] / "assets" / "icon.png"
    if repo_icon.is_file():
        return repo_icon
    return None


def get_extension_dir() -> Path | None:
    """Locate the companion MV3 browser_extension directory.

    Works identically in editable checkouts, wheel installs (pip install hand-mpris),
    and standalone packaged binaries by checking bundled package data first.
    """
    pkg_ext = Path(__file__).resolve().parent / "data" / "browser_extension"
    if (pkg_ext / "manifest.json").is_file():
        return pkg_ext
    repo_ext = Path(__file__).resolve().parents[2] / "browser_extension"
    if (repo_ext / "manifest.json").is_file():
        return repo_ext
    return None


def ensure_hand_landmarker_model(
    model_path: Path | None = None,
    url: str = HAND_LANDMARKER_URL,
    expected_sha256: str | None = HAND_LANDMARKER_SHA256,
    on_status: Callable[[str], None] | None = None,
    timeout: float = 30.0,
) -> Path:
    """Return path to ``hand_landmarker.task``, auto-downloading and verifying SHA-256 if missing."""
    candidate = model_path if model_path is not None else default_model_path()
    if candidate.is_file() and candidate.stat().st_size >= _MIN_VALID_MODEL_BYTES:
        if expected_sha256 and not verify_file_sha256(candidate, expected_sha256):
            logger.warning(
                "Existing model at %s failed SHA-256 verification; re-downloading",
                candidate,
            )
        else:
            return candidate

    # If default_model_path() points inside a read-only site-packages tree, use user data dir
    target = candidate
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        target = user_data_dir() / "hand_landmarker.task"
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_file() and target.stat().st_size >= _MIN_VALID_MODEL_BYTES:
            if not expected_sha256 or verify_file_sha256(target, expected_sha256):
                return target

    if on_status is not None:
        on_status("Downloading MediaPipe hand tracking model (~7.5 MB)…")
    logger.info("MediaPipe hand model not found; downloading to %s", target)

    tmp_path = target.with_suffix(".task.tmp")
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": f"HandMPRIS/{__version__}"},
        )
        hasher = hashlib.sha256()
        with urllib.request.urlopen(req, timeout=timeout) as resp, tmp_path.open("wb") as out:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                hasher.update(chunk)
                out.write(chunk)

        if tmp_path.stat().st_size < _MIN_VALID_MODEL_BYTES:
            raise RuntimeError("Downloaded hand_landmarker.task appears incomplete")

        digest = hasher.hexdigest().lower()
        if expected_sha256 and digest != expected_sha256.strip().lower():
            raise RuntimeError(
                f"SHA-256 mismatch for downloaded hand_landmarker.task "
                f"(expected {expected_sha256}, got {digest})"
            )

        os.replace(tmp_path, target)
        logger.info("Downloaded & verified MediaPipe hand model (%s)", digest[:12])
        return target
    except Exception as exc:
        try:
            if tmp_path.exists():
                tmp_path.unlink()
        except OSError:
            pass
        raise RuntimeError(
            f"Could not download verified MediaPipe hand_landmarker.task ({exc}). "
            f"Download it manually from {url} into {target}."
        ) from exc
