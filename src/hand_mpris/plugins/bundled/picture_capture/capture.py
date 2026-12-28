"""Hands-free Picture Capture state machine and cross-platform Pictures writer.

Uses only ``hand_mpris_sdk`` and standard/domain libraries (no private core imports).
"""

from __future__ import annotations

import logging
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from hand_mpris_sdk import (
    BasicHandPose,
    VisionFrame,
    classify_basic_hand_pose,
    compute_palm_metrics,
)

logger = logging.getLogger(__name__)

_DEFAULT_DATE_PATTERN = "dd-MM-yy"
_UNSAFE_PATH_CHARS = re.compile(r'[/\\:*?"<>|\x00]+')


def _is_windows() -> bool:
    return sys.platform in ("win32", "cygwin", "msys")


@dataclass
class PictureConfig:
    """Configuration parameters for the Picture Capture bundled plugin."""

    picture_countdown_sec: int = 3
    picture_date_format: str = _DEFAULT_DATE_PATTERN
    pose_responsiveness: float = 0.65
    open_close_window_sec: float = 1.00

    def clamp(self) -> "PictureConfig":
        self.picture_countdown_sec = max(1, min(15, int(round(self.picture_countdown_sec))))
        if not isinstance(self.picture_date_format, str) or not self.picture_date_format.strip():
            self.picture_date_format = _DEFAULT_DATE_PATTERN
        else:
            self.picture_date_format = self.picture_date_format.strip()
        self.pose_responsiveness = max(0.1, min(1.0, float(self.pose_responsiveness)))
        self.open_close_window_sec = max(0.4, min(2.5, float(self.open_close_window_sec)))
        return self

    @property
    def pose_debounce_frames(self) -> int:
        frames = round(6 - ((self.pose_responsiveness - 0.1) / 0.9) * 4)
        return max(2, min(6, int(frames)))


@dataclass(frozen=True)
class PictureSnapshot:
    """State emitted every frame while in Picture Capture Mode."""

    pose: BasicHandPose
    raw_pose: BasicHandPose
    palm_center: tuple[float, float] | None
    counting_down: bool
    remaining_sec: float
    total_sec: int
    trigger_capture: bool
    flash_alpha: float = 0.0


def _get_windows_pictures_dir() -> Path | None:
    """Resolve the user's Pictures folder via Win32 SHGetKnownFolderPath(FOLDERID_Pictures)."""
    try:
        import ctypes
        from ctypes import wintypes

        class _GUID(ctypes.Structure):
            _fields_ = [
                ("Data1", wintypes.DWORD),
                ("Data2", wintypes.WORD),
                ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8),
            ]

        # FOLDERID_Pictures = {33E28130-4E1E-4676-835A-98395C3BC3BB}
        folder_id = _GUID(
            0x33E28130,
            0x4E1E,
            0x4676,
            (ctypes.c_ubyte * 8)(0x83, 0x5A, 0x98, 0x39, 0x5C, 0x3B, 0xC3, 0xBB),
        )
        p_path = ctypes.c_wchar_p()
        hr = ctypes.windll.shell32.SHGetKnownFolderPath(
            ctypes.byref(folder_id), 0, None, ctypes.byref(p_path)
        )
        if hr == 0 and p_path.value:
            resolved = Path(p_path.value)
            ctypes.windll.ole32.CoTaskMemFree(p_path)
            return resolved
    except Exception:
        pass
    return None


def get_user_pictures_dir() -> Path:
    """Resolve the user's Pictures directory across Linux (XDG) and Windows (Known Folders)."""
    if _is_windows():
        win_pic = _get_windows_pictures_dir()
        if win_pic is not None:
            return win_pic
        return Path.home() / "Pictures"

    try:
        out = subprocess.check_output(
            ["xdg-user-dir", "PICTURES"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=1.5,
        ).strip()
        if out:
            return Path(out).expanduser()
    except Exception:
        pass

    xdg_cfg = os.environ.get("XDG_CONFIG_HOME")
    user_dirs = (Path(xdg_cfg) if xdg_cfg else Path.home() / ".config") / "user-dirs.dirs"
    if user_dirs.exists():
        try:
            for line in user_dirs.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = line.strip()
                if line.startswith("XDG_PICTURES_DIR="):
                    val = line.split("=", 1)[1].strip().strip('"').strip("'")
                    val = val.replace("$HOME", str(Path.home()))
                    if val:
                        return Path(val).expanduser()
        except OSError:
            pass

    return Path.home() / "Pictures"


def format_date_pattern(dt: datetime, pattern: str = _DEFAULT_DATE_PATTERN) -> str:
    """Format a datetime using friendly tokens (dd, MM, yyyy, yy) safely for filenames."""
    raw = (pattern or "").strip() or _DEFAULT_DATE_PATTERN

    token_map = {
        "yyyy": dt.strftime("%Y"),
        "YYYY": dt.strftime("%Y"),
        "yy": dt.strftime("%y"),
        "YY": dt.strftime("%y"),
        "MM": dt.strftime("%m"),
        "dd": dt.strftime("%d"),
        "DD": dt.strftime("%d"),
    }
    formatted = re.sub(
        r"yyyy|YYYY|yy|YY|MM|dd|DD",
        lambda m: token_map[m.group(0)],
        raw,
    )
    sanitized = _UNSAFE_PATH_CHARS.sub("-", formatted)
    sanitized = sanitized.replace("..", "-").strip(" .-")
    if not sanitized:
        return dt.strftime("%d-%m-%y")
    return sanitized


def build_picture_folder(
    dt: datetime | None = None,
    date_format: str = _DEFAULT_DATE_PATTERN,
    base_dir: Path | None = None,
) -> Path:
    """Return ``<Pictures>/hand_mpris_<formatted_date>``."""
    now_dt = dt or datetime.now()
    root = base_dir if base_dir is not None else get_user_pictures_dir()
    date_str = format_date_pattern(now_dt, date_format)
    return root / f"hand_mpris_{date_str}"


def build_picture_path(
    dt: datetime | None = None,
    date_format: str = _DEFAULT_DATE_PATTERN,
    base_dir: Path | None = None,
) -> Path:
    """Return ``<Pictures>/hand_mpris_<date>/hand_mpris_<date>_<HH-MM-SS>.jpg``.

    If a file already exists at that exact second, appends ``_1``, ``_2``, etc.
    """
    now_dt = dt or datetime.now()
    date_str = format_date_pattern(now_dt, date_format)
    folder_name = f"hand_mpris_{date_str}"
    time_str = now_dt.strftime("%H-%M-%S")
    folder = (base_dir if base_dir is not None else get_user_pictures_dir()) / folder_name

    stem = f"{folder_name}_{time_str}"
    candidate = folder / f"{stem}.jpg"
    counter = 1
    while candidate.exists():
        candidate = folder / f"{stem}_{counter}.jpg"
        counter += 1
    return candidate


def save_picture(
    bgr_frame: np.ndarray,
    date_format: str = _DEFAULT_DATE_PATTERN,
    base_dir: Path | None = None,
    dt: datetime | None = None,
    jpeg_quality: int = 95,
) -> Path:
    """Save a raw BGR webcam frame to disk as JPEG using the configured pattern."""
    target = build_picture_path(dt=dt, date_format=date_format, base_dir=base_dir)
    target.parent.mkdir(parents=True, exist_ok=True)
    ok = cv2.imwrite(
        str(target),
        bgr_frame,
        [int(cv2.IMWRITE_JPEG_QUALITY), max(70, min(100, int(jpeg_quality)))],
    )
    if not ok:
        raise OSError(f"OpenCV failed to write JPEG image to {target}")
    return target


def _extract_primary_landmarks(frame: Any) -> tuple[tuple[float, float, float], ...] | None:
    if isinstance(frame, VisionFrame):
        return frame.primary_hand.landmarks if frame.primary_hand is not None else None
    landmarks = getattr(frame, "landmarks", None)
    if landmarks is not None:
        return landmarks
    hands = getattr(frame, "hands", ())
    if hands:
        return getattr(hands[0], "landmarks", None)
    return None


def _coerce_picture_config(config: Any) -> PictureConfig:
    if config is None:
        return PictureConfig().clamp()
    if isinstance(config, PictureConfig):
        return config.clamp()
    return PictureConfig(
        picture_countdown_sec=int(getattr(config, "picture_countdown_sec", 3)),
        picture_date_format=str(getattr(config, "picture_date_format", _DEFAULT_DATE_PATTERN)),
        pose_responsiveness=float(getattr(config, "pose_responsiveness", 0.65)),
        open_close_window_sec=float(getattr(config, "open_close_window_sec", 1.00)),
    ).clamp()


class PictureCaptureController:
    """Detects Open -> Closed hand to trigger a hands-free photo countdown."""

    _DROPOUT_RESET_SEC = 0.28
    _POST_CAPTURE_COOLDOWN_SEC = 1.25
    _FLASH_DURATION_SEC = 0.38

    def __init__(self, config: Any = None) -> None:
        self._config = _coerce_picture_config(config)
        self.reset()

    def update_config(self, config: Any) -> None:
        self._config = _coerce_picture_config(config)

    def reset(self) -> None:
        self._confirmed_pose: BasicHandPose = BasicHandPose.NONE
        self._last_confirmed_time: float = 0.0
        self._candidate_pose: BasicHandPose = BasicHandPose.NONE
        self._candidate_count: int = 0
        self._hand_last_seen: float | None = None

        self._countdown_end: float | None = None
        self._countdown_total: int = self._config.picture_countdown_sec
        self._cooldown_until: float = 0.0
        self._flash_until: float = 0.0

    @property
    def is_counting_down(self) -> bool:
        return self._countdown_end is not None

    def update(self, frame: Any) -> PictureSnapshot:
        """Advance countdown timer and detect Open -> Closed trigger gesture."""
        now = float(frame.timestamp)
        trigger_capture = False

        # 1. Check active countdown timer FIRST (continues even if hand drops to pose!)
        if self._countdown_end is not None:
            remaining = self._countdown_end - now
            if remaining <= 0.0:
                trigger_capture = True
                self._countdown_end = None
                self._cooldown_until = now + self._POST_CAPTURE_COOLDOWN_SEC
                self._flash_until = now + self._FLASH_DURATION_SEC
                self._confirmed_pose = BasicHandPose.NONE
                self._candidate_pose = BasicHandPose.NONE
                self._candidate_count = 0

        flash_alpha = 0.0
        if now < self._flash_until:
            flash_alpha = max(
                0.0, min(1.0, (self._flash_until - now) / self._FLASH_DURATION_SEC)
            )

        # 2. Track hand pose when visible
        palm_center: tuple[float, float] | None = None
        raw_pose = BasicHandPose.NONE
        landmarks = _extract_primary_landmarks(frame)
        if landmarks is None or len(landmarks) < 21:
            if (
                self._hand_last_seen is not None
                and (now - self._hand_last_seen) > self._DROPOUT_RESET_SEC
            ):
                self._confirmed_pose = BasicHandPose.NONE
                self._candidate_pose = BasicHandPose.NONE
                self._candidate_count = 0
                self._hand_last_seen = None
        else:
            self._hand_last_seen = now
            palm_center, _ = compute_palm_metrics(landmarks)
            raw_pose = classify_basic_hand_pose(landmarks, detect_index_point=False)

            if (
                self._countdown_end is None
                and not trigger_capture
                and now >= self._cooldown_until
            ):
                if raw_pose in (BasicHandPose.OPEN, BasicHandPose.CLOSED):
                    if raw_pose == self._candidate_pose:
                        self._candidate_count += 1
                    else:
                        self._candidate_pose = raw_pose
                        self._candidate_count = 1

                    if self._candidate_count >= self._config.pose_debounce_frames:
                        prev_pose = self._confirmed_pose
                        if (
                            prev_pose == BasicHandPose.OPEN
                            and raw_pose == BasicHandPose.CLOSED
                            and self._last_confirmed_time > 0.0
                            and (now - self._last_confirmed_time)
                            <= self._config.open_close_window_sec
                        ):
                            self._countdown_total = self._config.picture_countdown_sec
                            self._countdown_end = now + float(self._countdown_total)
                        self._confirmed_pose = raw_pose
                        self._last_confirmed_time = now
                else:
                    self._candidate_pose = BasicHandPose.UNKNOWN
                    self._candidate_count = 0

        counting = self._countdown_end is not None
        remaining_out = (
            max(0.0, self._countdown_end - now)
            if counting and self._countdown_end
            else 0.0
        )

        return PictureSnapshot(
            pose=self._confirmed_pose,
            raw_pose=raw_pose,
            palm_center=palm_center,
            counting_down=counting,
            remaining_sec=remaining_out,
            total_sec=self._countdown_total,
            trigger_capture=trigger_capture,
            flash_alpha=flash_alpha,
        )
