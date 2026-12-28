"""Preview overlay renderer contributed by the bundled Air-Mouse plugin."""

from __future__ import annotations

import cv2
import numpy as np

from hand_mpris_sdk import HAND_CONNECTIONS, OverlayRenderContext

_COLOR_TIP_OPEN = (194, 87, 126)
_COLOR_PALM = (255, 235, 245)
_COLOR_GUARD = (180, 140, 210)
_COLOR_LEFT_PINCH = (210, 110, 255)
_COLOR_RIGHT_PINCH = (145, 70, 245)
_COLOR_SCROLL_PINCH = (245, 200, 65)
_FINGERTIP_IDS = {4, 8, 12, 16, 20}


def _draw_landmarks(
    canvas: np.ndarray,
    landmarks: tuple[tuple[float, float, float], ...] | None,
    skel_bgr: tuple[int, int, int],
    joint_bgr: tuple[int, int, int],
) -> list[tuple[int, int]] | None:
    if landmarks is None or len(landmarks) < 21:
        return None
    h, w = canvas.shape[:2]
    pts_px = [(int(x * w), int(y * h)) for x, y, _ in landmarks]
    for a, b in HAND_CONNECTIONS:
        cv2.line(canvas, pts_px[a], pts_px[b], skel_bgr, 2, cv2.LINE_AA)
    for idx, (px, py) in enumerate(pts_px):
        radius = 5 if idx in _FINGERTIP_IDS else 3
        color = _COLOR_TIP_OPEN if idx in _FINGERTIP_IDS else joint_bgr
        cv2.circle(canvas, (px, py), radius, color, -1, cv2.LINE_AA)
    return pts_px


def _draw_pill(
    canvas: np.ndarray,
    text: str,
    x: int,
    y: int,
    badge_bgr: tuple[int, int, int],
    border_bgr: tuple[int, int, int],
    alpha: float = 0.76,
) -> None:
    if not text:
        return
    ascii_text = (
        text.replace("→", "->").replace("−", "-").replace("…", "...").replace("•", "|")
    )
    h, w = canvas.shape[:2]
    font = cv2.FONT_HERSHEY_SIMPLEX
    clipped = ascii_text[:64]
    (tw, th), baseline = cv2.getTextSize(clipped, font, 0.50, 1)
    pad_x, pad_y = 12, 8
    x1, y1 = max(8, x), max(8, y)
    x2, y2 = min(w - 8, x1 + tw + pad_x * 2), min(h - 8, y1 + th + pad_y * 2)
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
        0.50,
        (252, 248, 255),
        1,
        cv2.LINE_AA,
    )


def render_mouse_overlay(ctx: OverlayRenderContext) -> np.ndarray:
    """Draw dual-hand Air-Mouse skeleton, pinch rings, scroll reticle, and HUD."""
    canvas = ctx.canvas
    snapshot = ctx.snapshot
    vf = ctx.vision_frame
    h, w = canvas.shape[:2]

    tracking_mode = str(ctx.extra.get("mouse_tracking_mode", "relative"))
    active_margin = float(ctx.extra.get("mouse_active_margin", 0.15))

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
            cv2.line(canvas, pts[i - 1], pts[i], ctx.trail_bgr, thickness, cv2.LINE_AA)

    primary_lm = (
        snapshot.primary_landmarks
        if snapshot.primary_landmarks is not None
        else (vf.primary_hand.landmarks if vf.primary_hand is not None else None)
    )
    pts_px = _draw_landmarks(canvas, primary_lm, ctx.skeleton_bgr, ctx.joint_bgr)

    if snapshot.secondary_landmarks is not None:
        sec_pts = _draw_landmarks(
            canvas,
            snapshot.secondary_landmarks,
            _COLOR_SCROLL_PINCH if snapshot.secondary_pinching else ctx.skeleton_bgr,
            _COLOR_SCROLL_PINCH if snapshot.secondary_pinching else ctx.joint_bgr,
        )
        if sec_pts is not None and snapshot.secondary_pinching:
            s_thumb, s_index = sec_pts[4], sec_pts[8]
            smx, smy = (s_thumb[0] + s_index[0]) // 2, (s_thumb[1] + s_index[1]) // 2
            cv2.line(canvas, s_thumb, s_index, _COLOR_SCROLL_PINCH, 3, cv2.LINE_AA)
            cv2.circle(canvas, (smx, smy), 18, _COLOR_SCROLL_PINCH, 3, cv2.LINE_AA)

    if pts_px is not None and not snapshot.scroll_mode:
        thumb, index, middle = pts_px[4], pts_px[8], pts_px[12]
        if snapshot.left_pinching:
            mx, my = (thumb[0] + index[0]) // 2, (thumb[1] + index[1]) // 2
            cv2.line(canvas, thumb, index, _COLOR_LEFT_PINCH, 3, cv2.LINE_AA)
            cv2.circle(canvas, (mx, my), 18, _COLOR_LEFT_PINCH, 3, cv2.LINE_AA)
        elif snapshot.right_pinching:
            mx, my = (thumb[0] + middle[0]) // 2, (thumb[1] + middle[1]) // 2
            cv2.line(canvas, thumb, middle, _COLOR_RIGHT_PINCH, 3, cv2.LINE_AA)
            cv2.circle(canvas, (mx, my), 18, _COLOR_RIGHT_PINCH, 3, cv2.LINE_AA)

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

    primary = vf.primary_hand
    label = f"Mouse: {snapshot.pose_label}"
    if primary is None:
        hud = f"Hand: None  |  Active: {label.upper()}"
    else:
        side = primary.handedness or "Detected"
        conf_pct = int(round(max(0.0, min(1.0, primary.confidence)) * 100))
        hud = (
            f"Hand: {side}  |  Confidence: {conf_pct}%  |  Active: {label.upper()}"
            if conf_pct > 0
            else f"Hand: {side}  |  Active: {label.upper()}"
        )
    _draw_pill(canvas, hud, 12, h - 40, ctx.badge_bgr, ctx.skeleton_bgr, alpha=0.76)
    if ctx.last_action_text:
        _draw_pill(
            canvas, ctx.last_action_text[:56], 12, h - 78, ctx.badge_bgr, ctx.skeleton_bgr, alpha=0.80
        )
    return cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)
