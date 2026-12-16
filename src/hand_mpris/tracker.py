"""MediaPipe HandLandmarker wrapper producing normalized hand landmark frames."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision as mp_vision

from hand_mpris.config import default_model_path
from hand_mpris.resources import (
    HAND_LANDMARKER_SHA256,
    ensure_hand_landmarker_model,
    verify_file_sha256,
)

logger = logging.getLogger(__name__)

# Standard 21-landmark skeleton connections for drawing preview overlays
HAND_CONNECTIONS: tuple[tuple[int, int], ...] = (
    (0, 1), (1, 2), (2, 3), (3, 4),          # Thumb
    (0, 5), (5, 6), (6, 7), (7, 8),          # Index
    (5, 9), (9, 10), (10, 11), (11, 12),     # Middle
    (9, 13), (13, 14), (14, 15), (15, 16),   # Ring
    (13, 17), (0, 17), (17, 18), (18, 19), (19, 20),  # Pinky + palm base
)


@dataclass(frozen=True)
class DetectedHand:
    """Single detected hand with 21 normalized landmarks and physical handedness."""

    landmarks: tuple[tuple[float, float, float], ...]
    handedness: str = ""  # "Left" or "Right" (user's physical hand)
    confidence: float = 0.0


@dataclass(frozen=True)
class HandFrame:
    """Single frame of hand tracking output (supports up to 2 hands)."""

    timestamp: float
    landmarks: tuple[tuple[float, float, float], ...] | None
    handedness: str = ""
    confidence: float = 0.0
    hands: tuple[DetectedHand, ...] = ()


def normalize_handedness(raw_label: str, mirrored: bool = True) -> str:
    """Return user's physical hand ('Left'/'Right') from MediaPipe's mirrored-assumed output."""
    clean = (raw_label or "").strip().capitalize()
    if clean not in ("Left", "Right"):
        return clean
    if not mirrored:
        return "Left" if clean == "Right" else "Right"
    return clean


class HandTracker:
    """Wraps MediaPipe HandLandmarker in VIDEO mode for real-time tracking."""

    def __init__(
        self,
        model_path: Path | None = None,
        min_detection_confidence: float = 0.55,
        min_presence_confidence: float = 0.55,
        min_tracking_confidence: float = 0.50,
        auto_download: bool = True,
        num_hands: int = 2,
        expected_sha256: str | None = HAND_LANDMARKER_SHA256,
    ) -> None:
        self._model_path = model_path or default_model_path()
        if auto_download:
            self._model_path = ensure_hand_landmarker_model(
                self._model_path,
                expected_sha256=expected_sha256,
            )
        else:
            if not self._model_path.is_file():
                raise FileNotFoundError(
                    f"MediaPipe hand landmarker model not found at {self._model_path}"
                )
            if expected_sha256 and not verify_file_sha256(self._model_path, expected_sha256):
                raise RuntimeError(
                    f"MediaPipe hand landmarker model at {self._model_path} failed SHA-256 verification"
                )

        base_options = mp_python.BaseOptions(model_asset_path=str(self._model_path))
        options = mp_vision.HandLandmarkerOptions(
            base_options=base_options,
            running_mode=mp_vision.RunningMode.VIDEO,
            num_hands=max(1, int(num_hands)),
            min_hand_detection_confidence=min_detection_confidence,
            min_hand_presence_confidence=min_presence_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )
        self._landmarker = mp_vision.HandLandmarker.create_from_options(options)
        self._last_ts_ms: int = 0

    def process(
        self,
        bgr_frame: np.ndarray,
        timestamp: float | None = None,
        mirrored: bool = True,
    ) -> HandFrame:
        """Detect up to 2 hands in a BGR OpenCV frame."""
        now = timestamp if timestamp is not None else time.monotonic()
        ts_ms = int(now * 1000)
        if ts_ms <= self._last_ts_ms:
            ts_ms = self._last_ts_ms + 1
        self._last_ts_ms = ts_ms

        rgb = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        result = self._landmarker.detect_for_video(mp_image, ts_ms)

        if not result.hand_landmarks:
            return HandFrame(timestamp=now, landmarks=None, handedness="", confidence=0.0, hands=())

        detected: list[DetectedHand] = []
        for idx, hand in enumerate(result.hand_landmarks):
            coords = tuple((float(lm.x), float(lm.y), float(lm.z)) for lm in hand)
            handedness = ""
            confidence = 0.0
            if result.handedness and idx < len(result.handedness) and result.handedness[idx]:
                top_cat = result.handedness[idx][0]
                handedness = normalize_handedness(top_cat.category_name or "", mirrored=mirrored)
                confidence = max(0.0, min(1.0, float(getattr(top_cat, "score", 0.0) or 0.0)))
            detected.append(
                DetectedHand(landmarks=coords, handedness=handedness, confidence=confidence)
            )

        primary = detected[0]
        return HandFrame(
            timestamp=now,
            landmarks=primary.landmarks,
            handedness=primary.handedness,
            confidence=primary.confidence,
            hands=tuple(detected),
        )

    def close(self) -> None:
        try:
            self._landmarker.close()
        except Exception:
            pass
