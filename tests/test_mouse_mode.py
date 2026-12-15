"""Unit tests for v0.3.0 experimental Mouse Control Mode."""

from __future__ import annotations

import pytest

from hand_mpris.config import AppConfig
from hand_mpris.mouse_controller import MouseInputController
from hand_mpris.mouse_gestures import (
    MouseEvent,
    MouseEventType,
    MouseGestureTracker,
)
from hand_mpris.tracker import HandFrame


def _make_mouse_hand(
    cx: float = 0.5,
    cy: float = 0.5,
    scale: float = 0.14,
    pinch: str = "none",  # "none" | "left" | "right"
) -> tuple[tuple[float, float, float], ...]:
    lm = [(cx, cy, 0.0) for _ in range(21)]
    lm[0] = (cx, cy + 0.65 * scale, 0.0)  # Wrist
    lm[5] = (cx - 0.10 * scale, cy - 0.30 * scale, 0.0)  # Index MCP
    lm[9] = (cx + 0.05 * scale, cy - 0.35 * scale, 0.0)  # Middle MCP
    lm[13] = (cx + 0.20 * scale, cy - 0.28 * scale, 0.0)
    lm[17] = (cx + 0.32 * scale, cy - 0.18 * scale, 0.0)

    # Default separated tips
    lm[4] = (cx - 0.55 * scale, cy - 0.10 * scale, 0.0)   # Thumb tip
    lm[8] = (cx - 0.15 * scale, cy - 1.10 * scale, 0.0)   # Index tip
    lm[12] = (cx + 0.05 * scale, cy - 1.15 * scale, 0.0)  # Middle tip

    if pinch == "left":
        # Thumb + Index circle
        lm[4] = (cx - 0.20 * scale, cy - 0.55 * scale, 0.0)
        lm[8] = (cx - 0.18 * scale, cy - 0.56 * scale, 0.0)
        lm[12] = (cx + 0.20 * scale, cy - 1.15 * scale, 0.0)
    elif pinch == "right":
        # Thumb + Middle circle
        lm[4] = (cx + 0.02 * scale, cy - 0.55 * scale, 0.0)
        lm[12] = (cx + 0.04 * scale, cy - 0.56 * scale, 0.0)
        lm[8] = (cx - 0.35 * scale, cy - 1.15 * scale, 0.0)

    return tuple(lm)


def test_mouse_relative_movement_and_pinch_clicks() -> None:
    cfg = AppConfig(
        app_mode="mouse",
        mouse_tracking_mode="relative",
        mouse_smoothing=0.0,
        mouse_drag_enabled=True,
    )
    tracker = MouseGestureTracker(cfg)

    # Move hand right & down -> positive relative dx, dy
    tracker.update(HandFrame(timestamp=0.0, landmarks=_make_mouse_hand(cx=0.40, cy=0.40)))
    snap = tracker.update(HandFrame(timestamp=0.03, landmarks=_make_mouse_hand(cx=0.48, cy=0.45)))
    rel_moves = [e for e in snap.events if e.event_type == MouseEventType.MOVE_REL]
    assert len(rel_moves) == 1
    assert rel_moves[0].dx > 0
    assert rel_moves[0].dy > 0

    # Pinch Thumb + Index -> LEFT_DOWN, then release -> LEFT_UP
    down_events = []
    for i in range(3):
        s = tracker.update(
            HandFrame(timestamp=0.10 + i * 0.03, landmarks=_make_mouse_hand(cx=0.48, cy=0.45, pinch="left"))
        )
        down_events.extend(e.event_type for e in s.events)
    assert MouseEventType.LEFT_DOWN in down_events
    assert MouseEventType.RIGHT_CLICK not in down_events

    up_events = []
    for i in range(3):
        s = tracker.update(
            HandFrame(timestamp=0.25 + i * 0.03, landmarks=_make_mouse_hand(cx=0.48, cy=0.45, pinch="none"))
        )
        up_events.extend(e.event_type for e in s.events)
    assert MouseEventType.LEFT_UP in up_events

    # Pinch Thumb + Middle -> RIGHT_CLICK
    right_events = []
    for i in range(3):
        s = tracker.update(
            HandFrame(timestamp=0.50 + i * 0.03, landmarks=_make_mouse_hand(cx=0.48, cy=0.45, pinch="right"))
        )
        right_events.extend(e.event_type for e in s.events)
    assert MouseEventType.RIGHT_CLICK in right_events
    assert MouseEventType.LEFT_DOWN not in right_events


def test_mouse_absolute_mapping_and_dropout_release() -> None:
    cfg = AppConfig(
        app_mode="mouse",
        mouse_tracking_mode="absolute",
        mouse_active_margin=0.20,
        mouse_smoothing=0.0,
        mouse_drag_enabled=True,
    )
    tracker = MouseGestureTracker(cfg)

    # Hand near top-left edge inside margin -> clamped to (0.0, 0.0)
    s1 = tracker.update(HandFrame(timestamp=0.0, landmarks=_make_mouse_hand(cx=0.10, cy=0.10)))
    abs_moves = [e for e in s1.events if e.event_type == MouseEventType.MOVE_ABS]
    assert len(abs_moves) == 1
    assert abs_moves[0].abs_x == 0.0
    assert abs_moves[0].abs_y == 0.0

    # Engage left drag then drop hand out of frame -> safety LEFT_UP must fire!
    for i in range(3):
        tracker.update(
            HandFrame(timestamp=0.10 + i * 0.03, landmarks=_make_mouse_hand(cx=0.5, cy=0.5, pinch="left"))
        )
    s_drop = tracker.update(HandFrame(timestamp=0.50, landmarks=None))
    assert any(e.event_type == MouseEventType.LEFT_UP for e in s_drop.events)


@pytest.mark.io
def test_mouse_controller_subpixel_and_safe_close() -> None:
    class _FakeUInput:
        def __init__(self) -> None:
            self.writes: list[tuple[int, int, int]] = []
            self.closed = False

        def write(self, etype: int, code: int, val: int) -> None:
            self.writes.append((etype, code, val))

        def syn(self) -> None:
            pass

        def close(self) -> None:
            self.closed = True

    ctrl = MouseInputController()
    fake = _FakeUInput()
    ctrl._uinput = fake
    ctrl._backend = "uinput"
    ctrl._tracking_mode = "relative"

    # Two sub-pixel moves of 0.4px -> first rounds to 0, second accumulates to 0.8 -> 1px
    ctrl.dispatch(MouseEvent(MouseEventType.MOVE_REL, 0.0, dx=0.4, dy=0.0))
    assert len(fake.writes) == 0
    ctrl.dispatch(MouseEvent(MouseEventType.MOVE_REL, 0.03, dx=0.4, dy=0.0))
    assert len(fake.writes) == 1
    assert fake.writes[0][2] == 1

    # Hold left button and close -> must emit release (val=0) before closing
    emitted, _ = ctrl.dispatch(MouseEvent(MouseEventType.LEFT_DOWN, 0.1))
    assert emitted is True
    ctrl.close()
    assert fake.closed is True
    assert fake.writes[-1][2] == 0
