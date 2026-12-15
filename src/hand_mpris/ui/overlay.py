"""Draw Lavender-styled overlays onto preview frames for MPRIS, Mouse, and Picture modes."""

from __future__ import annotations

import math
from typing import Union

import cv2
import numpy as np

from hand_mpris.gestures import GestureSnapshot, HandPose
from hand_mpris.mouse_gestures import MouseSnapshot
from hand_mpris.picture_mode import PictureSnapshot
from hand_mpris.tracker import HAND_CONNECTIONS, HandFrame
from hand_mpris.ui.themes import get_theme

# BGR colors matching the Lavender palette
_COLOR_SKELETON = (232, 185, 206)     # Soft lavender line
_COLOR_JOINT = (205, 115, 155)        # Medium violet joint
_COLOR_TIP_OPEN = (194, 87, 126)      # Deep lavender/plum tip when open
_COLOR_TIP_CLOSED = (150, 90, 235)    # Warm orchid-rose tip when closed
_COLOR_TRAIL = (238, 165, 200)        # Motion trail
_COLOR_CIRCLE_TRAIL = (255, 190, 230) # Circular volume glow
_COLOR_PALM = (255, 235, 245)         # Bright lavender-white ring
_COLOR_GUARD = (180, 140, 210)        # Bottom-edge guard line
_COLOR_LEFT_PINCH = (210, 110, 255)   # Vibrant violet-orchid for Left Click
_COLOR_RIGHT_PINCH = (145, 70, 245)   # Deep magenta-rose for Right Click
_FINGERTIP_IDS = {4, 8, 12, 16, 20}

AnySnapshot = Union[GestureSnapshot, MouseSnapshot, PictureSnapshot]


def _draw_hand_skeleton(
    canvas: np.ndarray,
    hand_frame: HandFrame,
    is_closed: bool = False,
    skeleton_color: tuple[int, int, int] = _COLOR_SKELETON,
    joint_color: tuple[int, int, int] = _COLOR_JOINT,
) -> list[tuple[int, int]] | None:
    if hand_frame.landmarks is None:
        return None
    h, w = canvas.shape[:2]
    pts_px = [(int(x * w), int(y * h)) for x, y, _ in hand_frame.landmarks]
    for a, b in HAND_CONNECTIONS:
        cv2.line(canvas, pts_px[a], pts_px[b], skeleton_color, 2, cv2.LINE_AA)

    tip_color = _COLOR_TIP_CLOSED if is_closed else _COLOR_TIP_OPEN
    for idx, (px, py) in enumerate(pts_px):
        radius = 5 if idx in _FINGERTIP_IDS else 3
        color = tip_color if idx in _FINGERTIP_IDS else joint_color
        cv2.circle(canvas, (px, py), radius, color, -1, cv2.LINE_AA)
    return pts_px


def _draw_bottom_caption(
    canvas: np.ndarray,
    text: str,
    badge_bgr: tuple[int, int, int] = (78, 48, 112),
) -> None:
    if not text:
        return
    h, w = canvas.shape[:2]
    cv2.rectangle(canvas, (12, h - 42), (min(w - 12, 460), h - 12), badge_bgr, -1)
    cv2.putText(
        canvas,
        text[:52],
        (20, h - 22),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.52,
        (255, 250, 255),
        1,
        cv2.LINE_AA,
    )


def render_preview_overlay(
    bgr_frame: np.ndarray,
    hand_frame: HandFrame,
    snapshot: AnySnapshot,
    bottom_edge_guard: float = 0.85,
    last_action_text: str = "",
    is_listening: bool = False,
    circular_volume: bool = False,
    mouse_tracking_mode: str = "relative",
    mouse_active_margin: float = 0.15,
    theme_key: str = "lavender",
) -> np.ndarray:
    """Return an RGB frame with mode- and theme-appropriate tracking overlays."""
    canvas = bgr_frame.copy()
    h, w = canvas.shape[:2]
    theme = get_theme(theme_key)
    skel_bgr = theme.overlay_skeleton_bgr
    joint_bgr = theme.overlay_joint_bgr
    trail_bgr = theme.overlay_trail_bgr
    badge_bgr = theme.overlay_badge_bgr

    if isinstance(snapshot, MouseSnapshot):
        return _render_mouse_overlay(
            canvas,
            hand_frame,
            snapshot,
            last_action_text=last_action_text,
            tracking_mode=mouse_tracking_mode,
            active_margin=mouse_active_margin,
            skel_bgr=skel_bgr,
            joint_bgr=joint_bgr,
            trail_bgr=trail_bgr,
            badge_bgr=badge_bgr,
        )

    if isinstance(snapshot, PictureSnapshot):
        return _render_picture_overlay(
            canvas,
            hand_frame,
            snapshot,
            last_action_text=last_action_text,
            skel_bgr=skel_bgr,
            joint_bgr=joint_bgr,
            badge_bgr=badge_bgr,
        )

    # ------------------------------------------------------------------
    # MPRIS Mode Overlay
    # ------------------------------------------------------------------
    if not circular_volume:
        guard_y = int(h * bottom_edge_guard)
        cv2.line(canvas, (12, guard_y), (w - 12, guard_y), _COLOR_GUARD, 1, cv2.LINE_AA)

    # Draw rolling motion trail
    if len(snapshot.trail) >= 2:
        pts = [(int(x * w), int(y * h)) for x, y in snapshot.trail]
        for i in range(1, len(pts)):
            thickness = max(1, int(1 + 3 * (i / len(pts))))
            cv2.line(canvas, pts[i - 1], pts[i], trail_bgr, thickness, cv2.LINE_AA)

    # Draw circular index-finger volume arc trail + dial center when active
    if circular_volume and len(snapshot.circle_trail) >= 2:
        c_pts = [(int(x * w), int(y * h)) for x, y in snapshot.circle_trail]
        for i in range(1, len(c_pts)):
            thickness = max(2, int(1 + 4 * (i / len(c_pts))))
            cv2.line(canvas, c_pts[i - 1], c_pts[i], _COLOR_CIRCLE_TRAIL, thickness, cv2.LINE_AA)
        if snapshot.circle_center is not None:
            ccx = int(snapshot.circle_center[0] * w)
            ccy = int(snapshot.circle_center[1] * h)
            cv2.circle(canvas, (ccx, ccy), 6, (255, 235, 255), 2, cv2.LINE_AA)
            cv2.circle(canvas, (ccx, ccy), 22, trail_bgr, 1, cv2.LINE_AA)

    _draw_hand_skeleton(
        canvas,
        hand_frame,
        is_closed=(snapshot.pose == HandPose.CLOSED),
        skeleton_color=skel_bgr,
        joint_color=joint_bgr,
    )

    # Draw palm centroid indicator
    if snapshot.palm_center is not None:
        cx, cy = int(snapshot.palm_center[0] * w), int(snapshot.palm_center[1] * h)
        cv2.circle(canvas, (cx, cy), 9, _COLOR_PALM, 2, cv2.LINE_AA)

    # Top-left pose badge
    pose_label = f"Hand: {snapshot.pose.value}"
    cv2.rectangle(canvas, (12, 12), (240, 42), badge_bgr, -1)
    cv2.putText(
        canvas,
        pose_label,
        (22, 32),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.54,
        (248, 240, 255),
        1,
        cv2.LINE_AA,
    )

    # Top-right microphone recording indicator when voice capture is active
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

    _draw_bottom_caption(canvas, last_action_text, badge_bgr)
    return cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)


def _render_mouse_overlay(
    canvas: np.ndarray,
    hand_frame: HandFrame,
    snapshot: MouseSnapshot,
    last_action_text: str,
    tracking_mode: str,
    active_margin: float,
    skel_bgr: tuple[int, int, int] = _COLOR_SKELETON,
    joint_bgr: tuple[int, int, int] = _COLOR_JOINT,
    trail_bgr: tuple[int, int, int] = _COLOR_TRAIL,
    badge_bgr: tuple[int, int, int] = (65, 40, 88),
) -> np.ndarray:
    h, w = canvas.shape[:2]

    # Show active screen-mapping box in Absolute mode
    if tracking_mode == "absolute":
        x1 = int(w * active_margin)
        y1 = int(h * active_margin)
        x2 = int(w * (1.0 - active_margin))
        y2 = int(h * (1.0 - active_margin))
        cv2.rectangle(canvas, (x1, y1), (x2, y2), _COLOR_GUARD, 1, cv2.LINE_AA)

    if len(snapshot.trail) >= 2:
        pts = [(int(x * w), int(y * h)) for x, y in snapshot.trail]
        for i in range(1, len(pts)):
            thickness = max(1, int(1 + 3 * (i / len(pts))))
            cv2.line(canvas, pts[i - 1], pts[i], trail_bgr, thickness, cv2.LINE_AA)

    pts_px = _draw_hand_skeleton(
        canvas, hand_frame, is_closed=False, skeleton_color=skel_bgr, joint_color=joint_bgr
    )

    # Highlight pinch circles (Thumb+Index = Left, Thumb+Middle = Right)
    if pts_px is not None:
        thumb = pts_px[4]
        index = pts_px[8]
        middle = pts_px[12]
        if snapshot.left_pinching:
            mx = (thumb[0] + index[0]) // 2
            my = (thumb[1] + index[1]) // 2
            cv2.line(canvas, thumb, index, _COLOR_LEFT_PINCH, 3, cv2.LINE_AA)
            cv2.circle(canvas, (mx, my), 18, _COLOR_LEFT_PINCH, 3, cv2.LINE_AA)
        elif snapshot.right_pinching:
            mx = (thumb[0] + middle[0]) // 2
            my = (thumb[1] + middle[1]) // 2
            cv2.line(canvas, thumb, middle, _COLOR_RIGHT_PINCH, 3, cv2.LINE_AA)
            cv2.circle(canvas, (mx, my), 18, _COLOR_RIGHT_PINCH, 3, cv2.LINE_AA)

    # Draw stable cursor reticle
    if snapshot.pointer_norm is not None:
        px = int(snapshot.pointer_norm[0] * w)
        py = int(snapshot.pointer_norm[1] * h)
        ring_color = (
            _COLOR_LEFT_PINCH
            if snapshot.left_pinching
            else (_COLOR_RIGHT_PINCH if snapshot.right_pinching else _COLOR_PALM)
        )
        cv2.circle(canvas, (px, py), 10, ring_color, 2, cv2.LINE_AA)
        cv2.circle(canvas, (px, py), 3, ring_color, -1, cv2.LINE_AA)

    # Top-left mode badge
    badge_text = f"Mouse: {snapshot.pose_label}"
    cv2.rectangle(canvas, (12, 12), (255, 42), badge_bgr, -1)
    cv2.putText(
        canvas,
        badge_text,
        (22, 32),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.54,
        (248, 240, 255),
        1,
        cv2.LINE_AA,
    )

    _draw_bottom_caption(canvas, last_action_text, badge_bgr)
    return cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)


def _render_picture_overlay(
    canvas: np.ndarray,
    hand_frame: HandFrame,
    snapshot: PictureSnapshot,
    last_action_text: str,
    skel_bgr: tuple[int, int, int] = _COLOR_SKELETON,
    joint_bgr: tuple[int, int, int] = _COLOR_JOINT,
    badge_bgr: tuple[int, int, int] = (65, 40, 88),
) -> np.ndarray:
    h, w = canvas.shape[:2]

    # Hide skeleton while counting down so the user can frame & pose clearly
    if not snapshot.counting_down:
        _draw_hand_skeleton(
            canvas,
            hand_frame,
            is_closed=(snapshot.pose == HandPose.CLOSED),
            skeleton_color=skel_bgr,
            joint_color=joint_bgr,
        )
        if snapshot.palm_center is not None:
            cx, cy = int(snapshot.palm_center[0] * w), int(snapshot.palm_center[1] * h)
            cv2.circle(canvas, (cx, cy), 9, _COLOR_PALM, 2, cv2.LINE_AA)

    # Big centered countdown ring & number
    if snapshot.counting_down:
        cx, cy = w // 2, h // 2
        radius = max(44, min(w, h) // 6)
        overlay = canvas.copy()
        cv2.circle(overlay, (cx, cy), radius, badge_bgr, -1, cv2.LINE_AA)
        cv2.addWeighted(overlay, 0.58, canvas, 0.42, 0, canvas)

        # Progress arc
        total = max(1.0, float(snapshot.total_sec))
        frac = max(0.0, min(1.0, snapshot.remaining_sec / total))
        end_angle = int(-90 + 360 * frac)
        cv2.ellipse(
            canvas,
            (cx, cy),
            (radius, radius),
            0,
            -90,
            end_angle,
            skel_bgr,
            5,
            cv2.LINE_AA,
        )

        digit = str(max(1, int(math.ceil(snapshot.remaining_sec))))
        font = cv2.FONT_HERSHEY_SIMPLEX
        scale = 2.1
        thickness = 4
        (tw, th), _ = cv2.getTextSize(digit, font, scale, thickness)
        cv2.putText(
            canvas,
            digit,
            (cx - tw // 2, cy + th // 2),
            font,
            scale,
            (255, 250, 255),
            thickness,
            cv2.LINE_AA,
        )

    # Brief camera shutter flash right after capture
    if snapshot.flash_alpha > 0.01:
        flash = np.full_like(canvas, (255, 246, 255))
        alpha = min(0.85, snapshot.flash_alpha * 0.85)
        cv2.addWeighted(flash, alpha, canvas, 1.0 - alpha, 0, canvas)

    # Top-left badge
    badge_text = (
        f"Snap in {max(1, int(math.ceil(snapshot.remaining_sec)))}s..."
        if snapshot.counting_down
        else f"Picture: {snapshot.pose.value}"
    )
    cv2.rectangle(canvas, (12, 12), (240, 42), badge_bgr, -1)
    cv2.putText(
        canvas,
        badge_text,
        (22, 32),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.54,
        (248, 240, 255),
        1,
        cv2.LINE_AA,
    )

    _draw_bottom_caption(canvas, last_action_text, badge_bgr)
    return cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)
