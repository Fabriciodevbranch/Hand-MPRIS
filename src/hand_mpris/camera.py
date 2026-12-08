"""V4L2 multi-camera discovery and OpenCV video capture wrapper."""

from __future__ import annotations

import fcntl
import glob
import logging
import os
import re
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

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
    match = re.search(r"video(\d+)$", path)
    return int(match.group(1)) if match else 0


def _query_v4l2_device(path: str) -> tuple[bool, str]:
    """Return (is_video_capture, card_name) using V4L2 VIDIOC_QUERYCAP ioctl."""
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


def list_cameras() -> list[CameraDevice]:
    """Discover all usable V4L2 video capture devices (excluding metadata nodes)."""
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
    """Thin OpenCV capture wrapper supporting device paths and clean release."""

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
                raise RuntimeError("No video capture cameras found under /dev/video*")
            target = cameras[0].path

        cap: Any = cv2.VideoCapture(target, cv2.CAP_V4L2)
        if not cap.isOpened():
            # Fallback to integer index if path open failed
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
