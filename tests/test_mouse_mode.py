"""Unit tests for v0.3.0 experimental Mouse Control Mode."""

from __future__ import annotations

import pytest

from hand_mpris.config import AppConfig
from hand_mpris.mouse_controller import (
    MouseInputController,
    _MOUSEEVENTF_HWHEEL,
    _MOUSEEVENTF_WHEEL,
    _WHEEL_DELTA,
)
from hand_mpris.mouse_gestures import (
    MouseEvent,
    MouseEventType,
    MouseGestureTracker,
)
from hand_mpris.tracker import DetectedHand, HandFrame, normalize_handedness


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


def test_normalize_handedness_mirrored_and_unmirrored() -> None:
    assert normalize_handedness("Right", mirrored=True) == "Right"
    assert normalize_handedness("Left", mirrored=True) == "Left"
    assert normalize_handedness("Right", mirrored=False) == "Left"
    assert normalize_handedness("Left", mirrored=False) == "Right"


def test_secondary_hand_pinch_toggles_primary_hand_xy_scroll_and_returns() -> None:
    cfg = AppConfig(
        app_mode="mouse",
        mouse_primary_hand="right",
        mouse_tracking_mode="relative",
        mouse_smoothing=0.0,
        mouse_drag_enabled=True,
    )
    tracker = MouseGestureTracker(cfg)

    def _dual(t: float, rx: float, ry: float, sec_pinch: str = "none", r_pinch: str = "none") -> HandFrame:
        right = DetectedHand(landmarks=_make_mouse_hand(cx=rx, cy=ry, pinch=r_pinch), handedness="Right", confidence=0.95)
        left = DetectedHand(landmarks=_make_mouse_hand(cx=0.25, cy=0.50, pinch=sec_pinch), handedness="Left", confidence=0.95)
        return HandFrame(timestamp=t, landmarks=right.landmarks, handedness="Right", confidence=0.95, hands=(right, left))

    # 1. Showing ONLY secondary (Left) hand must NOT move cursor when primary is Right
    only_left = DetectedHand(landmarks=_make_mouse_hand(cx=0.25, cy=0.50), handedness="Left", confidence=0.95)
    s_idle = tracker.update(HandFrame(timestamp=0.0, landmarks=only_left.landmarks, handedness="Left", hands=(only_left,)))
    assert s_idle.pointer_norm is None
    assert s_idle.events == ()

    # 2. Normal movement with Right (primary) hand while Left (secondary) is unpinched
    tracker.update(_dual(0.05, 0.60, 0.50, sec_pinch="none"))
    s_move = tracker.update(_dual(0.08, 0.68, 0.55, sec_pinch="none"))
    assert s_move.scroll_mode is False
    assert any(e.event_type == MouseEventType.MOVE_REL for e in s_move.events)

    # 3. Engage Left (secondary) Thumb+Index pinch -> primary hand enters X/Y scroll mode
    for i in range(3):
        s_eng = tracker.update(_dual(0.15 + i * 0.03, 0.68, 0.55, sec_pinch="left"))
    assert s_eng.scroll_mode is True
    assert s_eng.secondary_pinching is True

    # Move primary hand RIGHT and UP -> positive scroll dx (right) and positive scroll dy (up), NO cursor moves
    s_scroll = tracker.update(_dual(0.28, 0.78, 0.42, sec_pinch="left"))
    assert s_scroll.scroll_mode is True
    scroll_evs = [e for e in s_scroll.events if e.event_type == MouseEventType.SCROLL]
    assert len(scroll_evs) == 1
    assert scroll_evs[0].dx > 0
    assert scroll_evs[0].dy > 0
    assert not any(e.event_type in (MouseEventType.MOVE_REL, MouseEventType.MOVE_ABS) for e in s_scroll.events)

    # Move primary hand LEFT and DOWN -> negative scroll dx (left) and negative scroll dy (down)
    s_scroll2 = tracker.update(_dual(0.32, 0.66, 0.58, sec_pinch="left"))
    scroll_evs2 = [e for e in s_scroll2.events if e.event_type == MouseEventType.SCROLL]
    assert len(scroll_evs2) == 1
    assert scroll_evs2[0].dx < 0
    assert scroll_evs2[0].dy < 0

    # 4. Release secondary pinch -> returns to normal primary cursor movement cleanly
    for i in range(3):
        s_rel = tracker.update(_dual(0.40 + i * 0.03, 0.66, 0.58, sec_pinch="none"))
    assert s_rel.scroll_mode is False
    s_back = tracker.update(_dual(0.55, 0.74, 0.62, sec_pinch="none"))
    assert s_back.scroll_mode is False
    assert any(e.event_type == MouseEventType.MOVE_REL for e in s_back.events)


def test_left_handed_primary_config_and_drag_release_on_scroll() -> None:
    cfg = AppConfig(
        app_mode="mouse",
        mouse_primary_hand="left",
        mouse_tracking_mode="relative",
        mouse_smoothing=0.0,
        mouse_drag_enabled=True,
    )
    tracker = MouseGestureTracker(cfg)

    def _dual(t: float, lx: float, ly: float, l_pinch: str = "none", r_pinch: str = "none") -> HandFrame:
        left = DetectedHand(landmarks=_make_mouse_hand(cx=lx, cy=ly, pinch=l_pinch), handedness="Left", confidence=0.95)
        right = DetectedHand(landmarks=_make_mouse_hand(cx=0.75, cy=0.50, pinch=r_pinch), handedness="Right", confidence=0.95)
        return HandFrame(timestamp=t, landmarks=left.landmarks, handedness="Left", confidence=0.95, hands=(left, right))

    # Engage primary (Left) hand drag
    for i in range(3):
        tracker.update(_dual(0.05 + i * 0.03, 0.30, 0.50, l_pinch="left", r_pinch="none"))

    # Now pinch secondary (Right) hand -> must release LEFT_UP safely and enter scroll mode
    events_on_switch = []
    for i in range(3):
        snap = tracker.update(_dual(0.20 + i * 0.03, 0.30, 0.50, l_pinch="left", r_pinch="left"))
        events_on_switch.extend(e.event_type for e in snap.events)
    assert MouseEventType.LEFT_UP in events_on_switch
    assert snap.scroll_mode is True


def test_win32_scroll_dispatch_accumulates_x_and_y_notches() -> None:
    calls: list[tuple[int, int, int, int]] = []
    ctrl = MouseInputController(
        win32_sender=lambda dx, dy, flags, data=0: (calls.append((dx, dy, flags, data)), True)[1]
    )
    ctrl._backend = "win32"
    ctrl._tracking_mode = "relative"

    # Sub-notch scroll accumulates until >= 0.5
    ctrl.dispatch(MouseEvent(MouseEventType.SCROLL, 0.0, dx=0.4, dy=0.4))
    assert calls == []
    ctrl.dispatch(MouseEvent(MouseEventType.SCROLL, 0.03, dx=0.4, dy=0.4))
    flags_sent = {c[2]: c[3] for c in calls}
    assert flags_sent[_MOUSEEVENTF_WHEEL] == _WHEEL_DELTA
    assert flags_sent[_MOUSEEVENTF_HWHEEL] == _WHEEL_DELTA
