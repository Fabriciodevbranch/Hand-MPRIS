"""Pure-Python 1-finger voice capture & 2-finger tab-close trigger FSM.

Consumes immutable ``VisionFrame`` from ``hand_mpris_sdk`` without touching
core ``GestureRecognizer`` internals.
"""

from __future__ import annotations

from enum import Enum

from hand_mpris_sdk import (
    BasicHandPose,
    VisionFrame,
    classify_basic_hand_pose,
    compute_palm_metrics,
    dist2d,
)


class VoiceTriggerEvent(str, Enum):
    VOICE_START = "voice_start"
    VOICE_STOP = "voice_stop"
    CLOSE_TAB = "voice_close_tab"


class VoiceGestureTrigger:
    """Detects 1-finger upright listen, finger-close finish, and 2-finger close-tab."""

    _VOICE_DROPOUT_STOP_SEC = 1.20
    _VOICE_MAX_DURATION_SEC = 15.0
    _TWO_FINGER_COOLDOWN_SEC = 0.80

    def __init__(
        self,
        *,
        pose_debounce_frames: int = 3,
        circular_volume_active: bool = False,
    ) -> None:
        self._pose_debounce_frames = max(2, min(6, int(pose_debounce_frames)))
        self._circular_volume_active = bool(circular_volume_active)
        self.reset()

    def update_options(
        self,
        *,
        pose_debounce_frames: int | None = None,
        circular_volume_active: bool | None = None,
    ) -> None:
        if pose_debounce_frames is not None:
            self._pose_debounce_frames = max(2, min(6, int(pose_debounce_frames)))
        if circular_volume_active is not None:
            self._circular_volume_active = bool(circular_volume_active)

    def reset(self) -> None:
        self._confirmed_pose: BasicHandPose = BasicHandPose.NONE
        self._candidate_pose: BasicHandPose = BasicHandPose.NONE
        self._candidate_count: int = 0
        self._hand_last_seen: float | None = None
        self._recording: bool = False
        self._started_at: float = 0.0
        self._two_finger_cooldown_until: float = 0.0
        self._one_finger_still_anchor: tuple[float, float] | None = None

    @property
    def is_recording(self) -> bool:
        return self._recording

    def update(self, frame: VisionFrame) -> tuple[VoiceTriggerEvent, ...]:
        now = float(frame.timestamp)
        primary = frame.primary_hand
        events: list[VoiceTriggerEvent] = []

        if primary is None or len(primary.landmarks) < 21:
            if self._recording:
                if (
                    self._hand_last_seen is not None
                    and (now - self._hand_last_seen) > self._VOICE_DROPOUT_STOP_SEC
                ) or (now - self._started_at) >= self._VOICE_MAX_DURATION_SEC:
                    events.append(VoiceTriggerEvent.VOICE_STOP)
                    self.reset()
            elif (
                self._hand_last_seen is not None
                and (now - self._hand_last_seen) > 0.28
            ):
                self.reset()
            return tuple(events)

        self._hand_last_seen = now
        _, palm_size = compute_palm_metrics(primary.landmarks)
        raw_pose = classify_basic_hand_pose(
            primary.landmarks, detect_index_point=self._circular_volume_active
        )

        if self._recording and (now - self._started_at) >= self._VOICE_MAX_DURATION_SEC:
            self._recording = False
            self._started_at = 0.0
            events.append(VoiceTriggerEvent.VOICE_STOP)

        index_tip = (primary.landmarks[8][0], primary.landmarks[8][1])
        one_finger_moving = False
        if (
            self._circular_volume_active
            and raw_pose == BasicHandPose.ONE_FINGER
            and not self._recording
        ):
            if self._one_finger_still_anchor is None:
                self._one_finger_still_anchor = index_tip
            elif dist2d(index_tip, self._one_finger_still_anchor) / palm_size > 0.22:
                one_finger_moving = True
        else:
            self._one_finger_still_anchor = None

        if raw_pose in (
            BasicHandPose.OPEN,
            BasicHandPose.CLOSED,
            BasicHandPose.ONE_FINGER,
            BasicHandPose.TWO_FINGERS,
            BasicHandPose.INDEX_POINT,
        ):
            if raw_pose == self._candidate_pose:
                self._candidate_count += 1
            else:
                self._candidate_pose = raw_pose
                self._candidate_count = 1

            if raw_pose == BasicHandPose.TWO_FINGERS:
                required = max(5, self._pose_debounce_frames + 1)
            elif raw_pose == BasicHandPose.ONE_FINGER:
                base_req = max(4, self._pose_debounce_frames)
                required = base_req + 2 if self._circular_volume_active else base_req
            else:
                required = self._pose_debounce_frames

            if self._candidate_count >= required:
                prev = self._confirmed_pose
                confirm = True
                if prev != raw_pose:
                    if raw_pose == BasicHandPose.ONE_FINGER and not self._recording:
                        if one_finger_moving:
                            confirm = False
                        else:
                            self._recording = True
                            self._started_at = now
                            events.append(VoiceTriggerEvent.VOICE_START)
                    elif self._recording and raw_pose == BasicHandPose.CLOSED:
                        self._recording = False
                        self._started_at = 0.0
                        events.append(VoiceTriggerEvent.VOICE_STOP)
                    elif raw_pose == BasicHandPose.TWO_FINGERS and not self._recording:
                        if now < self._two_finger_cooldown_until:
                            confirm = False
                        else:
                            self._two_finger_cooldown_until = now + self._TWO_FINGER_COOLDOWN_SEC
                            events.append(VoiceTriggerEvent.CLOSE_TAB)
                if confirm:
                    self._confirmed_pose = raw_pose
        else:
            self._candidate_pose = BasicHandPose.UNKNOWN
            self._candidate_count = 0

        return tuple(events)
