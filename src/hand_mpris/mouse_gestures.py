"""Pure-Python hand gesture tracker for experimental Mouse Control Mode.

Maps hand motion to pointer movement (Relative trackpad or Absolute screen map)
and pinch-circle gestures to mouse buttons:
  - Thumb + Index circle  -> Left Click (or hold-to-drag when enabled)
  - Thumb + Middle circle -> Right Click
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass
from enum import Enum
from typing import Sequence

from hand_mpris.config import AppConfig
from hand_mpris.gestures import compute_palm_metrics
from hand_mpris.tracker import HandFrame


class MouseEventType(str, Enum):
    MOVE_REL = "move_rel"
    MOVE_ABS = "move_abs"
    LEFT_DOWN = "left_down"
    LEFT_UP = "left_up"
    LEFT_CLICK = "left_click"
    RIGHT_CLICK = "right_click"


@dataclass(frozen=True)
class MouseEvent:
    event_type: MouseEventType
    timestamp: float
    dx: float = 0.0
    dy: float = 0.0
    abs_x: float = 0.5
    abs_y: float = 0.5


@dataclass(frozen=True)
class MouseSnapshot:
    pose_label: str
    pointer_norm: tuple[float, float] | None
    palm_size: float
    left_pinching: bool
    right_pinching: bool
    left_pinch_ratio: float
    right_pinch_ratio: float
    trail: tuple[tuple[float, float], ...]
    events: tuple[MouseEvent, ...]


def _dist2d(a: Sequence[float], b: Sequence[float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def compute_cursor_anchor(landmarks: Sequence[Sequence[float]]) -> tuple[float, float]:
    """Compute a pinch-stable cursor anchor near the upper palm / index knuckle.

    Tracking the upper palm instead of the index fingertip keeps the cursor
    steady on a target button while the index/middle fingers pinch toward the thumb.
    """
    lm0 = landmarks[0]  # Wrist
    lm5 = landmarks[5]  # Index MCP
    lm9 = landmarks[9]  # Middle MCP
    ax = 0.45 * lm5[0] + 0.35 * lm9[0] + 0.20 * lm0[0]
    ay = 0.45 * lm5[1] + 0.35 * lm9[1] + 0.20 * lm0[1]
    return (ax, ay)


class MouseGestureTracker:
    """Stateful hand-to-mouse gesture recognizer."""

    _DROPOUT_RESET_SEC = 0.18
    _PINCH_DEBOUNCE_FRAMES = 2
    _HYSTERESIS_RELEASE_MULT = 1.38
    _LEFT_TAP_COOLDOWN_SEC = 0.28
    _RIGHT_CLICK_COOLDOWN_SEC = 0.48
    _TRAIL_WINDOW_SEC = 0.30

    def __init__(self, config: AppConfig | None = None) -> None:
        self._config = (config or AppConfig()).clamp()
        self.reset()

    def update_config(self, config: AppConfig) -> None:
        prev_mode = self._config.mouse_tracking_mode
        self._config = config.clamp()
        if self._config.mouse_tracking_mode != prev_mode:
            self._prev_smooth_pos = None

    def reset(self) -> None:
        self._hand_last_seen: float | None = None
        self._smooth_pos: tuple[float, float] | None = None
        self._prev_smooth_pos: tuple[float, float] | None = None
        self._trail: deque[tuple[float, float, float]] = deque(maxlen=24)

        self._left_pinched: bool = False
        self._left_down_emitted: bool = False
        self._left_engage_count: int = 0
        self._left_release_count: int = 0
        self._left_cooldown_until: float = 0.0

        self._right_pinched: bool = False
        self._right_engage_count: int = 0
        self._right_release_count: int = 0
        self._right_cooldown_until: float = 0.0

    def update(self, frame: HandFrame) -> MouseSnapshot:
        """Process one HandFrame and return mouse cursor & pinch-click events."""
        now = frame.timestamp
        events: list[MouseEvent] = []

        if frame.landmarks is None or len(frame.landmarks) < 21:
            if (
                self._hand_last_seen is not None
                and (now - self._hand_last_seen) > self._DROPOUT_RESET_SEC
            ):
                if self._left_down_emitted:
                    events.append(MouseEvent(MouseEventType.LEFT_UP, now))
                self.reset()
            return MouseSnapshot(
                pose_label="Idle",
                pointer_norm=None,
                palm_size=0.0,
                left_pinching=self._left_pinched,
                right_pinching=self._right_pinched,
                left_pinch_ratio=9.9,
                right_pinch_ratio=9.9,
                trail=tuple((x, y) for _, x, y in self._trail),
                events=tuple(events),
            )

        self._hand_last_seen = now
        _, palm_size = compute_palm_metrics(frame.landmarks)
        raw_x, raw_y = compute_cursor_anchor(frame.landmarks)

        # 1. Velocity-adaptive exponential smoothing
        if self._smooth_pos is None:
            sx, sy = raw_x, raw_y
        else:
            prev_x, prev_y = self._smooth_pos
            speed = math.hypot(raw_x - prev_x, raw_y - prev_y)
            # Base alpha from smoothing slider (0.0 -> 0.85 snappy, 1.0 -> 0.14 heavy smooth)
            base_alpha = 0.85 - self._config.mouse_smoothing * 0.71
            # Boost responsiveness during fast intentional sweeps
            vel_boost = min(0.55, speed * 9.0)
            alpha = max(0.10, min(0.95, base_alpha + vel_boost))
            sx = prev_x + alpha * (raw_x - prev_x)
            sy = prev_y + alpha * (raw_y - prev_y)

        self._smooth_pos = (sx, sy)
        self._trail.append((now, sx, sy))
        while self._trail and (now - self._trail[0][0]) > self._TRAIL_WINDOW_SEC:
            self._trail.popleft()

        # 2. Pinch circle distances (normalized by palm size)
        thumb_tip = frame.landmarks[4]
        index_tip = frame.landmarks[8]
        middle_tip = frame.landmarks[12]

        left_ratio = _dist2d(thumb_tip, index_tip) / palm_size
        right_ratio = _dist2d(thumb_tip, middle_tip) / palm_size

        engage_thresh = self._config.mouse_pinch_threshold_palm_units
        release_thresh = engage_thresh * self._HYSTERESIS_RELEASE_MULT

        # Left Click (Thumb + Index circle)
        left_near = left_ratio <= engage_thresh and left_ratio <= right_ratio * 1.08
        if not self._left_pinched:
            if left_near and not self._right_pinched:
                self._left_engage_count += 1
                if self._left_engage_count >= self._PINCH_DEBOUNCE_FRAMES:
                    self._left_pinched = True
                    self._left_engage_count = 0
                    self._left_release_count = 0
                    if self._config.mouse_drag_enabled:
                        self._left_down_emitted = True
                        events.append(MouseEvent(MouseEventType.LEFT_DOWN, now))
                    elif now >= self._left_cooldown_until:
                        self._left_cooldown_until = now + self._LEFT_TAP_COOLDOWN_SEC
                        events.append(MouseEvent(MouseEventType.LEFT_CLICK, now))
            else:
                self._left_engage_count = 0
        else:
            if left_ratio >= release_thresh:
                self._left_release_count += 1
                if self._left_release_count >= self._PINCH_DEBOUNCE_FRAMES:
                    self._left_pinched = False
                    self._left_release_count = 0
                    if self._left_down_emitted:
                        self._left_down_emitted = False
                        events.append(MouseEvent(MouseEventType.LEFT_UP, now))
            else:
                self._left_release_count = 0

        # Right Click (Thumb + Middle circle), strictly excluded while left-pinching
        right_near = (
            not self._left_pinched
            and right_ratio <= engage_thresh
            and right_ratio < left_ratio * 0.92
        )
        if not self._right_pinched:
            if right_near:
                self._right_engage_count += 1
                if self._right_engage_count >= self._PINCH_DEBOUNCE_FRAMES:
                    self._right_pinched = True
                    self._right_engage_count = 0
                    self._right_release_count = 0
                    if now >= self._right_cooldown_until:
                        self._right_cooldown_until = now + self._RIGHT_CLICK_COOLDOWN_SEC
                        events.append(MouseEvent(MouseEventType.RIGHT_CLICK, now))
            else:
                self._right_engage_count = 0
        else:
            if right_ratio >= release_thresh:
                self._right_release_count += 1
                if self._right_release_count >= self._PINCH_DEBOUNCE_FRAMES:
                    self._right_pinched = False
                    self._right_release_count = 0
            else:
                self._right_release_count = 0

        # 3. Cursor Movement Event
        # Suppress micro-nudge right on the frame a click engages
        click_just_engaged = any(
            ev.event_type in (MouseEventType.LEFT_DOWN, MouseEventType.LEFT_CLICK, MouseEventType.RIGHT_CLICK)
            for ev in events
        )

        if self._config.mouse_tracking_mode == "absolute":
            margin = self._config.mouse_active_margin
            span = max(0.20, 1.0 - 2.0 * margin)
            abs_x = max(0.0, min(1.0, (sx - margin) / span))
            abs_y = max(0.0, min(1.0, (sy - margin) / span))
            if not click_just_engaged:
                events.insert(
                    0,
                    MouseEvent(
                        event_type=MouseEventType.MOVE_ABS,
                        timestamp=now,
                        abs_x=abs_x,
                        abs_y=abs_y,
                    ),
                )
        else:
            # Relative trackpad-style movement
            if self._prev_smooth_pos is not None and not click_just_engaged:
                raw_dx = sx - self._prev_smooth_pos[0]
                raw_dy = sy - self._prev_smooth_pos[1]
                # Tiny deadzone prevents cursor creep while holding hand steady
                if math.hypot(raw_dx, raw_dy) >= 0.0016:
                    aspect = self._config.frame_height / max(1.0, float(self._config.frame_width))
                    gain = self._config.mouse_relative_gain
                    dx_px = raw_dx * gain
                    dy_px = raw_dy * gain * aspect
                    events.insert(
                        0,
                        MouseEvent(
                            event_type=MouseEventType.MOVE_REL,
                            timestamp=now,
                            dx=dx_px,
                            dy=dy_px,
                        ),
                    )

        self._prev_smooth_pos = (sx, sy)

        if self._left_pinched:
            pose_label = "Left Pinch (Drag)" if self._left_down_emitted else "Left Click"
        elif self._right_pinched:
            pose_label = "Right Click"
        else:
            pose_label = "Tracking"

        return MouseSnapshot(
            pose_label=pose_label,
            pointer_norm=(sx, sy),
            palm_size=palm_size,
            left_pinching=self._left_pinched,
            right_pinching=self._right_pinched,
            left_pinch_ratio=left_ratio,
            right_pinch_ratio=right_ratio,
            trail=tuple((x, y) for _, x, y in self._trail),
            events=tuple(events),
        )
