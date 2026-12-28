"""Backward-compatible shim for the bundled Air-Mouse OS input controller.

The canonical implementation now lives in
``hand_mpris.plugins.bundled.air_mouse.controller``.
"""

from __future__ import annotations

from hand_mpris.plugins.bundled.air_mouse.controller import (
    MouseInputController,
    _ABS_MAX,
    _INPUT_MOUSE,
    _MOUSEEVENTF_ABSOLUTE,
    _MOUSEEVENTF_HWHEEL,
    _MOUSEEVENTF_LEFTDOWN,
    _MOUSEEVENTF_LEFTUP,
    _MOUSEEVENTF_MOVE,
    _MOUSEEVENTF_RIGHTDOWN,
    _MOUSEEVENTF_RIGHTUP,
    _MOUSEEVENTF_VIRTUALDESK,
    _MOUSEEVENTF_WHEEL,
    _WHEEL_DELTA,
    _win32_send_mouse_input,
    probe_mouse_backend,
)

__all__ = [
    "MouseInputController",
    "probe_mouse_backend",
    "_ABS_MAX",
    "_INPUT_MOUSE",
    "_MOUSEEVENTF_ABSOLUTE",
    "_MOUSEEVENTF_HWHEEL",
    "_MOUSEEVENTF_LEFTDOWN",
    "_MOUSEEVENTF_LEFTUP",
    "_MOUSEEVENTF_MOVE",
    "_MOUSEEVENTF_RIGHTDOWN",
    "_MOUSEEVENTF_RIGHTUP",
    "_MOUSEEVENTF_VIRTUALDESK",
    "_MOUSEEVENTF_WHEEL",
    "_WHEEL_DELTA",
    "_win32_send_mouse_input",
]
