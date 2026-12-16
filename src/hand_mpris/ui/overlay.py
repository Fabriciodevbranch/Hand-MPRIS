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
_COLOR_SCROLL_PINCH = (245, 200, 65)  # Bright cyan-teal (BGR) for Secondary Scroll Pinch
_FINGERTIP_IDS = {4, 8, 12, 16, 20}

AnySnapshot = Union[GestureSnapshot, MouseSnapshot, PictureSnapshot]


def _draw_landmarks_skeleton(
    canvas: np.ndarray,
    landmarks: tuple[tuple[float, float, float], ...] | None,
    is_closed: bool = False,
    skeleton_color: tuple[int, int, int] = _COLOR_SKELETON,
    joint_color: tuple[int, int, int] = _COLOR_JOINT,
) -> list[tuple[int, int]] | None:
    if landmarks is None or len(landmarks) < 21:
        return None
    h, w = canvas.shape[:2]
    pts_px = [(int(x * w), int(y * h)) for x, y, _ in landmarks]
    for a, b in HAND_CONNECTIONS:
        cv2.line(canvas, pts_px[a], pts_px[b], skeleton_color, 2, cv2.LINE_AA)

    tip_color = _COLOR_TIP_CLOSED if is_closed else _COLOR_TIP_OPEN
    for idx, (px, py) in enumerate(pts_px):
        radius = 5 if idx in _FINGERTIP_IDS else 3
        color = tip_color if idx in _FINGERTIP_IDS else joint_color
        cv2.circle(canvas, (px, py), radius, color, -1, cv2.LINE_AA)
    return pts_px


def _draw_hand_skeleton(
    canvas: np.ndarray,
    hand_frame: HandFrame,
    is_closed: bool = False,
    skeleton_color: tuple[int, int, int] = _COLOR_SKELETON,
    joint_color: tuple[int, int, int] = _COLOR_JOINT,
) -> list[tuple[int, int]] | None:
    return _draw_landmarks_skeleton(
        canvas,
        hand_frame.landmarks,
        is_closed=is_closed,
        skeleton_color=skeleton_color,
        joint_color=joint_color,
    )


def _draw_hud_pill(
    canvas: np.ndarray,
    text: str,
    x: int,
    y: int,
    badge_bgr: tuple[int, int, int] = (52, 34, 72),
    border_bgr: tuple[int, int, int] = (205, 165, 225),
    alpha: float = 0.72,
) -> None:
    """Draw a sleek translucent rounded-feel HUD badge pill."""
    if not text:
        return
    # OpenCV Hershey fonts only support ASCII; replace common Unicode symbols cleanly
    ascii_text = (
        text.replace("→", "->")
        .replace("−", "-")
        .replace("…", "...")
        .replace("•", "|")
    )
    h, w = canvas.shape[:2]
    font = cv2.FONT_HERSHEY_SIMPLEX
    scale = 0.50
    thickness = 1
    clipped = ascii_text[:64]
    (tw, th), baseline = cv2.getTextSize(clipped, font, scale, thickness)
    pad_x, pad_y = 12, 8
    x1 = max(8, x)
    y1 = max(8, y)
    x2 = min(w - 8, x1 + tw + pad_x * 2)
    y2 = min(h - 8, y1 + th + pad_y * 2)
    if x2 <= x1 + 4 or y2 <= y1 + 4:
        return

    overlay = canvas.copy()
    cv2.rectangle(overlay, (x1, y1), (x2, y2), badge_bgr, -1)
    cv2.addWeighted(overlay, alpha, canvas, 1.0 - alpha, 0, canvas)
    cv2.rectangle(canvas, (x1, y1), (x2, y2), border_bgr, 1, cv2.LINE_AA)
    cv2.putText(
        canvas,
        clipped,
        (x1 + pad_x, y2 - pad_y - baseline // 2 + 1),
        font,
        scale,
        (252, 248, 255),
        thickness,
        cv2.LINE_AA,
    )


def _format_hand_hud(hand_frame: HandFrame, active_label: str) -> str:
    """Format bottom HUD caption mirroring the mockup: Hand • Confidence • Active Gesture."""
    if hand_frame.landmarks is None:
        return f"Hand: None  |  Active: {active_label.upper()}"
    side = hand_frame.handedness or "Detected"
    conf_pct = int(round(max(0.0, min(1.0, hand_frame.confidence)) * 100))
    if conf_pct > 0:
        return f"Hand: {side}  |  Confidence: {conf_pct}%  |  Active: {active_label.upper()}"
    return f"Hand: {side}  |  Active: {active_label.upper()}"


def _draw_bottom_caption(
    canvas: np.ndarray,
    text: str,
    badge_bgr: tuple[int, int, int] = (78, 48, 112),
    border_bgr: tuple[int, int, int] = (205, 165, 225),
) -> None:
    if not text:
        return
    h, _w = canvas.shape[:2]
    _draw_hud_pill(canvas, text[:56], 12, h - 78, badge_bgr, border_bgr, alpha=0.80)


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
    show_overlay: bool = True,
) -> np.ndarray:
    """Return an RGB frame with mode- and theme-appropriate tracking overlays."""
    if not show_overlay:
        return cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)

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

    # Bottom-left translucent HUD pill (mirrors mockup)
    hud_text = _format_hand_hud(hand_frame, snapshot.pose.value)
    _draw_hud_pill(canvas, hud_text, 12, h - 40, badge_bgr, skel_bgr, alpha=0.76)

    # Top-right microphone recording indicator when voice capture is active
    if is_listening:
        _draw_hud_pill(
            canvas,
            "MIC LISTENING",
            w - 165,
            12,
            (98, 28, 178),
            (210, 150, 255),
            alpha=0.86,
        )

    _draw_bottom_caption(canvas, last_action_text, badge_bgr, skel_bgr)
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

    # Draw primary hand skeleton (or fallback to hand_frame.landmarks)
    primary_lm = snapshot.primary_landmarks if snapshot.primary_landmarks is not None else hand_frame.landmarks
    pts_px = _draw_landmarks_skeleton(
        canvas, primary_lm, is_closed=False, skeleton_color=skel_bgr, joint_color=joint_bgr
    )

    # Draw secondary hand skeleton & highlight its scroll-modifier pinch when visible
    if snapshot.secondary_landmarks is not None:
        sec_pts = _draw_landmarks_skeleton(
            canvas,
            snapshot.secondary_landmarks,
            is_closed=False,
            skeleton_color=_COLOR_SCROLL_PINCH if snapshot.secondary_pinching else skel_bgr,
            joint_color=_COLOR_SCROLL_PINCH if snapshot.secondary_pinching else joint_bgr,
        )
        if sec_pts is not None and snapshot.secondary_pinching:
            s_thumb = sec_pts[4]
            s_index = sec_pts[8]
            smx = (s_thumb[0] + s_index[0]) // 2
            smy = (s_thumb[1] + s_index[1]) // 2
            cv2.line(canvas, s_thumb, s_index, _COLOR_SCROLL_PINCH, 3, cv2.LINE_AA)
            cv2.circle(canvas, (smx, smy), 18, _COLOR_SCROLL_PINCH, 3, cv2.LINE_AA)

    # Highlight primary pinch circles (Thumb+Index = Left, Thumb+Middle = Right)
    if pts_px is not None and not snapshot.scroll_mode:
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

    # Draw stable cursor / scroll reticle
    if snapshot.pointer_norm is not None:
        px = int(snapshot.pointer_norm[0] * w)
        py = int(snapshot.pointer_norm[1] * h)
        ring_color = (
            _COLOR_SCROLL_PINCH
            if snapshot.scroll_mode
            else (
                _COLOR_LEFT_PINCH
                if snapshot.left_pinching
                else (_COLOR_RIGHT_PINCH if snapshot.right_pinching else _COLOR_PALM)
            )
        )
        cv2.circle(canvas, (px, py), 10, ring_color, 2, cv2.LINE_AA)
        cv2.circle(canvas, (px, py), 3, ring_color, -1, cv2.LINE_AA)

    # Bottom-left HUD pill
    hud_text = _format_hand_hud(hand_frame, f"Mouse: {snapshot.pose_label}")
    _draw_hud_pill(canvas, hud_text, 12, h - 40, badge_bgr, skel_bgr, alpha=0.76)

    _draw_bottom_caption(canvas, last_action_text, badge_bgr, skel_bgr)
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

    # Bottom-left HUD pill
    badge_text = (
        f"Snap in {max(1, int(math.ceil(snapshot.remaining_sec)))}s"
        if snapshot.counting_down
        else f"Picture: {snapshot.pose.value}"
    )
    _draw_hud_pill(
        canvas,
        _format_hand_hud(hand_frame, badge_text),
        12,
        h - 40,
        badge_bgr,
        skel_bgr,
        alpha=0.76,
    )

    _draw_bottom_caption(canvas, last_action_text, badge_bgr, skel_bgr)
    return cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)
