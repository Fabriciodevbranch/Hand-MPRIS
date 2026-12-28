"""Pure-Python 21-point hand landmark geometry and scale-invariant pose helpers.

Zero third-party dependencies (standard library ``math`` only) so both core
modules and plugins can compute palm metrics and basic poses without importing
OpenCV or MediaPipe.
"""

from __future__ import annotations

import math
from enum import Enum
from typing import Sequence

# Standard MediaPipe 21-landmark skeleton connections
HAND_CONNECTIONS: tuple[tuple[int, int], ...] = (
    (0, 1), (1, 2), (2, 3), (3, 4),          # Thumb
    (0, 5), (5, 6), (6, 7), (7, 8),          # Index
    (5, 9), (9, 10), (10, 11), (11, 12),     # Middle
    (9, 13), (13, 14), (14, 15), (15, 16),   # Ring
    (13, 17), (0, 17), (17, 18), (18, 19), (19, 20),  # Pinky + palm base
)

# Finger landmark index tuples: (MCP, PIP, TIP)
_FINGER_INDICES: tuple[tuple[int, int, int], ...] = (
    (5, 6, 8),    # Index
    (9, 10, 12),  # Middle
    (13, 14, 16), # Ring
    (17, 18, 20), # Pinky
)
_PALM_INDICES: tuple[int, ...] = (0, 5, 9, 13, 17)


class BasicHandPose(str, Enum):
    """Canonical hand pose labels shared across core and gesture plugins."""

    NONE = "None"
    UNKNOWN = "Transition"
    OPEN = "Open"
    CLOSED = "Closed"
    ONE_FINGER = "One Finger"
    TWO_FINGERS = "Two Fingers"
    INDEX_POINT = "Point (Volume)"


def dist2d(a: Sequence[float], b: Sequence[float]) -> float:
    """Euclidean distance between two 2D/3D normalized landmark points."""
    return math.hypot(a[0] - b[0], a[1] - b[1])


def compute_palm_metrics(
    landmarks: Sequence[Sequence[float]],
) -> tuple[tuple[float, float], float]:
    """Return ``((cx, cy), palm_size)`` from 21 normalized hand landmarks."""
    cx = sum(landmarks[i][0] for i in _PALM_INDICES) / len(_PALM_INDICES)
    cy = sum(landmarks[i][1] for i in _PALM_INDICES) / len(_PALM_INDICES)
    palm_size = max(dist2d(landmarks[0], landmarks[9]), 1e-4)
    return (cx, cy), palm_size


def classify_basic_hand_pose(
    landmarks: Sequence[Sequence[float]],
    detect_index_point: bool = False,
) -> BasicHandPose:
    """Scale-invariant classification of 21 hand landmarks into ``BasicHandPose``."""
    if len(landmarks) < 21:
        return BasicHandPose.NONE

    wrist = landmarks[0]
    palm_size = max(dist2d(wrist, landmarks[9]), 1e-4)

    finger_states: list[str] = []  # "extended", "curled", or "mid"
    for mcp_i, pip_i, tip_i in _FINGER_INDICES:
        mcp = landmarks[mcp_i]
        pip = landmarks[pip_i]
        tip = landmarks[tip_i]

        d_tip_wrist = dist2d(tip, wrist)
        d_pip_wrist = dist2d(pip, wrist)
        d_mcp_wrist = dist2d(mcp, wrist)
        d_tip_mcp_norm = dist2d(tip, mcp) / palm_size

        if d_tip_wrist > d_pip_wrist * 1.12 and d_tip_mcp_norm > 0.45:
            finger_states.append("extended")
        elif (
            d_tip_wrist < d_pip_wrist * 1.02
            or d_tip_mcp_norm < 0.35
            or d_tip_wrist < d_mcp_wrist * 1.15
        ):
            finger_states.append("curled")
        else:
            finger_states.append("mid")

    extended = finger_states.count("extended")
    curled = finger_states.count("curled")

    if detect_index_point:
        other_states = finger_states[1:]
        other_extended = other_states.count("extended")
        other_curled = other_states.count("curled")
        if other_extended == 0 and other_curled >= 2:
            index_mcp = landmarks[5]
            index_tip = landmarks[8]
            mcp_z = index_mcp[2] if len(index_mcp) > 2 else 0.0
            tip_z = index_tip[2] if len(index_tip) > 2 else 0.0
            z_forward_ratio = (mcp_z - tip_z) / palm_size
            upward_ratio = (index_mcp[1] - index_tip[1]) / palm_size

            index_extended = finger_states[0] == "extended"
            index_not_curled = finger_states[0] != "curled"

            if z_forward_ratio > 0.25 and (
                index_not_curled or dist2d(index_tip, wrist) > dist2d(index_mcp, wrist) * 0.85
            ):
                return BasicHandPose.INDEX_POINT
            if index_extended and upward_ratio < 0.45:
                return BasicHandPose.INDEX_POINT

    if extended >= 3 and curled == 0:
        return BasicHandPose.OPEN
    if curled >= 3 and extended == 0:
        return BasicHandPose.CLOSED
    if extended == 1 and curled == 3:
        return BasicHandPose.ONE_FINGER
    if extended == 2 and curled == 2:
        return BasicHandPose.TWO_FINGERS
    return BasicHandPose.UNKNOWN
