"""Draw Lavender-styled hand skeleton, palm centroid, and gesture trail onto preview frames."""

from __future__ import annotations

import cv2
import numpy as np

from hand_mpris.gestures import GestureSnapshot, HandPose
from hand_mpris.tracker import HAND_CONNECTIONS, HandFrame

# BGR colors matching the Lavender palette
_COLOR_SKELETON = (232, 185, 206)     # Soft lavender line
_COLOR_JOINT = (205, 115, 155)        # Medium violet joint
_COLOR_TIP_OPEN = (194, 87, 126)      # Deep lavender/plum tip when open
_COLOR_TIP_CLOSED = (150, 90, 235)    # Warm orchid-rose tip when closed
_COLOR_TRAIL = (238, 165, 200)        # Motion trail
_COLOR_PALM = (255, 235, 245)         # Bright lavender-white ring
_COLOR_GUARD = (180, 140, 210)        # Bottom-edge guard line
_FINGERTIP_IDS = {4, 8, 12, 16, 20}


def render_preview_overlay(
    bgr_frame: np.ndarray,
    hand_frame: HandFrame,
    snapshot: GestureSnapshot,
    bottom_edge_guard: float = 0.85,
    last_action_text: str = "",
    is_listening: bool = False,
) -> np.ndarray:
    """Return an RGB frame with Lavender-themed tracking overlays drawn."""
    canvas = bgr_frame.copy()
    h, w = canvas.shape[:2]

    # Subtle bottom-edge guard line so user can see safe gesture zone
    guard_y = int(h * bottom_edge_guard)
    cv2.line(canvas, (12, guard_y), (w - 12, guard_y), _COLOR_GUARD, 1, cv2.LINE_AA)

    # Draw rolling motion trail
    if len(snapshot.trail) >= 2:
        pts = [(int(x * w), int(y * h)) for x, y in snapshot.trail]
        for i in range(1, len(pts)):
            thickness = max(1, int(1 + 3 * (i / len(pts))))
            cv2.line(canvas, pts[i - 1], pts[i], _COLOR_TRAIL, thickness, cv2.LINE_AA)

    # Draw 21 hand landmarks & skeleton
    if hand_frame.landmarks is not None:
        pts_px = [(int(x * w), int(y * h)) for x, y, _ in hand_frame.landmarks]
        for a, b in HAND_CONNECTIONS:
            cv2.line(canvas, pts_px[a], pts_px[b], _COLOR_SKELETON, 2, cv2.LINE_AA)

        tip_color = (
            _COLOR_TIP_CLOSED if snapshot.pose == HandPose.CLOSED else _COLOR_TIP_OPEN
        )
        for idx, (px, py) in enumerate(pts_px):
            radius = 5 if idx in _FINGERTIP_IDS else 3
            color = tip_color if idx in _FINGERTIP_IDS else _COLOR_JOINT
            cv2.circle(canvas, (px, py), radius, color, -1, cv2.LINE_AA)

    # Draw palm centroid indicator
    if snapshot.palm_center is not None:
        cx, cy = int(snapshot.palm_center[0] * w), int(snapshot.palm_center[1] * h)
        cv2.circle(canvas, (cx, cy), 9, _COLOR_PALM, 2, cv2.LINE_AA)

    # Top-left pose badge
    pose_label = f"Hand: {snapshot.pose.value}"
    cv2.rectangle(canvas, (12, 12), (205, 42), (65, 40, 88), -1)
    cv2.putText(
        canvas,
        pose_label,
        (22, 32),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.56,
        (248, 240, 255),
        1,
        cv2.LINE_AA,
    )

    # Top-right microphone recording indicator when experimental voice capture is active
    if is_listening:
        cv2.rectangle(canvas, (w - 190, 12), (w - 12, 42), (98, 28, 178), -1)
        cv2.circle(canvas, (w - 172, 27), 6, (120, 100, 255), -1, cv2.LINE_AA)
        cv2.putText(
            canvas,
            "MIC LISTENING",
            (w - 158, 32),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.52,
            (255, 245, 255),
            1,
            cv2.LINE_AA,
        )

    if last_action_text:
        cv2.rectangle(canvas, (12, h - 42), (min(w - 12, 420), h - 12), (78, 48, 112), -1)
        cv2.putText(
            canvas,
            last_action_text[:46],
            (20, h - 22),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.52,
            (255, 250, 255),
            1,
            cv2.LINE_AA,
        )

    return cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)
