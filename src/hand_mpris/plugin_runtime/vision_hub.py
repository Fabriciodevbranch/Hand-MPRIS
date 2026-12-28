"""Low-latency shared vision pipeline hub for Hand-MPRIS core and plugins.

Provides controlled, zero-copy-by-default distribution of immutable
``VisionFrame`` snapshots from the single core ``GestureService`` vision worker
without unbounded queues or letting plugin faults terminate core tracking.
"""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable

from hand_mpris_sdk.contracts import VisionSubscriber
from hand_mpris_sdk.events import Subscription
from hand_mpris_sdk.models import HandLandmarkData, VisionFrame

logger = logging.getLogger(__name__)

_SLOW_SUBSCRIBER_WARN_MS = 12.0


@dataclass
class _VisionSlot:
    owner_id: str
    callback: Callable[[VisionFrame], Any]
    include_raw_frame: bool = False
    error_count: int = 0
    max_errors: int = 5
    disabled_on_fault: bool = False
    last_latency_ms: float = 0.0


def build_vision_frame(
    hand_frame: Any,
    *,
    pose_hint: str = "",
    mirrored: bool = True,
    raw_frame: Any = None,
) -> VisionFrame:
    """Translate a core ``HandFrame`` into an immutable SDK ``VisionFrame``."""
    raw_hands = getattr(hand_frame, "hands", ()) or ()
    if raw_hands:
        hands = tuple(
            HandLandmarkData(
                landmarks=tuple(h.landmarks),
                handedness=str(getattr(h, "handedness", "") or ""),
                confidence=float(getattr(h, "confidence", 0.0) or 0.0),
            )
            for h in raw_hands
            if getattr(h, "landmarks", None)
        )
    elif getattr(hand_frame, "landmarks", None):
        hands = (
            HandLandmarkData(
                landmarks=tuple(hand_frame.landmarks),
                handedness=str(getattr(hand_frame, "handedness", "") or ""),
                confidence=float(getattr(hand_frame, "confidence", 0.0) or 0.0),
            ),
        )
    else:
        hands = ()

    width = 0
    height = 0
    if raw_frame is not None and hasattr(raw_frame, "shape") and len(raw_frame.shape) >= 2:
        height = int(raw_frame.shape[0])
        width = int(raw_frame.shape[1])

    return VisionFrame(
        timestamp=float(getattr(hand_frame, "timestamp", time.monotonic())),
        hands=hands,
        pose_hint=pose_hint,
        mirrored=bool(mirrored),
        frame_width=width,
        frame_height=height,
        raw_frame=None,
    )


class VisionPipelineHub:
    """Dedicated low-latency fan-out hub for high-frequency vision frames."""

    def __init__(
        self,
        on_subscriber_fault: Callable[[str, Exception], None] | None = None,
    ) -> None:
        self._lock = threading.Lock()
        self._slots: list[_VisionSlot] = []
        self._on_subscriber_fault = on_subscriber_fault

    def subscribe(
        self,
        handler: VisionSubscriber | Callable[[VisionFrame], Any],
        *,
        owner_id: str,
        include_raw_frame: bool = False,
        max_errors: int = 5,
    ) -> Subscription:
        """Register a vision frame consumer and return an idempotent ``Subscription``."""
        callback = handler.on_vision_frame if isinstance(handler, VisionSubscriber) else handler
        if not callable(callback):
            raise TypeError("Vision subscriber must be callable or implement VisionSubscriber")

        slot = _VisionSlot(
            owner_id=owner_id,
            callback=callback,
            include_raw_frame=bool(include_raw_frame),
            max_errors=max(1, int(max_errors)),
        )
        with self._lock:
            self._slots.append(slot)

        def _remove() -> None:
            with self._lock:
                try:
                    self._slots.remove(slot)
                except ValueError:
                    pass

        return Subscription(_remove, label=f"vision:{owner_id}")

    def unsubscribe_owner(self, owner_id: str) -> int:
        with self._lock:
            before = len(self._slots)
            self._slots = [s for s in self._slots if s.owner_id != owner_id]
            return before - len(self._slots)

    def publish_frame(
        self,
        frame: VisionFrame,
        *,
        raw_frame: Any = None,
    ) -> None:
        """Deliver ``frame`` to active vision subscribers without blocking core on faults.

        Subscribers that did not request ``include_raw_frame`` receive the
        landmark-only ``VisionFrame`` (``raw_frame=None``) with zero pixel copy.
        """
        with self._lock:
            if not self._slots:
                return
            active_slots = [s for s in self._slots if not s.disabled_on_fault]

        if not active_slots:
            return

        frame_with_raw: VisionFrame | None = None
        for slot in active_slots:
            deliver = frame
            if slot.include_raw_frame and raw_frame is not None:
                if frame_with_raw is None:
                    frame_with_raw = VisionFrame(
                        timestamp=frame.timestamp,
                        hands=frame.hands,
                        pose_hint=frame.pose_hint,
                        mirrored=frame.mirrored,
                        frame_width=frame.frame_width,
                        frame_height=frame.frame_height,
                        raw_frame=raw_frame,
                    )
                deliver = frame_with_raw

            t0 = time.perf_counter()
            try:
                slot.callback(deliver)
                slot.error_count = 0
            except Exception as exc:
                slot.error_count += 1
                logger.exception(
                    "Vision subscriber '%s' raised an error (%d/%d)",
                    slot.owner_id,
                    slot.error_count,
                    slot.max_errors,
                )
                if slot.error_count >= slot.max_errors:
                    slot.disabled_on_fault = True
                    if self._on_subscriber_fault is not None:
                        try:
                            self._on_subscriber_fault(slot.owner_id, exc)
                        except Exception:
                            logger.debug("Fault callback error for '%s'", slot.owner_id)
            finally:
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                slot.last_latency_ms = elapsed_ms
                if elapsed_ms > _SLOW_SUBSCRIBER_WARN_MS:
                    logger.debug(
                        "Vision subscriber '%s' took %.2f ms (budget %.1f ms)",
                        slot.owner_id,
                        elapsed_ms,
                        _SLOW_SUBSCRIBER_WARN_MS,
                    )

    @property
    def subscriber_count(self) -> int:
        with self._lock:
            return len(self._slots)
