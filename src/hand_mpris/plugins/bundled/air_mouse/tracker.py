"""Pure-Python dual-hand gesture tracker for the bundled Air-Mouse plugin.

Uses only ``hand_mpris_sdk`` and Python standard library modules.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass
from enum import Enum
from typing import Any, Sequence

from hand_mpris_sdk import HandLandmarkData, VisionFrame, compute_palm_metrics, dist2d


class MouseEventType(str, Enum):
    MOVE_REL = "move_rel"
    MOVE_ABS = "move_abs"
    LEFT_DOWN = "left_down"
    LEFT_UP = "left_up"
    LEFT_CLICK = "left_click"
    RIGHT_CLICK = "right_click"
    SCROLL = "scroll"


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
    scroll_mode: bool = False
    secondary_pinching: bool = False
    primary_landmarks: tuple[tuple[float, float, float], ...] | None = None
    secondary_landmarks: tuple[tuple[float, float, float], ...] | None = None


@dataclass
class AirMouseConfig:
    """Configuration for the bundled Air-Mouse plugin."""

    mouse_primary_hand: str = "right"
    mouse_tracking_mode: str = "relative"
    mouse_sensitivity: float = 0.55
    mouse_smoothing: float = 0.55
    mouse_pinch_sensitivity: float = 0.55
    mouse_active_margin: float = 0.15
    mouse_drag_enabled: bool = True
    frame_width: int = 640
    frame_height: int = 480

    def clamp(self) -> "AirMouseConfig":
        hand = str(self.mouse_primary_hand or "right").strip().lower()
        self.mouse_primary_hand = hand if hand in ("right", "left") else "right"
        if self.mouse_tracking_mode not in ("relative", "absolute"):
            self.mouse_tracking_mode = "relative"
        self.mouse_sensitivity = max(0.1, min(1.0, float(self.mouse_sensitivity)))
        self.mouse_smoothing = max(0.0, min(1.0, float(self.mouse_smoothing)))
        self.mouse_pinch_sensitivity = max(0.1, min(1.0, float(self.mouse_pinch_sensitivity)))
        self.mouse_active_margin = max(0.05, min(0.30, float(self.mouse_active_margin)))
        self.mouse_drag_enabled = bool(self.mouse_drag_enabled)
        self.frame_width = max(320, min(1920, int(self.frame_width)))
        self.frame_height = max(240, min(1080, int(self.frame_height)))
        return self

    @property
    def mouse_pinch_threshold_palm_units(self) -> float:
        return 0.24 + ((self.mouse_pinch_sensitivity - 0.1) / 0.9) * 0.24

    @property
    def mouse_relative_gain(self) -> float:
        return 800.0 + ((self.mouse_sensitivity - 0.1) / 0.9) * 2800.0


def _coerce_mouse_config(config: Any) -> AirMouseConfig:
    if config is None:
        return AirMouseConfig().clamp()
    if isinstance(config, AirMouseConfig):
        return config.clamp()
    return AirMouseConfig(
        mouse_primary_hand=str(getattr(config, "mouse_primary_hand", "right")),
        mouse_tracking_mode=str(getattr(config, "mouse_tracking_mode", "relative")),
        mouse_sensitivity=float(getattr(config, "mouse_sensitivity", 0.55)),
        mouse_smoothing=float(getattr(config, "mouse_smoothing", 0.55)),
        mouse_pinch_sensitivity=float(getattr(config, "mouse_pinch_sensitivity", 0.55)),
        mouse_active_margin=float(getattr(config, "mouse_active_margin", 0.15)),
        mouse_drag_enabled=bool(getattr(config, "mouse_drag_enabled", True)),
        frame_width=int(getattr(config, "frame_width", 640)),
        frame_height=int(getattr(config, "frame_height", 480)),
    ).clamp()


def compute_cursor_anchor(landmarks: Sequence[Sequence[float]]) -> tuple[float, float]:
    """Compute a pinch-stable cursor anchor near the upper palm / index knuckle."""
    lm0 = landmarks[0]  # Wrist
    lm5 = landmarks[5]  # Index MCP
    lm9 = landmarks[9]  # Middle MCP
    ax = 0.45 * lm5[0] + 0.35 * lm9[0] + 0.20 * lm0[0]
    ay = 0.45 * lm5[1] + 0.35 * lm9[1] + 0.20 * lm0[1]
    return (ax, ay)


class MouseGestureTracker:
    """Stateful dual-hand-aware mouse gesture recognizer with secondary-pinch scroll."""

    _DROPOUT_RESET_SEC = 0.18
    _PINCH_DEBOUNCE_FRAMES = 2
    _HYSTERESIS_RELEASE_MULT = 1.38
    _LEFT_TAP_COOLDOWN_SEC = 0.28
    _RIGHT_CLICK_COOLDOWN_SEC = 0.48
    _TRAIL_WINDOW_SEC = 0.30

    def __init__(self, config: Any = None) -> None:
        self._config = _coerce_mouse_config(config)
        self.reset()

    def update_config(self, config: Any) -> None:
        prev_mode = self._config.mouse_tracking_mode
        prev_hand = self._config.mouse_primary_hand
        self._config = _coerce_mouse_config(config)
        if (
            self._config.mouse_tracking_mode != prev_mode
            or self._config.mouse_primary_hand != prev_hand
        ):
            self._prev_smooth_pos = None

    def reset(self) -> None:
        self._hand_last_seen: float | None = None
        self._sec_last_seen: float | None = None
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

        self._secondary_pinched: bool = False
        self._sec_engage_count: int = 0
        self._sec_release_count: int = 0

    def _extract_hands(self, frame: Any) -> list[HandLandmarkData]:
        if isinstance(frame, VisionFrame):
            return [h for h in frame.hands if len(h.landmarks) >= 21]
        raw_hands = getattr(frame, "hands", ()) or ()
        if raw_hands:
            return [
                HandLandmarkData(
                    landmarks=tuple(h.landmarks),
                    handedness=str(getattr(h, "handedness", "") or ""),
                    confidence=float(getattr(h, "confidence", 0.0) or 0.0),
                )
                for h in raw_hands
                if getattr(h, "landmarks", None) and len(h.landmarks) >= 21
            ]
        lm = getattr(frame, "landmarks", None)
        if lm is not None and len(lm) >= 21:
            return [
                HandLandmarkData(
                    landmarks=tuple(lm),
                    handedness=str(getattr(frame, "handedness", "") or ""),
                    confidence=float(getattr(frame, "confidence", 0.0) or 0.0),
                )
            ]
        return []

    def _select_primary_and_secondary(
        self, hands: Sequence[HandLandmarkData]
    ) -> tuple[HandLandmarkData | None, HandLandmarkData | None]:
        if not hands:
            return None, None

        primary_target = self._config.mouse_primary_hand
        secondary_target = "left" if primary_target == "right" else "right"

        if len(hands) == 1:
            only = hands[0]
            side = (only.handedness or "").strip().lower()
            if not side or side == primary_target:
                return only, None
            if side == secondary_target:
                return None, only
            return only, None

        primary_match: HandLandmarkData | None = None
        secondary_match: HandLandmarkData | None = None
        for h in hands[:2]:
            side = (h.handedness or "").strip().lower()
            if side == primary_target and primary_match is None:
                primary_match = h
            elif side == secondary_target and secondary_match is None:
                secondary_match = h

        if primary_match is not None and secondary_match is not None:
            return primary_match, secondary_match

        h0, h1 = hands[0], hands[1]
        a0 = compute_cursor_anchor(h0.landmarks)
        a1 = compute_cursor_anchor(h1.landmarks)
        if self._smooth_pos is not None:
            d0 = math.hypot(a0[0] - self._smooth_pos[0], a0[1] - self._smooth_pos[1])
            d1 = math.hypot(a1[0] - self._smooth_pos[0], a1[1] - self._smooth_pos[1])
            return (h0, h1) if d0 <= d1 else (h1, h0)

        if primary_target == "right":
            return (h0, h1) if a0[0] >= a1[0] else (h1, h0)
        return (h0, h1) if a0[0] <= a1[0] else (h1, h0)

    def _update_secondary_pinch(
        self,
        secondary: HandLandmarkData | None,
        now: float,
        engage_thresh: float,
        release_thresh: float,
    ) -> bool:
        if secondary is None:
            if (
                self._sec_last_seen is not None
                and (now - self._sec_last_seen) > self._DROPOUT_RESET_SEC
            ):
                self._secondary_pinched = False
                self._sec_engage_count = 0
                self._sec_release_count = 0
                self._sec_last_seen = None
            return self._secondary_pinched

        self._sec_last_seen = now
        _, sec_palm = compute_palm_metrics(secondary.landmarks)
        sec_ratio = dist2d(secondary.landmarks[4], secondary.landmarks[8]) / sec_palm

        if not self._secondary_pinched:
            if sec_ratio <= engage_thresh:
                self._sec_engage_count += 1
                if self._sec_engage_count >= self._PINCH_DEBOUNCE_FRAMES:
                    self._secondary_pinched = True
                    self._sec_engage_count = 0
                    self._sec_release_count = 0
            else:
                self._sec_engage_count = 0
        else:
            if sec_ratio >= release_thresh:
                self._sec_release_count += 1
                if self._sec_release_count >= self._PINCH_DEBOUNCE_FRAMES:
                    self._secondary_pinched = False
                    self._sec_release_count = 0
            else:
                self._sec_release_count = 0

        return self._secondary_pinched

    def update(self, frame: Any) -> MouseSnapshot:
        """Process one VisionFrame (or HandFrame) and return cursor, click, or 2D scroll events."""
        now = float(frame.timestamp)
        events: list[MouseEvent] = []

        engage_thresh = self._config.mouse_pinch_threshold_palm_units
        release_thresh = engage_thresh * self._HYSTERESIS_RELEASE_MULT

        hands = self._extract_hands(frame)
        primary, secondary = self._select_primary_and_secondary(hands)

        was_scroll_mode = self._secondary_pinched
        scroll_mode = self._update_secondary_pinch(secondary, now, engage_thresh, release_thresh)

        if scroll_mode != was_scroll_mode:
            self._prev_smooth_pos = None
            if scroll_mode:
                if self._left_down_emitted:
                    self._left_down_emitted = False
                    events.append(MouseEvent(MouseEventType.LEFT_UP, now))
                self._left_pinched = False
                self._right_pinched = False
                self._left_engage_count = 0
                self._left_release_count = 0
                self._right_engage_count = 0
                self._right_release_count = 0

        if primary is None:
            if (
                self._hand_last_seen is not None
                and (now - self._hand_last_seen) > self._DROPOUT_RESET_SEC
            ):
                if self._left_down_emitted:
                    events.append(MouseEvent(MouseEventType.LEFT_UP, now))
                saved_sec_pinch = self._secondary_pinched
                saved_sec_seen = self._sec_last_seen
                self.reset()
                self._secondary_pinched = saved_sec_pinch
                self._sec_last_seen = saved_sec_seen
            return MouseSnapshot(
                pose_label="Scroll Ready" if scroll_mode else "Idle",
                pointer_norm=None,
                palm_size=0.0,
                left_pinching=self._left_pinched,
                right_pinching=self._right_pinched,
                left_pinch_ratio=9.9,
                right_pinch_ratio=9.9,
                trail=tuple((x, y) for _, x, y in self._trail),
                events=tuple(events),
                scroll_mode=scroll_mode,
                secondary_pinching=scroll_mode,
                primary_landmarks=None,
                secondary_landmarks=secondary.landmarks if secondary else None,
            )

        self._hand_last_seen = now
        _, palm_size = compute_palm_metrics(primary.landmarks)
        raw_x, raw_y = compute_cursor_anchor(primary.landmarks)

        if self._smooth_pos is None:
            sx, sy = raw_x, raw_y
        else:
            prev_x, prev_y = self._smooth_pos
            speed = math.hypot(raw_x - prev_x, raw_y - prev_y)
            base_alpha = 0.85 - self._config.mouse_smoothing * 0.71
            vel_boost = min(0.55, speed * 9.0)
            alpha = max(0.10, min(0.95, base_alpha + vel_boost))
            sx = prev_x + alpha * (raw_x - prev_x)
            sy = prev_y + alpha * (raw_y - prev_y)

        self._smooth_pos = (sx, sy)
        self._trail.append((now, sx, sy))
        while self._trail and (now - self._trail[0][0]) > self._TRAIL_WINDOW_SEC:
            self._trail.popleft()

        if scroll_mode:
            if self._prev_smooth_pos is not None:
                raw_dx = sx - self._prev_smooth_pos[0]
                raw_dy = sy - self._prev_smooth_pos[1]
                if math.hypot(raw_dx, raw_dy) >= 0.0020:
                    scroll_gain = 12.0 + ((self._config.mouse_sensitivity - 0.1) / 0.9) * 28.0
                    scroll_x = raw_dx * scroll_gain
                    scroll_y = -raw_dy * scroll_gain
                    events.append(
                        MouseEvent(
                            event_type=MouseEventType.SCROLL,
                            timestamp=now,
                            dx=scroll_x,
                            dy=scroll_y,
                        )
                    )
            self._prev_smooth_pos = (sx, sy)
            return MouseSnapshot(
                pose_label="Scroll (X / Y)",
                pointer_norm=(sx, sy),
                palm_size=palm_size,
                left_pinching=False,
                right_pinching=False,
                left_pinch_ratio=9.9,
                right_pinch_ratio=9.9,
                trail=tuple((x, y) for _, x, y in self._trail),
                events=tuple(events),
                scroll_mode=True,
                secondary_pinching=True,
                primary_landmarks=primary.landmarks,
                secondary_landmarks=secondary.landmarks if secondary else None,
            )

        thumb_tip = primary.landmarks[4]
        index_tip = primary.landmarks[8]
        middle_tip = primary.landmarks[12]

        left_ratio = dist2d(thumb_tip, index_tip) / palm_size
        right_ratio = dist2d(thumb_tip, middle_tip) / palm_size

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

        click_just_engaged = any(
            ev.event_type
            in (MouseEventType.LEFT_DOWN, MouseEventType.LEFT_CLICK, MouseEventType.RIGHT_CLICK)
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
            if self._prev_smooth_pos is not None and not click_just_engaged:
                raw_dx = sx - self._prev_smooth_pos[0]
                raw_dy = sy - self._prev_smooth_pos[1]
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
            scroll_mode=False,
            secondary_pinching=False,
            primary_landmarks=primary.landmarks,
            secondary_landmarks=secondary.landmarks if secondary else None,
        )
