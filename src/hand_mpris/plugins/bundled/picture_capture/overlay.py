"""Preview overlay renderer contributed by the Picture Capture bundled plugin."""

from __future__ import annotations

import math

import cv2
import numpy as np

from hand_mpris_sdk import BasicHandPose, HAND_CONNECTIONS, OverlayRenderContext

_COLOR_TIP_OPEN = (194, 87, 126)
_COLOR_TIP_CLOSED = (150, 90, 235)
_COLOR_PALM = (255, 235, 245)
_FINGERTIP_IDS = {4, 8, 12, 16, 20}


def _draw_hud_pill(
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


def render_picture_overlay(ctx: OverlayRenderContext) -> np.ndarray:
    """Draw Picture Capture countdown ring, shutter flash, and HUD onto ``ctx.canvas``."""
    canvas = ctx.canvas
    snapshot = ctx.snapshot
    vf = ctx.vision_frame
    h, w = canvas.shape[:2]

    if not snapshot.counting_down:
        primary = vf.primary_hand
        if primary is not None and len(primary.landmarks) >= 21:
            pts_px = [(int(x * w), int(y * h)) for x, y, _ in primary.landmarks]
            for a, b in HAND_CONNECTIONS:
                cv2.line(canvas, pts_px[a], pts_px[b], ctx.skeleton_bgr, 2, cv2.LINE_AA)
            tip_color = (
                _COLOR_TIP_CLOSED if snapshot.pose == BasicHandPose.CLOSED else _COLOR_TIP_OPEN
            )
            for idx, (px, py) in enumerate(pts_px):
                radius = 5 if idx in _FINGERTIP_IDS else 3
                color = tip_color if idx in _FINGERTIP_IDS else ctx.joint_bgr
                cv2.circle(canvas, (px, py), radius, color, -1, cv2.LINE_AA)
        if snapshot.palm_center is not None:
            cx, cy = int(snapshot.palm_center[0] * w), int(snapshot.palm_center[1] * h)
            cv2.circle(canvas, (cx, cy), 9, _COLOR_PALM, 2, cv2.LINE_AA)

    if snapshot.counting_down:
        cx, cy = w // 2, h // 2
        radius = max(44, min(w, h) // 6)
        overlay = canvas.copy()
        cv2.circle(overlay, (cx, cy), radius, ctx.badge_bgr, -1, cv2.LINE_AA)
        cv2.addWeighted(overlay, 0.58, canvas, 0.42, 0, canvas)

        total = max(1.0, float(snapshot.total_sec))
        frac = max(0.0, min(1.0, snapshot.remaining_sec / total))
        end_angle = int(-90 + 360 * frac)
        cv2.ellipse(
            canvas, (cx, cy), (radius, radius), 0, -90, end_angle, ctx.skeleton_bgr, 5, cv2.LINE_AA
        )

        digit = str(max(1, int(math.ceil(snapshot.remaining_sec))))
        font = cv2.FONT_HERSHEY_SIMPLEX
        (tw, th), _ = cv2.getTextSize(digit, font, 2.1, 4)
        cv2.putText(
            canvas,
            digit,
            (cx - tw // 2, cy + th // 2),
            font,
            2.1,
            (255, 250, 255),
            4,
            cv2.LINE_AA,
        )

    if snapshot.flash_alpha > 0.01:
        flash = np.full_like(canvas, (255, 246, 255))
        alpha = min(0.85, snapshot.flash_alpha * 0.85)
        cv2.addWeighted(flash, alpha, canvas, 1.0 - alpha, 0, canvas)

    badge_text = (
        f"Snap in {max(1, int(math.ceil(snapshot.remaining_sec)))}s"
        if snapshot.counting_down
        else f"Picture: {snapshot.pose.value}"
    )
    primary = vf.primary_hand
    if primary is None:
        hud = f"Hand: None  |  Active: {badge_text.upper()}"
    else:
        side = primary.handedness or "Detected"
        conf_pct = int(round(max(0.0, min(1.0, primary.confidence)) * 100))
        hud = (
            f"Hand: {side}  |  Confidence: {conf_pct}%  |  Active: {badge_text.upper()}"
            if conf_pct > 0
            else f"Hand: {side}  |  Active: {badge_text.upper()}"
        )
    _draw_hud_pill(canvas, hud, 12, h - 40, ctx.badge_bgr, ctx.skeleton_bgr, alpha=0.76)
    if ctx.last_action_text:
        _draw_hud_pill(
            canvas, ctx.last_action_text[:56], 12, h - 78, ctx.badge_bgr, ctx.skeleton_bgr, alpha=0.80
        )
    return cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)
