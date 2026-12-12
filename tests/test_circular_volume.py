"""Unit tests for v0.3.0 experimental Circular Index-Finger Volume control."""

from __future__ import annotations

import math

from hand_mpris.config import AppConfig
from hand_mpris.gestures import (
    GestureRecognizer,
    GestureType,
    HandPose,
    classify_hand_pose,
)
from hand_mpris.tracker import HandFrame


def _make_hand(
    cx: float = 0.5,
    cy: float = 0.5,
    scale: float = 0.14,
    mode: str = "open",
    tip_offset: tuple[float, float] = (0.0, 0.0),
    index_z_forward: float = 0.0,
) -> tuple[tuple[float, float, float], ...]:
    """Build synthetic 21-landmark hand for open, closed, one_finger, or index_point."""
    lm = [(cx, cy, 0.0) for _ in range(21)]
    lm[0] = (cx, cy + 0.65 * scale, 0.0)  # Wrist

    mcp_xs = [-0.30, -0.08, 0.14, 0.34]
    mcp_ys = [-0.25, -0.35, -0.30, -0.20]
    finger_specs = [
        (5, 6, 7, 8),
        (9, 10, 11, 12),
        (13, 14, 15, 16),
        (17, 18, 19, 20),
    ]

    # Thumb
    lm[1] = (cx - 0.35 * scale, cy + 0.35 * scale, 0.0)
    lm[2] = (cx - 0.48 * scale, cy + 0.15 * scale, 0.0)
    lm[3] = (cx - 0.58 * scale, cy - 0.02 * scale, 0.0)
    lm[4] = (cx - 0.65 * scale, cy - 0.15 * scale, 0.0)

    for idx, (mcp, pip, dip, tip) in enumerate(finger_specs):
        mx = cx + mcp_xs[idx] * scale
        my = cy + mcp_ys[idx] * scale
        lm[mcp] = (mx, my, 0.0)

        if mode == "open":
            lm[pip] = (mx, my - 0.45 * scale, 0.0)
            lm[dip] = (mx, my - 0.72 * scale, 0.0)
            lm[tip] = (mx, my - 0.98 * scale, 0.0)
        elif mode == "closed":
            lm[pip] = (mx, my + 0.15 * scale, 0.0)
            lm[dip] = (mx, my + 0.28 * scale, 0.0)
            lm[tip] = (mx, my + 0.35 * scale, 0.0)
        elif mode == "one_finger":
            if idx == 0:
                lm[pip] = (mx, my - 0.45 * scale, 0.0)
                lm[dip] = (mx, my - 0.72 * scale, 0.0)
                lm[tip] = (mx + tip_offset[0], my - 0.98 * scale + tip_offset[1], 0.0)
            else:
                lm[pip] = (mx, my + 0.15 * scale, 0.0)
                lm[dip] = (mx, my + 0.28 * scale, 0.0)
                lm[tip] = (mx, my + 0.35 * scale, 0.0)
        elif mode == "index_point":
            if idx == 0:
                # Pointing forward at the camera (z negative toward camera)
                z_val = -index_z_forward * scale if index_z_forward else -0.55 * scale
                lm[pip] = (mx + tip_offset[0] * 0.4, my + tip_offset[1] * 0.4, z_val * 0.45)
                lm[dip] = (mx + tip_offset[0] * 0.7, my + tip_offset[1] * 0.7, z_val * 0.75)
                lm[tip] = (mx + tip_offset[0], my + tip_offset[1], z_val)
            else:
                lm[pip] = (mx, my + 0.15 * scale, 0.0)
                lm[dip] = (mx, my + 0.28 * scale, 0.0)
                lm[tip] = (mx, my + 0.35 * scale, 0.0)

    return tuple(lm)


def test_classify_index_point_vs_upright_one_finger() -> None:
    upright = _make_hand(mode="one_finger")
    pointing = _make_hand(mode="index_point")

    assert classify_hand_pose(upright, detect_index_point=True) == HandPose.ONE_FINGER
    assert classify_hand_pose(pointing, detect_index_point=True) == HandPose.INDEX_POINT
    # When circular volume is disabled, INDEX_POINT is never returned
    assert classify_hand_pose(pointing, detect_index_point=False) != HandPose.INDEX_POINT


def test_circular_volume_clockwise_and_counterclockwise() -> None:
    cfg = AppConfig(
        experimental_circular_volume=True,
        experimental_voice_search=True,
        volume_sensitivity=0.80,
    )
    rec = GestureRecognizer(cfg)

    # Trace a clockwise circle in image coords (+x right, +y down):
    # angle increases from 0 -> 2*pi -> (cos(a), sin(a)) moves Right -> Down -> Left -> Up (CW!)
    radius = 0.06
    t = 0.0
    cw_events: list[GestureType] = []
    for step in range(36):
        angle = (step / 18.0) * 2.0 * math.pi
        ox = radius * math.cos(angle)
        oy = radius * math.sin(angle)
        snap = rec.update(
            HandFrame(timestamp=t, landmarks=_make_hand(mode="index_point", tip_offset=(ox, oy)))
        )
        cw_events.extend(ev.gesture for ev in snap.events)
        t += 0.03

    assert GestureType.VOLUME_UP in cw_events
    assert GestureType.VOLUME_DOWN not in cw_events
    assert GestureType.VOICE_START not in cw_events

    # Now trace a counterclockwise circle (angle decreases)
    rec.reset()
    t = 5.0
    ccw_events: list[GestureType] = []
    for step in range(36):
        angle = -(step / 18.0) * 2.0 * math.pi
        ox = radius * math.cos(angle)
        oy = radius * math.sin(angle)
        snap = rec.update(
            HandFrame(timestamp=t, landmarks=_make_hand(mode="index_point", tip_offset=(ox, oy)))
        )
        ccw_events.extend(ev.gesture for ev in snap.events)
        t += 0.03

    assert GestureType.VOLUME_DOWN in ccw_events
    assert GestureType.VOLUME_UP not in ccw_events
    assert GestureType.VOICE_START not in ccw_events


def test_circular_volume_replaces_vertical_open_hand_volume() -> None:
    cfg = AppConfig(
        experimental_circular_volume=True,
        entry_grace_sec=0.0,
        volume_sensitivity=0.9,
    )
    rec = GestureRecognizer(cfg)

    # Confirm OPEN hand and slide straight upward -> should NOT trigger vertical volume
    t = 0.0
    events: list[GestureType] = []
    for i in range(15):
        cy = 0.70 - i * 0.03
        snap = rec.update(HandFrame(timestamp=t, landmarks=_make_hand(cy=cy, mode="open")))
        events.extend(ev.gesture for ev in snap.events)
        t += 0.04

    assert GestureType.VOLUME_UP not in events
    assert GestureType.VOLUME_DOWN not in events


def test_upright_still_one_finger_still_triggers_voice_with_circular_volume_on() -> None:
    cfg = AppConfig(
        experimental_circular_volume=True,
        experimental_voice_search=True,
        pose_responsiveness=0.8,
    )
    rec = GestureRecognizer(cfg)

    t = 0.0
    events: list[GestureType] = []
    for _ in range(10):
        snap = rec.update(HandFrame(timestamp=t, landmarks=_make_hand(mode="one_finger")))
        events.extend(ev.gesture for ev in snap.events)
        t += 0.03

    assert GestureType.VOICE_START in events
