"""Bundled resource lookup and automatic MediaPipe model download helpers."""

from __future__ import annotations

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
_MIN_VALID_MODEL_BYTES = 100_000  # Sanity check against truncated/HTML error pages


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
    """Locate the browser_extension/ directory when running from a checkout."""
    repo_ext = Path(__file__).resolve().parents[2] / "browser_extension"
    if repo_ext.is_dir():
        return repo_ext
    return None


def ensure_hand_landmarker_model(
    model_path: Path | None = None,
    url: str = HAND_LANDMARKER_URL,
    on_status: Callable[[str], None] | None = None,
    timeout: float = 30.0,
) -> Path:
    """Return path to ``hand_landmarker.task``, auto-downloading it on first run if missing."""
    candidate = model_path if model_path is not None else default_model_path()
    if candidate.is_file() and candidate.stat().st_size >= _MIN_VALID_MODEL_BYTES:
        return candidate

    # If default_model_path() points inside a read-only site-packages tree, use user data dir
    target = candidate
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        target = user_data_dir() / "hand_landmarker.task"
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.is_file() and target.stat().st_size >= _MIN_VALID_MODEL_BYTES:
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
        with urllib.request.urlopen(req, timeout=timeout) as resp, tmp_path.open("wb") as out:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                out.write(chunk)

        if tmp_path.stat().st_size < _MIN_VALID_MODEL_BYTES:
            raise RuntimeError("Downloaded hand_landmarker.task appears incomplete")

        os.replace(tmp_path, target)
        logger.info("Downloaded MediaPipe hand model to %s", target)
        return target
    except Exception as exc:
        try:
            if tmp_path.exists():
                tmp_path.unlink()
        except OSError:
            pass
        raise RuntimeError(
            f"Could not download MediaPipe hand_landmarker.task automatically ({exc}). "
            f"Download it manually from {url} into {target}."
        ) from exc
