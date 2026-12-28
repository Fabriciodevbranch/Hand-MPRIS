"""Theme-aware preview overlay renderer with dynamic plugin overlay delegation."""

from __future__ import annotations

from typing import Any

import cv2
import numpy as np

from hand_mpris.gestures import GestureSnapshot, HandPose
from hand_mpris.plugin_runtime.vision_hub import build_vision_frame
from hand_mpris.tracker import HAND_CONNECTIONS, HandFrame
from hand_mpris.ui.themes import get_theme
from hand_mpris_sdk.models import OverlayRenderContext

_COLOR_SKELETON = (232, 185, 206)
_COLOR_JOINT = (205, 115, 155)
_COLOR_TIP_OPEN = (194, 87, 126)
_COLOR_TIP_CLOSED = (150, 90, 235)
_COLOR_TRAIL = (238, 165, 200)
_COLOR_CIRCLE_TRAIL = (255, 190, 230)
_COLOR_PALM = (255, 235, 245)
_COLOR_GUARD = (180, 140, 210)
_FINGERTIP_IDS = {4, 8, 12, 16, 20}

AnySnapshot = Any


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


def _draw_hud_pill(
    canvas: np.ndarray,
    text: str,
    x: int,
    y: int,
    badge_bgr: tuple[int, int, int] = (52, 34, 72),
    border_bgr: tuple[int, int, int] = (205, 165, 225),
    alpha: float = 0.72,
) -> None:
    if not text:
        return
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
    plugin_manager: Any = None,
) -> np.ndarray:
    """Return an RGB frame with core media or dynamically contributed plugin overlays."""
    if not show_overlay:
        return cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)

    canvas = bgr_frame.copy()
    h, w = canvas.shape[:2]
    theme = get_theme(theme_key)
    skel_bgr = theme.overlay_skeleton_bgr
    joint_bgr = theme.overlay_joint_bgr
    trail_bgr = theme.overlay_trail_bgr
    badge_bgr = theme.overlay_badge_bgr

    # 1. Delegate non-core snapshots to the active plugin's registered overlay_renderer
    if not isinstance(snapshot, GestureSnapshot):
        overlay_ctx = OverlayRenderContext(
            canvas=canvas,
            vision_frame=build_vision_frame(hand_frame),
            snapshot=snapshot,
            last_action_text=last_action_text,
            skeleton_bgr=skel_bgr,
            joint_bgr=joint_bgr,
            trail_bgr=trail_bgr,
            badge_bgr=badge_bgr,
            extra={
                "mouse_tracking_mode": mouse_tracking_mode,
                "mouse_active_margin": mouse_active_margin,
            },
        )
        if plugin_manager is not None:
            active_pid = plugin_manager.mode_manager.active_handler.mode_spec.plugin_id
            for contrib in plugin_manager.get_ui_contributions("overlay_renderer"):
                if contrib.plugin_id == active_pid and callable(contrib.factory):
                    return contrib.factory(overlay_ctx)

        # Fallback lazy delegation for standalone callers without a PluginManager instance
        snap_type = type(snapshot).__name__
        if snap_type == "MouseSnapshot":
            from hand_mpris.plugins.bundled.air_mouse.overlay import render_mouse_overlay

            return render_mouse_overlay(overlay_ctx)
        if snap_type == "PictureSnapshot":
            from hand_mpris.plugins.bundled.picture_capture.overlay import render_picture_overlay

            return render_picture_overlay(overlay_ctx)

        _draw_landmarks_skeleton(canvas, hand_frame.landmarks, False, skel_bgr, joint_bgr)
        _draw_bottom_caption(canvas, last_action_text, badge_bgr, skel_bgr)
        return cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)

    # 2. Core Media Mode Overlay
    if not circular_volume:
        guard_y = int(h * bottom_edge_guard)
        cv2.line(canvas, (12, guard_y), (w - 12, guard_y), _COLOR_GUARD, 1, cv2.LINE_AA)

    if len(snapshot.trail) >= 2:
        pts = [(int(x * w), int(y * h)) for x, y in snapshot.trail]
        for i in range(1, len(pts)):
            thickness = max(1, int(1 + 3 * (i / len(pts))))
            cv2.line(canvas, pts[i - 1], pts[i], trail_bgr, thickness, cv2.LINE_AA)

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

    _draw_landmarks_skeleton(
        canvas,
        hand_frame.landmarks,
        is_closed=(snapshot.pose == HandPose.CLOSED),
        skeleton_color=skel_bgr,
        joint_color=joint_bgr,
    )

    if snapshot.palm_center is not None:
        cx, cy = int(snapshot.palm_center[0] * w), int(snapshot.palm_center[1] * h)
        cv2.circle(canvas, (cx, cy), 9, _COLOR_PALM, 2, cv2.LINE_AA)

    hud_text = _format_hand_hud(hand_frame, snapshot.pose.value)
    _draw_hud_pill(canvas, hud_text, 12, h - 40, badge_bgr, skel_bgr, alpha=0.76)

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
