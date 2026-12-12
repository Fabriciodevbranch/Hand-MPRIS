"""Pure-Python hand gesture recognition state machine.

Recognizes:
  - OPEN -> CLOSED transition : PAUSE
  - CLOSED -> OPEN transition : PLAY
  - Slide Left (open hand)    : NEXT
  - Slide Right (open hand)   : PREVIOUS
  - Continuous Move Up        : VOLUME_UP (stepwise, open hand)
  - Continuous Move Down      : VOLUME_DOWN (stepwise, open hand)
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass
from enum import Enum
from typing import Sequence

from hand_mpris.config import AppConfig
from hand_mpris.tracker import HandFrame


class HandPose(str, Enum):
    NONE = "None"
    UNKNOWN = "Transition"
    OPEN = "Open"
    CLOSED = "Closed"
    ONE_FINGER = "One Finger"
    TWO_FINGERS = "Two Fingers"


class GestureType(str, Enum):
    PLAY = "play"
    PAUSE = "pause"
    NEXT = "next"
    PREVIOUS = "previous"
    VOLUME_UP = "volume_up"
    VOLUME_DOWN = "volume_down"
    VOICE_START = "voice_start"
    VOICE_STOP = "voice_stop"
    VOICE_CLOSE_TAB = "voice_close_tab"

    @property
    def display_name(self) -> str:
        return {
            GestureType.PLAY: "Closed → Open (Play)",
            GestureType.PAUSE: "Open → Closed (Pause)",
            GestureType.NEXT: "Slide Left (Next Track)",
            GestureType.PREVIOUS: "Slide Right (Previous Track)",
            GestureType.VOLUME_UP: "Move Up (Volume +)",
            GestureType.VOLUME_DOWN: "Move Down (Volume -)",
            GestureType.VOICE_START: "One Finger (Mic Listening…)",
            GestureType.VOICE_STOP: "Finger Closed (Search YouTube)",
            GestureType.VOICE_CLOSE_TAB: "Two Fingers (Close YouTube Tab)",
        }[self]


@dataclass(frozen=True)
class GestureEvent:
    gesture: GestureType
    timestamp: float
    magnitude: float = 1.0


@dataclass(frozen=True)
class GestureSnapshot:
    pose: HandPose
    raw_pose: HandPose
    palm_center: tuple[float, float] | None
    palm_size: float
    trail: tuple[tuple[float, float], ...]
    events: tuple[GestureEvent, ...]


# Finger landmark index tuples: (MCP, PIP, TIP)
_FINGER_INDICES: tuple[tuple[int, int, int], ...] = (
    (5, 6, 8),    # Index
    (9, 10, 12),  # Middle
    (13, 14, 16), # Ring
    (17, 18, 20), # Pinky
)
_PALM_INDICES: tuple[int, ...] = (0, 5, 9, 13, 17)


def _dist2d(a: Sequence[float], b: Sequence[float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def compute_palm_metrics(
    landmarks: Sequence[Sequence[float]],
) -> tuple[tuple[float, float], float]:
    """Return ((cx, cy), palm_size) from 21 hand landmarks."""
    cx = sum(landmarks[i][0] for i in _PALM_INDICES) / len(_PALM_INDICES)
    cy = sum(landmarks[i][1] for i in _PALM_INDICES) / len(_PALM_INDICES)
    palm_size = max(_dist2d(landmarks[0], landmarks[9]), 1e-4)
    return (cx, cy), palm_size


def classify_hand_pose(landmarks: Sequence[Sequence[float]]) -> HandPose:
    """Scale-invariant classification of hand landmarks into OPEN, CLOSED, or UNKNOWN."""
    if len(landmarks) < 21:
        return HandPose.NONE

    wrist = landmarks[0]
    palm_size = max(_dist2d(wrist, landmarks[9]), 1e-4)

    extended = 0
    curled = 0
    for mcp_i, pip_i, tip_i in _FINGER_INDICES:
        mcp = landmarks[mcp_i]
        pip = landmarks[pip_i]
        tip = landmarks[tip_i]

        d_tip_wrist = _dist2d(tip, wrist)
        d_pip_wrist = _dist2d(pip, wrist)
        d_mcp_wrist = _dist2d(mcp, wrist)
        d_tip_mcp_norm = _dist2d(tip, mcp) / palm_size
extraction
        if d_tip_wrist > d_pip_wrist * 1.12 and d_tip_mcp_norm > 0.45:
            extended += 1
        elif (
            d_tip_wrist < d_pip_wrist * 1.02
            or d_tip_mcp_norm < 0.35
            or d_tip_wrist < d_mcp_wrist * 1.15
        ):
            curled += 1

    if extended >= 3 and curled == 0:
        return HandPose.OPEN
    if curled >= 3 and extended == 0:
        return HandPose.CLOSED
    if extended == 1 and curled == 3:
        return HandPose.ONE_FINGER
    if extended == 2 and curled == 2:
        return HandPose.TWO_FINGERS
    return HandPose.UNKNOWN


class GestureRecognizer:
    """Stateful gesture recognizer consuming HandFrame instances."""

    _DROPOUT_RESET_SEC = 0.28
    _VOICE_DROPOUT_STOP_SEC = 1.20
    _VOICE_MAX_DURATION_SEC = 15.0
    _TWO_FINGER_COOLDOWN_SEC = 0.80
    _TRAIL_WINDOW_SEC = 0.35
    _POST_POSE_MOTION_LOCK_SEC = 0.35
    _SWIPE_IDLE_REANCHOR_SEC = 0.65

    def __init__(self, config: AppConfig | None = None) -> None:
        self._config = (config or AppConfig()).clamp()
        self.reset()

    def update_config(self, config: AppConfig) -> None:
        self._config = config.clamp()
        if not self._config.experimental_voice_search:
            self._voice_recording = False
            self._voice_started_at = 0.0

    def reset(self) -> None:
        self._confirmed_pose: HandPose = HandPose.NONE
        self._last_confirmed_time: float = 0.0
        self._candidate_pose: HandPose = HandPose.NONE
        self._candidate_count: int = 0
        self._hand_first_seen: float | None = None
        self._hand_last_seen: float | None = None

        self._history: deque[tuple[float, float, float, float]] = deque(maxlen=28)
        self._swipe_cooldown_until: float = 0.0
        self._motion_lock_until: float = 0.0

        # Experimental voice capture & close-tab state
        self._voice_recording: bool = False
        self._voice_started_at: float = 0.0
        self._two_finger_cooldown_until: float = 0.0

        # Anchor-based trackers for both horizontal slide (Next/Prev) & vertical volume
        self._vol_anchor: tuple[float, float] | None = None
        self._swipe_anchor: tuple[float, float, float] | None = None  # (x, y, ts)
        self._swipe_peak_dx: float = 0.0
        self._swipe_peak_pos: tuple[float, float] | None = None

    def update(self, frame: HandFrame) -> GestureSnapshot:
        """Process a single HandFrame and return pose + any emitted GestureEvents."""
        now = frame.timestamp

        if frame.landmarks is None or len(frame.landmarks) < 21:
            events: list[GestureEvent] = []
            if self._voice_recording:
                if (
                    self._hand_last_seen is not None
                    and (now - self._hand_last_seen) > self._VOICE_DROPOUT_STOP_SEC
                ) or (now - self._voice_started_at) >= self._VOICE_MAX_DURATION_SEC:
                    events.append(GestureEvent(GestureType.VOICE_STOP, now))
                    self.reset()
            elif (
                self._hand_last_seen is not None
                and (now - self._hand_last_seen) > self._DROPOUT_RESET_SEC
            ):
                self.reset()
            return GestureSnapshot(
                pose=self._confirmed_pose,
                raw_pose=HandPose.NONE,
                palm_center=None,
                palm_size=0.0,
                trail=tuple((x, y) for _, x, y, _ in self._history),
                events=tuple(events),
            )

        if self._hand_first_seen is None:
            self._hand_first_seen = now
        self._hand_last_seen = now

        palm_center, palm_size = compute_palm_metrics(frame.landmarks)
        raw_pose = classify_hand_pose(frame.landmarks)
        # Ignore ONE_FINGER and TWO_FINGERS completely when experimental voice search is disabled
        if (
            raw_pose in (HandPose.ONE_FINGER, HandPose.TWO_FINGERS)
            and not self._config.experimental_voice_search
        ):
            raw_pose = HandPose.UNKNOWN

        events = []

        # Safety cap on voice recording duration
        if (
            self._voice_recording
            and (now - self._voice_started_at) >= self._VOICE_MAX_DURATION_SEC
        ):
            self._voice_recording = False
            self._voice_started_at = 0.0
            events.append(GestureEvent(GestureType.VOICE_STOP, now))
            self._lock_motion_after_pose(now)

        # 1. Pose debouncing & Open<->Closed / One-Finger / Two-Finger transitions
        if raw_pose in (
            HandPose.OPEN,
            HandPose.CLOSED,
            HandPose.ONE_FINGER,
            HandPose.TWO_FINGERS,
        ):
            if raw_pose == self._candidate_pose:
                self._candidate_count += 1
            else:
                self._candidate_pose = raw_pose
                self._candidate_count = 1

            if raw_pose == HandPose.TWO_FINGERS:
                required_frames = max(5, self._config.pose_debounce_frames + 1)
            elif raw_pose == HandPose.ONE_FINGER:
                required_frames = max(4, self._config.pose_debounce_frames)
            else:
                required_frames = self._config.pose_debounce_frames

            if self._candidate_count >= required_frames:
                prev_pose = self._confirmed_pose
                continue_confirm = True
                if prev_pose != raw_pose:
                    if (
                        self._config.experimental_voice_search
                        and raw_pose == HandPose.ONE_FINGER
                        and not self._voice_recording
                    ):
                        self._voice_recording = True
                        self._voice_started_at = now
                        events.append(GestureEvent(GestureType.VOICE_START, now))
                        self._lock_motion_after_pose(now)
                    elif self._voice_recording and raw_pose == HandPose.CLOSED:
                        # Closing the raised finger finishes voice capture (does NOT send Pause)
                        self._voice_recording = False
                        self._voice_started_at = 0.0
                        events.append(GestureEvent(GestureType.VOICE_STOP, now))
                        self._lock_motion_after_pose(now)
                    elif (
                        self._config.experimental_voice_search
                        and raw_pose == HandPose.TWO_FINGERS
                        and not self._voice_recording
                    ):
                        if now < self._two_finger_cooldown_until:
                            # Do not consume the TWO_FINGERS transition while cooling down;
                            # allow firing cleanly once cooldown elapses.
                            continue_confirm = False
                        else:
                            self._two_finger_cooldown_until = (
                                now + self._TWO_FINGER_COOLDOWN_SEC
                            )
                            events.append(GestureEvent(GestureType.VOICE_CLOSE_TAB, now))
                            self._lock_motion_after_pose(now)
                            continue_confirm = True
                    elif not self._voice_recording:
                        within_window = (
                            self._last_confirmed_time > 0.0
                            and (now - self._last_confirmed_time)
                            <= self._config.open_close_window_sec
                        )
                        if (
                            prev_pose == HandPose.OPEN
                            and raw_pose == HandPose.CLOSED
                            and within_window
                        ):
                            events.append(GestureEvent(GestureType.PAUSE, now))
                            self._lock_motion_after_pose(now)
                        elif (
                            prev_pose == HandPose.CLOSED
                            and raw_pose == HandPose.OPEN
                            and within_window
                        ):
                            events.append(GestureEvent(GestureType.PLAY, now))
                            self._lock_motion_after_pose(now)

                if continue_confirm:
                    self._confirmed_pose = raw_pose
                    self._last_confirmed_time = now
        else:
            # Neutral/transition pose breaks candidate streak without erasing confirmed pose
            self._candidate_pose = HandPose.UNKNOWN
            self._candidate_count = 0

        # Keep rolling position history for preview trail
        cx, cy = palm_center
        self._history.append((now, cx, cy, palm_size))
        while self._history and (now - self._history[0][0]) > self._TRAIL_WINDOW_SEC:
            self._history.popleft()

        # 2. Directional motion detection (Left/Right slide + Continuous Up/Down volume)
        # Suppressed while recording voice so gestures never conflict.
        hand_age = now - self._hand_first_seen
        pose_allows_motion = (
            not self._voice_recording
            and (
                not self._config.require_open_for_motion
                or (self._confirmed_pose == HandPose.OPEN and raw_pose != HandPose.CLOSED)
            )
        )

        if (
            not events
            and hand_age >= self._config.entry_grace_sec
            and now >= self._motion_lock_until
            and pose_allows_motion
        ):
            swipe_event = self._check_horizontal_slide(now, cx, cy, palm_size)
            if swipe_event is not None:
                events.append(swipe_event)
            else:
                vol_events = self._check_continuous_volume(now, cx, cy, palm_size)
                events.extend(vol_events)
        else:
            # Reset both motion anchors whenever hand is closed or motion is gated
            self._reset_motion_anchors()

        return GestureSnapshot(
            pose=self._confirmed_pose,
            raw_pose=raw_pose,
            palm_center=palm_center,
            palm_size=palm_size,
            trail=tuple((x, y) for _, x, y, _ in self._history),
            events=tuple(events),
        )

    def _reset_motion_anchors(self) -> None:
        self._vol_anchor = None
        self._swipe_anchor = None
        self._swipe_peak_dx = 0.0
        self._swipe_peak_pos = None

    def _lock_motion_after_pose(self, now: float) -> None:
        self._motion_lock_until = max(
            self._motion_lock_until, now + self._POST_POSE_MOTION_LOCK_SEC
        )
        self._history.clear()
        self._reset_motion_anchors()

    def _check_horizontal_slide(
        self, now: float, cx: float, cy: float, palm_size: float
    ) -> GestureEvent | None:
        """Anchor-based horizontal slide detector (same smooth tracking style as volume)."""
        if now < self._swipe_cooldown_until:
            self._swipe_anchor = None
            self._swipe_peak_dx = 0.0
            self._swipe_peak_pos = None
            return None

        if self._swipe_anchor is None:
            self._swipe_anchor = (cx, cy, now)
            self._swipe_peak_dx = 0.0
            self._swipe_peak_pos = (cx, cy)
            return None

        ax, ay, anchor_ts = self._swipe_anchor
        ndx = (cx - ax) / palm_size
        ndy = (cy - ay) / palm_size

        # If hand stayed idle near the anchor for a while, refresh anchor timestamp/position
        if (now - anchor_ts) > self._SWIPE_IDLE_REANCHOR_SEC and abs(ndx) < 0.20:
            self._swipe_anchor = (cx, cy, now)
            self._swipe_peak_dx = 0.0
            self._swipe_peak_pos = (cx, cy)
            return None

        # If user is clearly sliding vertically (volume), re-anchor horizontal tracker
        if abs(ndy) > abs(ndx) * 1.25 and abs(ndy) > 0.25:
            self._swipe_anchor = (cx, cy, now)
            self._swipe_peak_dx = 0.0
            self._swipe_peak_pos = (cx, cy)
            return None

        # Track furthest excursion and re-anchor at turnaround point if user winds up then reverses
        if abs(ndx) >= abs(self._swipe_peak_dx):
            self._swipe_peak_dx = ndx
            self._swipe_peak_pos = (cx, cy)
        elif (
            self._swipe_peak_pos is not None
            and abs(self._swipe_peak_dx - ndx) > 0.14
        ):
            # Reversed direction after a wind-up: anchor at turnaround peak so the new slide counts cleanly
            px, py = self._swipe_peak_pos
            self._swipe_anchor = (px, py, now)
            ax, ay = px, py
            ndx = (cx - ax) / palm_size
            ndy = (cy - ay) / palm_size
            self._swipe_peak_dx = ndx
            self._swipe_peak_pos = (cx, cy)

        threshold = self._config.swipe_threshold_palm_units
        if abs(ndx) >= threshold and abs(ndx) > 1.3 * abs(ndy):
            gesture = GestureType.NEXT if ndx < 0 else GestureType.PREVIOUS
            self._swipe_cooldown_until = now + self._config.swipe_cooldown_sec
            self._history.clear()
            self._reset_motion_anchors()
            return GestureEvent(gesture=gesture, timestamp=now, magnitude=abs(ndx))

        return None

    def _check_continuous_volume(
        self, now: float, cx: float, cy: float, palm_size: float
    ) -> list[GestureEvent]:
        if self._vol_anchor is None:
            self._vol_anchor = (cx, cy)
            return []

        ax, ay = self._vol_anchor
        ndx = (cx - ax) / palm_size
        ndy = (cy - ay) / palm_size

        # If user is clearly moving horizontally, re-anchor so diagonal drift doesn't accumulate
        if abs(ndx) > abs(ndy) * 1.25 and abs(ndx) > 0.25:
            self._vol_anchor = (cx, cy)
            return []

        step_dist = self._config.volume_step_palm_units
        if abs(ndy) >= step_dist and abs(ndy) > 1.4 * abs(ndx):
            # In normalized image coords: y decreases going UP, increases going DOWN
            if ndy < 0:
                gesture = GestureType.VOLUME_UP
            else:
                # Guard against dropping hand out of bottom edge of frame
                if cy >= self._config.bottom_edge_guard:
                    self._vol_anchor = (cx, cy)
                    return []
                gesture = GestureType.VOLUME_DOWN

            steps = min(2, max(1, int(abs(ndy) / step_dist)))
            self._vol_anchor = (cx, cy)
            # Reset horizontal anchor + short lock while actively sliding volume vertically
            self._swipe_anchor = None
            self._swipe_peak_dx = 0.0
            self._swipe_peak_pos = None
            self._swipe_cooldown_until = max(self._swipe_cooldown_until, now + 0.22)
            return [
                GestureEvent(gesture=gesture, timestamp=now, magnitude=abs(ndy))
                for _ in range(steps)
            ]

        return []
