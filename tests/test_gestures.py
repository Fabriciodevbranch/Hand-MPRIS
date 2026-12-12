"""Unit tests for the pure-Python gesture recognizer using synthetic landmarks."""

from __future__ import annotations

from hand_mpris.config import AppConfig
from hand_mpris.gestures import (
    GestureRecognizer,
    GestureType,
    HandPose,
    classify_hand_pose,
)
from hand_mpris.tracker import HandFrame


def make_hand(
    cx: float = 0.5,
    cy: float = 0.5,
    palm_size: float = 0.12,
    open_hand: bool = True,
) -> tuple[tuple[float, float, float], ...]:
    """Synthesize a realistic 21-landmark open palm or closed fist centered around (cx, cy)."""
    pts: list[tuple[float, float, float]] = [(cx, cy, 0.0)] * 21
    # Wrist below palm center
    wx, wy = cx, cy + palm_size * 0.65
    pts[0] = (wx, wy, 0.0)

    # Thumb landmarks (1..4)
    pts[1] = (wx - palm_size * 0.35, wy - palm_size * 0.25, 0.0)
    pts[2] = (wx - palm_size * 0.55, wy - palm_size * 0.50, 0.0)
    pts[3] = (wx - palm_size * 0.70, wy - palm_size * 0.72, 0.0)
    pts[4] = (
        (wx - palm_size * 0.85, wy - palm_size * 0.90, 0.0)
        if open_hand
        else (wx - palm_size * 0.20, wy - palm_size * 0.60, 0.0)
    )

    # Four fingers: index(5..8), middle(9..12), ring(13..16), pinky(17..20)
    x_offsets = (-0.30, -0.05, 0.18, 0.40)
    for idx_offset, base in zip(x_offsets, (5, 9, 13, 17)):
        mx = wx + palm_size * idx_offset
        my = wy - palm_size * 1.0  # MCP at distance ~1.0 palm_size from wrist
        pts[base] = (mx, my, 0.0)
        if open_hand:
            pts[base + 1] = (mx, my - palm_size * 0.45, 0.0)  # PIP
            pts[base + 2] = (mx, my - palm_size * 0.72, 0.0)  # DIP
            pts[base + 3] = (mx, my - palm_size * 0.95, 0.0)  # TIP extended far
        else:
            pts[base + 1] = (mx, my - palm_size * 0.25, 0.0)  # PIP
            pts[base + 2] = (mx, my + palm_size * 0.05, 0.0)  # DIP curled inward
            pts[base + 3] = (mx, my + palm_size * 0.20, 0.0)  # TIP curled below MCP

    return tuple(pts)


def test_classify_open_and_closed_poses() -> None:
    assert classify_hand_pose(make_hand(open_hand=True)) == HandPose.OPEN
    assert classify_hand_pose(make_hand(open_hand=False)) == HandPose.CLOSED


def test_open_to_closed_emits_pause_and_closed_to_open_emits_play() -> None:
    cfg = AppConfig(pose_responsiveness=0.8)  # 3 frames debounce
    rec = GestureRecognizer(cfg)

    events = []
    t = 1.0
    # Show open hand (3 frames) -> becomes OPEN, should NOT fire PLAY on initial entry
    for _ in range(4):
        snap = rec.update(HandFrame(t, make_hand(open_hand=True)))
        events.extend(snap.events)
        t += 0.033
    assert events == []
    assert snap.pose == HandPose.OPEN

    # Close hand (4 frames) -> should emit PAUSE once
    for _ in range(5):
        snap = rec.update(HandFrame(t, make_hand(open_hand=False)))
        events.extend(snap.events)
        t += 0.033
    assert [e.gesture for e in events] == [GestureType.PAUSE]
    assert snap.pose == HandPose.CLOSED

    # Open hand again (4 frames) -> should emit PLAY once
    events.clear()
    for _ in range(5):
        snap = rec.update(HandFrame(t, make_hand(open_hand=True)))
        events.extend(snap.events)
        t += 0.033
    assert [e.gesture for e in events] == [GestureType.PLAY]


def test_swipe_left_next_and_cooldown_blocks_return_bounce() -> None:
    cfg = AppConfig(
        swipe_sensitivity=0.65,
        swipe_cooldown_sec=0.9,
        entry_grace_sec=0.2,
    )
    rec = GestureRecognizer(cfg)
    t = 1.0

    # Hold open hand still past entry grace period
    for _ in range(10):
        rec.update(HandFrame(t, make_hand(cx=0.65, cy=0.5, open_hand=True)))
        t += 0.033

    # Swipe LEFT (decreasing x)
    fired = []
    for step in range(1, 8):
        x = 0.65 - step * 0.035
        snap = rec.update(HandFrame(t, make_hand(cx=x, cy=0.5, open_hand=True)))
        fired.extend(snap.events)
        t += 0.033
    assert [e.gesture for e in fired] == [GestureType.NEXT]

    # Immediately return hand RIGHT within cooldown -> must NOT fire PREVIOUS
    bounce_fired = []
    for step in range(1, 8):
        x = 0.40 + step * 0.035
        snap = rec.update(HandFrame(t, make_hand(cx=x, cy=0.5, open_hand=True)))
        bounce_fired.extend(snap.events)
        t += 0.033
    assert bounce_fired == []


def test_swipe_right_previous() -> None:
    cfg = AppConfig(swipe_sensitivity=0.65, entry_grace_sec=0.2)
    rec = GestureRecognizer(cfg)
    t = 1.0

    for _ in range(10):
        rec.update(HandFrame(t, make_hand(cx=0.35, cy=0.5, open_hand=True)))
        t += 0.033

    fired = []
    for step in range(1, 8):
        x = 0.35 + step * 0.035
        snap = rec.update(HandFrame(t, make_hand(cx=x, cy=0.5, open_hand=True)))
        fired.extend(snap.events)
        t += 0.033
    assert [e.gesture for e in fired] == [GestureType.PREVIOUS]


def test_continuous_stepwise_volume_up_and_down() -> None:
    cfg = AppConfig(
        volume_sensitivity=0.70,
        entry_grace_sec=0.2,
        bottom_edge_guard=0.85,
    )
    rec = GestureRecognizer(cfg)
    t = 1.0

    # Settle hand open past entry grace period
    for _ in range(10):
        rec.update(HandFrame(t, make_hand(cx=0.5, cy=0.65, open_hand=True)))
        t += 0.033

    # Continuously raise hand UP (y decreases from 0.65 -> 0.25)
    up_events = []
    for step in range(1, 17):
        y = 0.65 - step * 0.025
        snap = rec.update(HandFrame(t, make_hand(cx=0.5, cy=y, open_hand=True)))
        up_events.extend(snap.events)
        t += 0.033

    assert len(up_events) >= 3
    assert all(e.gesture == GestureType.VOLUME_UP for e in up_events)

    # Continuously lower hand DOWN (y increases from 0.25 -> 0.70)
    down_events = []
    for step in range(1, 19):
        y = 0.25 + step * 0.025
        snap = rec.update(HandFrame(t, make_hand(cx=0.5, cy=y, open_hand=True)))
        down_events.extend(snap.events)
        t += 0.033

    assert len(down_events) >= 3
    assert all(e.gesture == GestureType.VOLUME_DOWN for e in down_events)


def test_bottom_edge_guard_blocks_lowering_hand_out_of_frame() -> None:
    cfg = AppConfig(
        volume_sensitivity=0.80,
        entry_grace_sec=0.1,
        bottom_edge_guard=0.80,
    )
    rec = GestureRecognizer(cfg)
    t = 1.0

    for _ in range(8):
        rec.update(HandFrame(t, make_hand(cx=0.5, cy=0.82, open_hand=True)))
        t += 0.033

    fired = []
    for step in range(1, 8):
        y = 0.82 + step * 0.025
        snap = rec.update(HandFrame(t, make_hand(cx=0.5, cy=y, open_hand=True)))
        fired.extend(snap.events)
        t += 0.033
    assert fired == []


def test_smooth_slow_horizontal_slide_triggers_next_and_previous() -> None:
    """A smooth 0.6s open-hand slide should trigger reliably (not require a rapid flick)."""
    cfg = AppConfig(swipe_sensitivity=0.55, entry_grace_sec=0.2, swipe_cooldown_sec=0.5)
    rec = GestureRecognizer(cfg)
    t = 1.0

    # Settle open hand past grace period
    for _ in range(10):
        rec.update(HandFrame(t, make_hand(cx=0.60, cy=0.5, open_hand=True)))
        t += 0.033

    # Smooth slide LEFT over ~0.6s (18 frames)
    fired = []
    for step in range(1, 19):
        x = 0.60 - step * 0.012
        snap = rec.update(HandFrame(t, make_hand(cx=x, cy=0.5, open_hand=True)))
        fired.extend(snap.events)
        t += 0.033
    assert [e.gesture for e in fired] == [GestureType.NEXT]


def test_windup_then_slide_left_triggers_next() -> None:
    """Moving slightly right to wind up before sliding left should still trigger NEXT."""
    cfg = AppConfig(swipe_sensitivity=0.60, entry_grace_sec=0.15)
    rec = GestureRecognizer(cfg)
    t = 1.0

    for _ in range(8):
        rec.update(HandFrame(t, make_hand(cx=0.50, cy=0.5, open_hand=True)))
        t += 0.033

    # Small wind-up right (0.50 -> 0.56)
    for step in range(1, 4):
        rec.update(HandFrame(t, make_hand(cx=0.50 + step * 0.02, cy=0.5, open_hand=True)))
        t += 0.033

    # Now slide left (0.56 -> 0.42)
    fired = []
    for step in range(1, 10):
        x = 0.56 - step * 0.018
        snap = rec.update(HandFrame(t, make_hand(cx=x, cy=0.5, open_hand=True)))
        fired.extend(snap.events)
        t += 0.033
    assert [e.gesture for e in fired] == [GestureType.NEXT]


def test_closed_fist_motion_does_not_trigger_swipe_or_volume() -> None:
    """Moving a closed fist left, right, up, or down must not trigger motion gestures."""
    cfg = AppConfig(
        swipe_sensitivity=0.90,
        volume_sensitivity=0.90,
        entry_grace_sec=0.1,
        require_open_for_motion=True,
    )
    rec = GestureRecognizer(cfg)
    t = 1.0

    # Hold closed fist past grace period
    for _ in range(10):
        rec.update(HandFrame(t, make_hand(cx=0.5, cy=0.5, open_hand=False)))
        t += 0.033

    fired = []
    # Move left, right, up, down with closed fist
    for x in (0.45, 0.35, 0.25, 0.40, 0.60, 0.80):
        snap = rec.update(HandFrame(t, make_hand(cx=x, cy=0.5, open_hand=False)))
        fired.extend(snap.events)
        t += 0.033
    for y in (0.45, 0.35, 0.25, 0.40, 0.55, 0.70):
        snap = rec.update(HandFrame(t, make_hand(cx=0.5, cy=y, open_hand=False)))
        fired.extend(snap.events)
        t += 0.033

    assert fired == []


def make_one_finger_hand(
    cx: float = 0.5,
    cy: float = 0.5,
    palm_size: float = 0.12,
) -> tuple[tuple[float, float, float], ...]:
    """Synthesize a hand with only the index finger extended and other 3 fingers curled."""
    pts = list(make_hand(cx=cx, cy=cy, palm_size=palm_size, open_hand=False))
    wx, wy = pts[0][0], pts[0][1]
    mx = wx + palm_size * (-0.30)
    my = wy - palm_size * 1.0
    pts[5] = (mx, my, 0.0)
    pts[6] = (mx, my - palm_size * 0.45, 0.0)
    pts[7] = (mx, my - palm_size * 0.72, 0.0)
    pts[8] = (mx, my - palm_size * 0.95, 0.0)
    return tuple(pts)


def test_one_finger_pose_ignored_when_experimental_disabled() -> None:
    assert classify_hand_pose(make_one_finger_hand()) == HandPose.ONE_FINGER

    cfg = AppConfig(experimental_voice_search=False)
    rec = GestureRecognizer(cfg)
    t = 1.0
    fired = []
    for _ in range(8):
        snap = rec.update(HandFrame(t, make_one_finger_hand()))
        fired.extend(snap.events)
        t += 0.033
    for _ in range(8):
        snap = rec.update(HandFrame(t, make_hand(open_hand=False)))
        fired.extend(snap.events)
        t += 0.033
    assert fired == []


def test_one_finger_voice_start_and_close_voice_stop() -> None:
    cfg = AppConfig(experimental_voice_search=True, pose_responsiveness=0.8)
    rec = GestureRecognizer(cfg)
    t = 1.0

    # Raise 1 finger -> VOICE_START
    start_events = []
    for _ in range(6):
        snap = rec.update(HandFrame(t, make_one_finger_hand()))
        start_events.extend(snap.events)
        t += 0.033
    assert [e.gesture for e in start_events] == [GestureType.VOICE_START]

    # Moving while 1 finger is up must NOT fire swipe or volume
    mid_events = []
    for step in range(1, 7):
        snap = rec.update(HandFrame(t, make_one_finger_hand(cx=0.5 - step * 0.04, cy=0.5)))
        mid_events.extend(snap.events)
        t += 0.033
    assert mid_events == []

    # Close finger -> VOICE_STOP (and must NOT emit PAUSE)
    stop_events = []
    for _ in range(6):
        snap = rec.update(HandFrame(t, make_hand(open_hand=False)))
        stop_events.extend(snap.events)
        t += 0.033
    assert [e.gesture for e in stop_events] == [GestureType.VOICE_STOP]


def make_two_fingers_hand(
    cx: float = 0.5,
    cy: float = 0.5,
    palm_size: float = 0.12,
) -> tuple[tuple[float, float, float], ...]:
    """Synthesize a hand with only index + middle fingers extended and ring + pinky curled."""
    pts = list(make_one_finger_hand(cx=cx, cy=cy, palm_size=palm_size))
    wx, wy = pts[0][0], pts[0][1]
    mx = wx + palm_size * (-0.05)
    my = wy - palm_size * 1.0
    pts[9] = (mx, my, 0.0)
    pts[10] = (mx, my - palm_size * 0.45, 0.0)
    pts[11] = (mx, my - palm_size * 0.72, 0.0)
    pts[12] = (mx, my - palm_size * 0.95, 0.0)
    return tuple(pts)


def test_two_fingers_ignored_when_experimental_disabled() -> None:
    assert classify_hand_pose(make_two_fingers_hand()) == HandPose.TWO_FINGERS

    cfg = AppConfig(experimental_voice_search=False)
    rec = GestureRecognizer(cfg)
    t = 1.0
    fired = []
    for _ in range(10):
        snap = rec.update(HandFrame(t, make_two_fingers_hand()))
        fired.extend(snap.events)
        t += 0.033
    assert fired == []


def test_two_fingers_emits_close_tab_once_and_closing_does_not_pause() -> None:
    cfg = AppConfig(experimental_voice_search=True, pose_responsiveness=0.8)
    rec = GestureRecognizer(cfg)
    t = 1.0

    # Hold 2 fingers up for 12 frames -> emits VOICE_CLOSE_TAB exactly once
    fired = []
    for _ in range(12):
        snap = rec.update(HandFrame(t, make_two_fingers_hand()))
        fired.extend(snap.events)
        t += 0.033
    assert [e.gesture for e in fired] == [GestureType.VOICE_CLOSE_TAB]

    # Closing from 2 fingers into a fist must NOT emit PAUSE
    close_fired = []
    for _ in range(8):
        snap = rec.update(HandFrame(t, make_hand(open_hand=False)))
        close_fired.extend(snap.events)
        t += 0.033
    assert close_fired == []

    # Raising 2 fingers again immediately (starting inside cooldown and holding past it)
    # must cleanly emit a second VOICE_CLOSE_TAB once cooldown elapses!
    second_fired = []
    for _ in range(30):  # ~1.0s
        snap = rec.update(HandFrame(t, make_two_fingers_hand()))
        second_fired.extend(snap.events)
        t += 0.033
    assert [e.gesture for e in second_fired] == [GestureType.VOICE_CLOSE_TAB]



