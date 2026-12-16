"""OS-level virtual mouse input backend for experimental Mouse Control Mode.

Linux:
  - Primary backend: Linux kernel virtual input via ``evdev.UInput`` (native on
    Wayland GNOME/KDE/Sway and X11 without desktop permission popups).
  - Fallback backend: ``xdotool`` on X11 sessions when ``/dev/uinput`` is not writable.

Windows:
  - Native Win32 ``user32.SendInput`` via ``ctypes`` (zero extra packages,
    supports both Relative and Absolute multi-monitor coordinates).
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import threading

from hand_mpris.mouse_gestures import MouseEvent, MouseEventType
from hand_mpris.platform_info import is_windows

logger = logging.getLogger(__name__)

_ABS_MAX = 65535

# Win32 SendInput constants
_INPUT_MOUSE = 0
_MOUSEEVENTF_MOVE = 0x0001
_MOUSEEVENTF_LEFTDOWN = 0x0002
_MOUSEEVENTF_LEFTUP = 0x0004
_MOUSEEVENTF_RIGHTDOWN = 0x0008
_MOUSEEVENTF_RIGHTUP = 0x0010
_MOUSEEVENTF_WHEEL = 0x0800
_MOUSEEVENTF_HWHEEL = 0x1000
_MOUSEEVENTF_VIRTUALDESK = 0x4000
_MOUSEEVENTF_ABSOLUTE = 0x8000
_WHEEL_DELTA = 120


def _win32_send_mouse_input(dx: int, dy: int, flags: int, mouse_data: int = 0) -> bool:
    """Emit a single Win32 MOUSEINPUT event via user32.SendInput."""
    try:
        import ctypes
        from ctypes import wintypes

        class _MOUSEINPUT(ctypes.Structure):
            _fields_ = [
                ("dx", wintypes.LONG),
                ("dy", wintypes.LONG),
                ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_size_t),
            ]

        class _INPUT(ctypes.Structure):
            _fields_ = [
                ("type", wintypes.DWORD),
                ("mi", _MOUSEINPUT),
            ]

        inp = _INPUT(
            type=_INPUT_MOUSE,
            mi=_MOUSEINPUT(
                dx=dx,
                dy=dy,
                mouseData=int(mouse_data) & 0xFFFFFFFF,
                dwFlags=flags,
                time=0,
                dwExtraInfo=0,
            ),
        )
        sent = ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))
        return bool(sent == 1)
    except Exception as exc:
        logger.debug("Win32 SendInput failed: %s", exc)
        return False


def probe_mouse_backend() -> tuple[bool, str]:
    """Check whether a usable virtual mouse backend is available without opening a device."""
    if is_windows():
        return True, "Win32 SendInput Ready"

    try:
        import evdev  # noqa: F401

        if os.path.exists("/dev/uinput") and os.access("/dev/uinput", os.R_OK | os.W_OK):
            return True, "uinput Virtual Mouse Ready"
    except ImportError:
        pass

    session = os.environ.get("XDG_SESSION_TYPE", "").lower()
    if session == "x11" and shutil.which("xdotool"):
        return True, "xdotool (X11) Ready"

    if not os.path.exists("/dev/uinput"):
        return False, "/dev/uinput not found (load uinput kernel module)"
    return False, "No write access to /dev/uinput (add user to input group or grant ACL)"


class MouseInputController:
    """Dispatches MouseEvent instances to the OS pointer via uinput, xdotool, or Win32."""

    def __init__(self, win32_sender=_win32_send_mouse_input) -> None:
        self._lock = threading.Lock()
        self._uinput = None
        self._win32_sender = win32_sender
        self._backend: str = ""  # "uinput" | "xdotool" | "win32" | ""
        self._tracking_mode: str = "relative"
        self._rem_dx: float = 0.0
        self._rem_dy: float = 0.0
        self._rem_scroll_x: float = 0.0
        self._rem_scroll_y: float = 0.0
        self._left_is_down: bool = False
        self._last_error: str = ""
        self._screen_size: tuple[int, int] = (1920, 1080)

    @property
    def is_ready(self) -> bool:
        with self._lock:
            return bool(self._backend)

    @property
    def backend_label(self) -> str:
        with self._lock:
            if self._backend == "uinput":
                mode_str = "Absolute" if self._tracking_mode == "absolute" else "Relative"
                return f"uinput ({mode_str})"
            if self._backend == "win32":
                mode_str = "Absolute" if self._tracking_mode == "absolute" else "Relative"
                return f"Win32 SendInput ({mode_str})"
            if self._backend == "xdotool":
                return "xdotool (X11)"
            return self._last_error or "Unavailable"

    def ensure_open(self, tracking_mode: str = "relative") -> bool:
        """Open (or reopen if tracking_mode changed) the virtual mouse device."""
        mode = "absolute" if tracking_mode == "absolute" else "relative"
        with self._lock:
            if self._backend == "uinput" and self._tracking_mode == mode and self._uinput is not None:
                return True
            if self._backend in ("xdotool", "win32") and self._tracking_mode == mode:
                return True

        self.close()

        with self._lock:
            self._tracking_mode = mode
            self._rem_dx = 0.0
            self._rem_dy = 0.0
            self._rem_scroll_x = 0.0
            self._rem_scroll_y = 0.0
            self._last_error = ""

            # 0. Windows native Win32 SendInput
            if is_windows():
                self._backend = "win32"
                logger.info("Opened virtual mouse via Win32 SendInput (%s mode)", mode)
                return True

            # 1. Try evdev.UInput (native Wayland + X11)
            try:
                from evdev import AbsInfo, UInput
                from evdev import ecodes as e

                if mode == "absolute":
                    caps = {
                        e.EV_KEY: [e.BTN_LEFT, e.BTN_RIGHT],
                        e.EV_REL: [e.REL_WHEEL, e.REL_HWHEEL],
                        e.EV_ABS: [
                            (e.ABS_X, AbsInfo(value=0, min=0, max=_ABS_MAX, fuzz=0, flat=0, resolution=0)),
                            (e.ABS_Y, AbsInfo(value=0, min=0, max=_ABS_MAX, fuzz=0, flat=0, resolution=0)),
                        ],
                    }
                    self._uinput = UInput(
                        caps,
                        name="Hand-MPRIS-Virtual-Pointer",
                        input_props=[e.INPUT_PROP_DIRECT],
                    )
                else:
                    caps = {
                        e.EV_KEY: [e.BTN_LEFT, e.BTN_RIGHT],
                        e.EV_REL: [e.REL_X, e.REL_Y, e.REL_WHEEL, e.REL_HWHEEL],
                    }
                    self._uinput = UInput(
                        caps,
                        name="Hand-MPRIS-Virtual-Mouse",
                    )
                self._backend = "uinput"
                logger.info("Opened virtual mouse via evdev.UInput (%s mode)", mode)
                return True
            except Exception as exc:
                self._last_error = f"uinput error: {exc}"
                logger.warning("evdev.UInput unavailable: %s", exc)

            # 2. Fallback to xdotool on X11
            session = os.environ.get("XDG_SESSION_TYPE", "").lower()
            if session == "x11" and shutil.which("xdotool"):
                self._backend = "xdotool"
                self._last_error = ""
                self._screen_size = self._detect_x11_screen_size()
                logger.info("Using xdotool fallback for Mouse Control Mode")
                return True

            self._backend = ""
            return False

    def close(self) -> None:
        """Release any held virtual mouse buttons and close the input device."""
        with self._lock:
            if self._left_is_down:
                self._release_left_locked()
            if self._uinput is not None:
                try:
                    self._uinput.close()
                except Exception:
                    pass
                self._uinput = None
            self._backend = ""
            self._rem_dx = 0.0
            self._rem_dy = 0.0
            self._rem_scroll_x = 0.0
            self._rem_scroll_y = 0.0

    def dispatch(self, event: MouseEvent) -> tuple[bool, str]:
        """Apply a single MouseEvent to the OS pointer.

        Returns ``(emitted_action_feedback, description)`` where
        ``emitted_action_feedback`` is True for notable click actions (so the UI
        doesn't spam "Last Action" on every pixel move).
        """
        with self._lock:
            if not self._backend:
                return False, self._last_error or "Virtual mouse unavailable"
            if self._backend == "uinput":
                return self._dispatch_uinput_locked(event)
            if self._backend == "win32":
                return self._dispatch_win32_locked(event)
            if self._backend == "xdotool":
                return self._dispatch_xdotool_locked(event)
            return False, "No mouse backend"

    def _release_left_locked(self) -> None:
        if not self._left_is_down:
            return
        self._left_is_down = False
        if self._backend == "uinput" and self._uinput is not None:
            try:
                from evdev import ecodes as e

                self._uinput.write(e.EV_KEY, e.BTN_LEFT, 0)
                self._uinput.syn()
            except Exception:
                pass
        elif self._backend == "win32":
            self._win32_sender(0, 0, _MOUSEEVENTF_LEFTUP)
        elif self._backend == "xdotool":
            try:
                subprocess.run(["xdotool", "mouseup", "1"], check=False, timeout=1.0)
            except Exception:
                pass

    def _dispatch_win32_locked(self, event: MouseEvent) -> tuple[bool, str]:
        et = event.event_type
        if et == MouseEventType.MOVE_REL:
            self._rem_dx += event.dx
            self._rem_dy += event.dy
            ix = int(round(self._rem_dx))
            iy = int(round(self._rem_dy))
            if ix != 0 or iy != 0:
                self._rem_dx -= ix
                self._rem_dy -= iy
                self._win32_sender(ix, iy, _MOUSEEVENTF_MOVE)
            return False, ""

        if et == MouseEventType.MOVE_ABS:
            ax = max(0, min(_ABS_MAX, int(round(event.abs_x * _ABS_MAX))))
            ay = max(0, min(_ABS_MAX, int(round(event.abs_y * _ABS_MAX))))
            self._win32_sender(
                ax, ay, _MOUSEEVENTF_MOVE | _MOUSEEVENTF_ABSOLUTE | _MOUSEEVENTF_VIRTUALDESK
            )
            return False, ""

        if et == MouseEventType.LEFT_DOWN:
            self._left_is_down = True
            self._win32_sender(0, 0, _MOUSEEVENTF_LEFTDOWN)
            return True, "Left Click / Hold"

        if et == MouseEventType.LEFT_UP:
            self._left_is_down = False
            self._win32_sender(0, 0, _MOUSEEVENTF_LEFTUP)
            return True, "Left Release"

        if et == MouseEventType.LEFT_CLICK:
            self._win32_sender(0, 0, _MOUSEEVENTF_LEFTDOWN)
            self._win32_sender(0, 0, _MOUSEEVENTF_LEFTUP)
            return True, "Left Click"

        if et == MouseEventType.RIGHT_CLICK:
            self._win32_sender(0, 0, _MOUSEEVENTF_RIGHTDOWN)
            self._win32_sender(0, 0, _MOUSEEVENTF_RIGHTUP)
            return True, "Right Click"

        if et == MouseEventType.SCROLL:
            self._rem_scroll_x += event.dx
            self._rem_scroll_y += event.dy
            sx = int(round(self._rem_scroll_x))
            sy = int(round(self._rem_scroll_y))
            if sx != 0 or sy != 0:
                self._rem_scroll_x -= sx
                self._rem_scroll_y -= sy
                if sy != 0:
                    self._send_win32_wheel(_MOUSEEVENTF_WHEEL, sy * _WHEEL_DELTA)
                if sx != 0:
                    self._send_win32_wheel(_MOUSEEVENTF_HWHEEL, sx * _WHEEL_DELTA)
            return False, ""

        return False, ""

    def _send_win32_wheel(self, flag: int, delta: int) -> None:
        try:
            self._win32_sender(0, 0, flag, int(delta) & 0xFFFFFFFF)
        except TypeError:
            self._win32_sender(0, int(delta), flag)

    def _dispatch_uinput_locked(self, event: MouseEvent) -> tuple[bool, str]:
        from evdev import ecodes as e

        ui = self._uinput
        if ui is None:
            return False, "uinput closed"

        et = event.event_type
        if et == MouseEventType.MOVE_REL:
            self._rem_dx += event.dx
            self._rem_dy += event.dy
            ix = int(round(self._rem_dx))
            iy = int(round(self._rem_dy))
            if ix != 0 or iy != 0:
                self._rem_dx -= ix
                self._rem_dy -= iy
                if ix != 0:
                    ui.write(e.EV_REL, e.REL_X, ix)
                if iy != 0:
                    ui.write(e.EV_REL, e.REL_Y, iy)
                ui.syn()
            return False, ""

        if et == MouseEventType.MOVE_ABS:
            ax = max(0, min(_ABS_MAX, int(round(event.abs_x * _ABS_MAX))))
            ay = max(0, min(_ABS_MAX, int(round(event.abs_y * _ABS_MAX))))
            ui.write(e.EV_ABS, e.ABS_X, ax)
            ui.write(e.EV_ABS, e.ABS_Y, ay)
            ui.syn()
            return False, ""

        if et == MouseEventType.LEFT_DOWN:
            self._left_is_down = True
            ui.write(e.EV_KEY, e.BTN_LEFT, 1)
            ui.syn()
            return True, "Left Click / Hold"

        if et == MouseEventType.LEFT_UP:
            self._left_is_down = False
            ui.write(e.EV_KEY, e.BTN_LEFT, 0)
            ui.syn()
            return True, "Left Release"

        if et == MouseEventType.LEFT_CLICK:
            ui.write(e.EV_KEY, e.BTN_LEFT, 1)
            ui.syn()
            ui.write(e.EV_KEY, e.BTN_LEFT, 0)
            ui.syn()
            return True, "Left Click"

        if et == MouseEventType.RIGHT_CLICK:
            ui.write(e.EV_KEY, e.BTN_RIGHT, 1)
            ui.syn()
            ui.write(e.EV_KEY, e.BTN_RIGHT, 0)
            ui.syn()
            return True, "Right Click"

        if et == MouseEventType.SCROLL:
            self._rem_scroll_x += event.dx
            self._rem_scroll_y += event.dy
            sx = int(round(self._rem_scroll_x))
            sy = int(round(self._rem_scroll_y))
            if sx != 0 or sy != 0:
                self._rem_scroll_x -= sx
                self._rem_scroll_y -= sy
                if sy != 0:
                    ui.write(e.EV_REL, e.REL_WHEEL, sy)
                if sx != 0:
                    ui.write(e.EV_REL, e.REL_HWHEEL, sx)
                ui.syn()
            return False, ""

        return False, ""

    def _dispatch_xdotool_locked(self, event: MouseEvent) -> tuple[bool, str]:
        et = event.event_type
        if et == MouseEventType.MOVE_REL:
            self._rem_dx += event.dx
            self._rem_dy += event.dy
            ix = int(round(self._rem_dx))
            iy = int(round(self._rem_dy))
            if ix != 0 or iy != 0:
                self._rem_dx -= ix
                self._rem_dy -= iy
                subprocess.run(
                    ["xdotool", "mousemove_relative", "--", str(ix), str(iy)],
                    check=False,
                    timeout=1.0,
                )
            return False, ""

        if et == MouseEventType.MOVE_ABS:
            sw, sh = self._screen_size
            px = max(0, min(sw - 1, int(round(event.abs_x * sw))))
            py = max(0, min(sh - 1, int(round(event.abs_y * sh))))
            subprocess.run(
                ["xdotool", "mousemove", str(px), str(py)],
                check=False,
                timeout=1.0,
            )
            return False, ""

        if et == MouseEventType.LEFT_DOWN:
            self._left_is_down = True
            subprocess.run(["xdotool", "mousedown", "1"], check=False, timeout=1.0)
            return True, "Left Click / Hold"

        if et == MouseEventType.LEFT_UP:
            self._left_is_down = False
            subprocess.run(["xdotool", "mouseup", "1"], check=False, timeout=1.0)
            return True, "Left Release"

        if et == MouseEventType.LEFT_CLICK:
            subprocess.run(["xdotool", "click", "1"], check=False, timeout=1.0)
            return True, "Left Click"

        if et == MouseEventType.RIGHT_CLICK:
            subprocess.run(["xdotool", "click", "3"], check=False, timeout=1.0)
            return True, "Right Click"

        if et == MouseEventType.SCROLL:
            self._rem_scroll_x += event.dx
            self._rem_scroll_y += event.dy
            sx = int(round(self._rem_scroll_x))
            sy = int(round(self._rem_scroll_y))
            if sx != 0 or sy != 0:
                self._rem_scroll_x -= sx
                self._rem_scroll_y -= sy
                if sy != 0:
                    btn = "4" if sy > 0 else "5"
                    subprocess.run(
                        ["xdotool", "click", "--repeat", str(abs(sy)), btn],
                        check=False,
                        timeout=1.0,
                    )
                if sx != 0:
                    btn = "7" if sx > 0 else "6"
                    subprocess.run(
                        ["xdotool", "click", "--repeat", str(abs(sx)), btn],
                        check=False,
                        timeout=1.0,
                    )
            return False, ""

        return False, ""

    @staticmethod
    def _detect_x11_screen_size() -> tuple[int, int]:
        try:
            out = subprocess.check_output(
                ["xdotool", "getdisplaygeometry"],
                text=True,
                timeout=1.0,
            ).strip()
            parts = out.split()
            if len(parts) == 2:
                return max(320, int(parts[0])), max(240, int(parts[1]))
        except Exception:
            pass
        return (1920, 1080)
