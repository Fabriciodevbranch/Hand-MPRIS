"""Backward-compatible shim for the bundled Air-Mouse gesture tracker.

The canonical implementation now lives in
``hand_mpris.plugins.bundled.air_mouse.tracker``.
"""

from __future__ import annotations

from hand_mpris.plugins.bundled.air_mouse.tracker import (
    AirMouseConfig,
    MouseEvent,
    MouseEventType,
    MouseGestureTracker,
    MouseSnapshot,
    compute_cursor_anchor,
)

__all__ = [
    "AirMouseConfig",
    "MouseEvent",
    "MouseEventType",
    "MouseGestureTracker",
    "MouseSnapshot",
    "compute_cursor_anchor",
]
