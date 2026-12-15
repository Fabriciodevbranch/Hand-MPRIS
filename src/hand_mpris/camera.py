"""Cross-platform multi-camera discovery (Linux V4L2 & Windows DirectShow/MSMF) and capture."""

from __future__ import annotations

import glob
import logging
import os
import re
import struct
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None  # type: ignore[assignment]

import cv2
import numpy as np

from hand_mpris.platform_info import detached_popen_kwargs, is_windows

logger = logging.getLogger(__name__)

# Linux V4L2 constants for VIDIOC_QUERYCAP
_VIDIOC_QUERYCAP = 0x80685600
_V4L2_CAP_VIDEO_CAPTURE = 0x00000001
_V4L2_CAP_DEVICE_CAPS = 0x80000000
_QUERYCAP_FMT = "16s32s32sIII12x"  # 104 bytes


@dataclass(frozen=True)
class CameraDevice:
    """Represents a usable V4L2 video capture device."""

    path: str  # e.g. "/dev/video2"
    index: int  # e.g. 2
    name: str  # e.g. "Integrated Camera"

    @property
    def label(self) -> str:
        return f"{self.name} ({self.path})"


def _parse_video_index(path: str) -> int:
    match = re.search(r"(?:video|camera:)(\d+)$", path)
    if match:
        return int(match.group(1))
    if path.isdigit():
        return int(path)
    return 0


def _query_v4l2_device(path: str) -> tuple[bool, str]:
    """Return (is_video_capture, card_name) using V4L2 VIDIOC_QUERYCAP ioctl."""
    if fcntl is None:
        return False, ""
    fd = -1
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        buf = bytearray(struct.calcsize(_QUERYCAP_FMT))
        fcntl.ioctl(fd, _VIDIOC_QUERYCAP, buf)
        _driver, card_bytes, _bus, _ver, caps, dev_caps = struct.unpack(
            _QUERYCAP_FMT, buf
        )
        effective_caps = dev_caps if (caps & _V4L2_CAP_DEVICE_CAPS) else caps
        is_capture = bool(effective_caps & _V4L2_CAP_VIDEO_CAPTURE)
        card_name = card_bytes.split(b"\x00", 1)[0].decode("utf-8", errors="replace").strip()
        return is_capture, card_name
    except OSError as exc:
        logger.debug("V4L2 query failed on %s: %s", path, exc)
        return False, ""
    finally:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError:
                pass


def _clean_camera_name(raw_name: str, fallback: str) -> str:
    name = raw_name.strip()
    if not name:
        return fallback
    # Common webcam firmware quirk: "Integrated Camera: Integrated C"
    if ":" in name:
        left, right = [part.strip() for part in name.split(":", 1)]
        if left and right and left.lower().startswith(right.lower()[:8]):
            name = left
    return name


def _query_windows_camera_names() -> list[str]:
    """Fetch friendly webcam names on Windows via PowerShell PnP query (best-effort)."""
    try:
        out = subprocess.check_output(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Get-PnpDevice -Class Camera,Image -Status OK | Select-Object -ExpandProperty FriendlyName",
            ],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=3.0,
            **detached_popen_kwargs("win32"),
        )
        return [line.strip() for line in out.splitlines() if line.strip()]
    except Exception:
        return []


def _list_windows_cameras(max_probe: int = 6) -> list[CameraDevice]:
    """Discover usable webcams on Windows via OpenCV DirectShow / Media Foundation."""
    friendly = _query_windows_camera_names()
    devices: list[CameraDevice] = []
    backend = getattr(cv2, "CAP_DSHOW", cv2.CAP_ANY)
    for idx in range(max_probe):
        cap = cv2.VideoCapture(idx, backend)
        if not cap.isOpened():
            cap.release()
            continue
        cap.release()
        name = friendly[idx] if idx < len(friendly) else f"Camera {idx}"
        devices.append(CameraDevice(path=f"camera:{idx}", index=idx, name=name))
    return devices


def list_cameras() -> list[CameraDevice]:
    """Discover all usable video capture devices across Linux (V4L2) and Windows."""
    if is_windows():
        return _list_windows_cameras()

    paths = sorted(glob.glob("/dev/video*"), key=_parse_video_index)
    devices: list[CameraDevice] = []
    for path in paths:
        is_capture, card_name = _query_v4l2_device(path)
        if not is_capture:
            continue
        idx = _parse_video_index(path)
        if not card_name:
            sys_name = Path(f"/sys/class/video4linux/video{idx}/name")
            if sys_name.exists():
                try:
                    card_name = sys_name.read_text(encoding="utf-8").strip()
                except OSError:
                    card_name = ""
        clean_name = _clean_camera_name(card_name, f"Camera {idx}")
        devices.append(CameraDevice(path=path, index=idx, name=clean_name))
    return devices


class CameraCapture:
    """Thin OpenCV capture wrapper supporting Linux V4L2 and Windows DirectShow/MSMF."""

    def __init__(
        self,
        device: str = "",
        width: int = 640,
        height: int = 480,
        fps: int = 30,
        mirror: bool = True,
    ) -> None:
        self.device = device
        self.width = width
        self.height = height
        self.fps = fps
        self.mirror = mirror
        self._cap: cv2.VideoCapture | None = None
        self.active_device_path: str = ""

    def open(self) -> str:
        """Open the requested camera device (or first available capture device)."""
        self.release()

        target = self.device
        if not target:
            cameras = list_cameras()
            if not cameras:
                raise RuntimeError("No usable video capture cameras found")
            target = cameras[0].path

        if is_windows():
            idx = _parse_video_index(target)
            dshow = getattr(cv2, "CAP_DSHOW", cv2.CAP_ANY)
            msmf = getattr(cv2, "CAP_MSMF", cv2.CAP_ANY)
            cap: Any = cv2.VideoCapture(idx, dshow)
            if not cap.isOpened():
                cap.release()
                cap = cv2.VideoCapture(idx, msmf)
            if not cap.isOpened():
                cap.release()
                cap = cv2.VideoCapture(idx)
        else:
            cap = cv2.VideoCapture(target, cv2.CAP_V4L2)
            if not cap.isOpened():
                idx = _parse_video_index(target)
                cap = cv2.VideoCapture(idx, cv2.CAP_V4L2)

        if not cap.isOpened():
            cap.release()
            raise RuntimeError(f"Failed to open camera device: {target}")

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        cap.set(cv2.CAP_PROP_FPS, self.fps)
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        self._cap = cap
        self.active_device_path = target
        return target

    def read(self) -> np.ndarray | None:
        """Read a single BGR frame, horizontally mirrored if configured."""
        if self._cap is None or not self._cap.isOpened():
            return None
        ok, frame = self._cap.read()
        if not ok or frame is None:
            return None
        if self.mirror:
            frame = cv2.flip(frame, 1)
        return frame

    def release(self) -> None:
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
            self._cap = None
            self.active_device_path = ""
