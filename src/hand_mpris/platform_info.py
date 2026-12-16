"""Cross-platform OS detection and OS-native utility helpers (Linux & Windows)."""

from __future__ import annotations

import gc
import logging
import os
import platform
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SystemInfo:
    """Detected operating system and runtime environment metadata."""

    os_family: str  # "linux", "windows", "macos", "other"
    os_name: str  # e.g. "Ubuntu 24.04.1 LTS (Wayland)" or "Windows 11 (Build 26100)"
    os_badge: str  # e.g. "Linux · Ubuntu 24.04.1 LTS (Wayland)"
    arch: str
    python_version: str
    qt_version: str
    display_session: str
    media_backend_hint: str


def get_os_family(sys_platform: str | None = None) -> str:
    """Return normalized OS family string: 'linux', 'windows', 'macos', or 'other'."""
    plat = (sys_platform if sys_platform is not None else sys.platform).lower()
    if plat.startswith("linux"):
        return "linux"
    if plat in ("win32", "cygwin", "msys"):
        return "windows"
    if plat == "darwin":
        return "macos"
    return "other"


def is_linux() -> bool:
    return get_os_family() == "linux"


def is_windows() -> bool:
    return get_os_family() == "windows"


def is_macos() -> bool:
    return get_os_family() == "macos"


def detect_linux_distro(os_release_path: Path = Path("/etc/os-release")) -> str:
    """Parse PRETTY_NAME (or NAME) from /etc/os-release on Linux."""
    if not os_release_path.exists():
        return f"Linux {platform.release()}"
    try:
        values: dict[str, str] = {}
        for line in os_release_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            values[key.strip()] = val.strip().strip('"').strip("'")
        pretty = values.get("PRETTY_NAME") or values.get("NAME")
        if pretty:
            return pretty
    except OSError:
        pass
    return f"Linux {platform.release()}"


def detect_windows_display_name(
    build: int | None = None,
    release: str = "",
) -> str:
    """Return friendly Windows version string (distinguishing Windows 11 >= 22000)."""
    if build is None:
        win_ver = getattr(sys, "getwindowsversion", None)
        if callable(win_ver):
            try:
                build = int(win_ver().build)
            except Exception:
                build = None
    rel = release or platform.release()
    if build is not None:
        if build >= 22000:
            return f"Windows 11 (Build {build})"
        if build >= 10240:
            return f"Windows 10 (Build {build})"
        return f"Windows {rel} (Build {build})"
    return f"Windows {rel}".strip()


def detect_qt_version() -> str:
    """Return installed PySide6 / Qt version string without requiring a display."""
    try:
        import PySide6
        from PySide6.QtCore import qVersion

        return f"PySide6 {PySide6.__version__} (Qt {qVersion()})"
    except Exception:
        return "Headless / PySide6 not loaded"


def detect_system_info(
    sys_platform: str | None = None,
    env: dict[str, str] | None = None,
    os_release_path: Path = Path("/etc/os-release"),
    win_build: int | None = None,
) -> SystemInfo:
    """Collect structured OS, session, and runtime info for backend routing & About dialog."""
    fam = get_os_family(sys_platform)
    environ = env if env is not None else os.environ
    arch = platform.machine() or "unknown"
    py_ver = platform.python_version()
    qt_ver = detect_qt_version()

    if fam == "linux":
        distro = detect_linux_distro(os_release_path)
        raw_session = (environ.get("XDG_SESSION_TYPE") or "").strip().lower()
        if raw_session == "wayland":
            session = "Wayland"
        elif raw_session == "x11":
            session = "X11"
        else:
            session = "Wayland" if environ.get("WAYLAND_DISPLAY") else ("X11" if environ.get("DISPLAY") else "Headless")
        os_name = f"{distro} ({session})"
        os_badge = f"Linux · {os_name}"
        media_hint = "D-Bus MPRIS2 + PipeWire / PulseAudio"
    elif fam == "windows":
        os_name = detect_windows_display_name(build=win_build)
        os_badge = f"Windows · {os_name}"
        session = "Win32"
        media_hint = "Windows GSMTC + Core Audio (WASAPI)"
    elif fam == "macos":
        mac_ver = platform.mac_ver()[0] or platform.release()
        os_name = f"macOS {mac_ver}".strip()
        os_badge = f"macOS · {os_name} (Future Target)"
        session = "Quartz"
        media_hint = "Planned for a future release"
    else:
        os_name = f"{platform.system()} {platform.release()}".strip() or "Unknown OS"
        os_badge = os_name
        session = "Unknown"
        media_hint = "Unavailable"

    return SystemInfo(
        os_family=fam,
        os_name=os_name,
        os_badge=os_badge,
        arch=arch,
        python_version=py_ver,
        qt_version=qt_ver,
        display_session=session,
        media_backend_hint=media_hint,
    )


def detached_popen_kwargs(sys_platform: str | None = None) -> dict[str, Any]:
    """Return cross-platform subprocess.Popen kwargs for launching detached processes."""
    if get_os_family(sys_platform) == "windows":
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200) | getattr(
            subprocess, "CREATE_NO_WINDOW", 0x08000000
        )
        return {"creationflags": flags}
    return {"start_new_session": True}


def open_path_in_file_manager(path: Path) -> bool:
    """Open a local folder or file in the OS default file manager."""
    fam = get_os_family()
    try:
        if fam == "windows":
            startfile = getattr(os, "startfile", None)
            if callable(startfile):
                startfile(str(path))
                return True
            subprocess.Popen(
                ["explorer", str(path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                **detached_popen_kwargs("win32"),
            )
            return True
        if fam == "macos":
            subprocess.Popen(
                ["open", str(path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            return True
        subprocess.Popen(
            ["xdg-open", str(path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return True
    except Exception as exc:
        logger.warning("Could not open path %s: %s", path, exc)
        return False


_LIBC_MALLOC_TRIM: Any = None
_LIBC_PROBED: bool = False


def trim_process_memory() -> None:
    """Collect Python garbage and ask the OS allocator to release freed native heap pages.

    On Linux (glibc), ``malloc_trim(0)`` returns freed per-thread arena pages from
    native C++ libraries (MediaPipe/LiteRT, CTranslate2 Whisper, OpenCV) back to
    the kernel instead of letting RSS climb across service start/stop cycles.
    """
    global _LIBC_MALLOC_TRIM, _LIBC_PROBED
    gc.collect()
    if sys.platform.startswith("linux"):
        if not _LIBC_PROBED:
            _LIBC_PROBED = True
            try:
                import ctypes

                libc = ctypes.CDLL("libc.so.6")
                _LIBC_MALLOC_TRIM = getattr(libc, "malloc_trim", None)
            except Exception:
                _LIBC_MALLOC_TRIM = None
        if _LIBC_MALLOC_TRIM is not None:
            try:
                _LIBC_MALLOC_TRIM(0)
            except Exception:
                pass
    elif sys.platform == "win32":
        try:
            import ctypes

            handle = ctypes.windll.kernel32.GetCurrentProcess()
            ctypes.windll.psapi.EmptyWorkingSet(handle)
        except Exception:
            pass
