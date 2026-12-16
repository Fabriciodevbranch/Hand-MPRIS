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
from typing import Any, Sequence

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows
    fcntl = None  # type: ignore[assignment]

import cv2
import numpy as np

from hand_mpris.platform_info import detached_popen_kwargs, is_windows

logger = logging.getLogger(__name__)

# Linux V4L2 ioctl constants
_VIDIOC_QUERYCAP = 0x80685600
_VIDIOC_ENUM_FMT = 0xC0405602
_VIDIOC_ENUM_FRAMESIZES = 0xC02C564A
_VIDIOC_ENUM_FRAMEINTERVALS = 0xC034564B
_V4L2_BUF_TYPE_VIDEO_CAPTURE = 1
_V4L2_CAP_VIDEO_CAPTURE = 0x00000001
_V4L2_CAP_DEVICE_CAPS = 0x80000000
_V4L2_FRMSIZE_TYPE_DISCRETE = 1
_V4L2_FRMSIZE_TYPE_CONTINUOUS = 2
_V4L2_FRMSIZE_TYPE_STEPWISE = 3
_V4L2_FRMIVAL_TYPE_DISCRETE = 1
_V4L2_FRMIVAL_TYPE_CONTINUOUS = 2
_V4L2_FRMIVAL_TYPE_STEPWISE = 3
_QUERYCAP_FMT = "16s32s32sIII12x"  # 104 bytes

_COMMON_STEPWISE_SIZES: tuple[tuple[int, int], ...] = (
    (640, 480),
    (960, 540),
    (1280, 720),
    (1920, 1080),
)


def camera_format_options(windows_mode: bool | None = None) -> tuple[tuple[str, str], ...]:
    """Return UI (config_key, display_label) choices for pixel format selection."""
    win = is_windows() if windows_mode is None else bool(windows_mode)
    if win:
        return (
            ("auto", "Auto"),
            ("mjpeg", "MJPEG"),
            ("yuyv", "YUY2"),
        )
    return (
        ("auto", "Auto"),
        ("mjpeg", "MJPEG"),
        ("yuyv", "YUYV"),
    )


def _fourcc_int(code: str) -> int:
    clean = (code or "").upper().ljust(4)[:4]
    return int(cv2.VideoWriter_fourcc(*clean))


def decode_fourcc(raw_value: float | int) -> str:
    """Decode an OpenCV CAP_PROP_FOURCC integer into a printable 4-char FourCC."""
    val = int(round(raw_value))
    if val <= 0:
        return ""
    chars = bytes((val & 0xFF, (val >> 8) & 0xFF, (val >> 16) & 0xFF, (val >> 24) & 0xFF))
    text = chars.decode("ascii", errors="ignore").strip("\x00 ").upper()
    return text if len(text) == 4 and text.isprintable() else ""


@dataclass(frozen=True)
class CameraDevice:
    """Represents a usable video capture device."""

    path: str  # e.g. "/dev/video2" or "camera:0"
    index: int  # e.g. 2
    name: str  # e.g. "Integrated Camera"

    @property
    def label(self) -> str:
        return f"{self.name} ({self.path})"


@dataclass(frozen=True)
class FormatCapability:
    """Single supported (fourcc, width, height, max_fps) hardware camera mode."""

    fourcc: str
    width: int
    height: int
    max_fps: float


@dataclass(frozen=True)
class NegotiatedCameraMode:
    """Selected pixel format, resolution, and target FPS after capability negotiation."""

    fourcc: str
    width: int
    height: int
    target_fps: float
    reason: str = ""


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


def _probe_v4l2_max_fps(fd: int, pixfmt: int, width: int, height: int) -> float:
    """Query VIDIOC_ENUM_FRAMEINTERVALS and return the maximum FPS for (pixfmt, w, h)."""
    if fcntl is None:
        return 0.0
    max_fps = 0.0
    fidx = 0
    while fidx < 64:
        fbuf = bytearray(52)
        struct.pack_into("<IIII", fbuf, 0, fidx, pixfmt, width, height)
        try:
            fcntl.ioctl(fd, _VIDIOC_ENUM_FRAMEINTERVALS, fbuf)
        except OSError:
            break
        _, _, _, _, ftype = struct.unpack_from("<IIIII", fbuf, 0)
        if ftype == _V4L2_FRMIVAL_TYPE_DISCRETE:
            num, den = struct.unpack_from("<II", fbuf, 20)
            if num > 0:
                max_fps = max(max_fps, den / num)
        elif ftype in (_V4L2_FRMIVAL_TYPE_CONTINUOUS, _V4L2_FRMIVAL_TYPE_STEPWISE):
            min_num, min_den = struct.unpack_from("<II", fbuf, 20)
            if min_num > 0:
                max_fps = max(max_fps, min_den / min_num)
            break
        fidx += 1
    return max_fps


def query_v4l2_capabilities(path: str) -> list[FormatCapability]:
    """Enumerate supported V4L2 pixel formats, resolutions, and max FPS on Linux."""
    if fcntl is None or not path or not path.startswith("/dev/"):
        return []

    caps: list[FormatCapability] = []
    fd = -1
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        fmt_idx = 0
        while fmt_idx < 32:
            buf = bytearray(64)
            struct.pack_into("<II", buf, 0, fmt_idx, _V4L2_BUF_TYPE_VIDEO_CAPTURE)
            try:
                fcntl.ioctl(fd, _VIDIOC_ENUM_FMT, buf)
            except OSError:
                break
            _, _, _flags, _desc, pixfmt = struct.unpack_from("<III32sI", buf, 0)
            fourcc = struct.pack("<I", pixfmt).decode("ascii", errors="ignore").strip().upper()
            if len(fourcc) == 4:
                sidx = 0
                while sidx < 64:
                    sbuf = bytearray(44)
                    struct.pack_into("<II", sbuf, 0, sidx, pixfmt)
                    try:
                        fcntl.ioctl(fd, _VIDIOC_ENUM_FRAMESIZES, sbuf)
                    except OSError:
                        break
                    _, _, stype = struct.unpack_from("<III", sbuf, 0)
                    if stype == _V4L2_FRMSIZE_TYPE_DISCRETE:
                        w, h = struct.unpack_from("<II", sbuf, 12)
                        fps = _probe_v4l2_max_fps(fd, pixfmt, w, h)
                        caps.append(FormatCapability(fourcc=fourcc, width=w, height=h, max_fps=fps))
                    elif stype in (_V4L2_FRMSIZE_TYPE_CONTINUOUS, _V4L2_FRMSIZE_TYPE_STEPWISE):
                        min_w, max_w, _sw, min_h, max_h, _sh = struct.unpack_from("<IIIIII", sbuf, 12)
                        for cw, ch in _COMMON_STEPWISE_SIZES:
                            if min_w <= cw <= max_w and min_h <= ch <= max_h:
                                fps = _probe_v4l2_max_fps(fd, pixfmt, cw, ch)
                                caps.append(FormatCapability(fourcc=fourcc, width=cw, height=ch, max_fps=fps))
                        break
                    sidx += 1
            fmt_idx += 1
    except OSError as exc:
        logger.debug("V4L2 capability probe failed on %s: %s", path, exc)
    finally:
        if fd >= 0:
            try:
                os.close(fd)
            except OSError:
                pass
    return caps


def _match_resolution_cap(
    entries: Sequence[FormatCapability],
    width: int,
    height: int,
) -> FormatCapability | None:
    """Return exact (width, height) match, or the closest resolution by pixel distance."""
    if not entries:
        return None
    for cap in entries:
        if cap.width == width and cap.height == height:
            return cap
    target_px = width * height
    return min(
        entries,
        key=lambda c: (abs(c.width * c.height - target_px), abs(c.width - width), -c.max_fps),
    )


def _max_pixels(entries: Sequence[FormatCapability], min_fps: float = 0.0) -> int:
    filtered = [c for c in entries if c.max_fps >= min_fps] if min_fps > 0 else list(entries)
    if not filtered:
        return 0
    return max(c.width * c.height for c in filtered)


def _pick_highest_fps_mode(
    entries: Sequence[FormatCapability],
    requested_w: int,
    requested_h: int,
    target_fps: float,
) -> FormatCapability | None:
    """Pick the mode that prioritizes FPS over resolution, preferring closest to requested size."""
    if not entries:
        return None
    exact = next((c for c in entries if c.width == requested_w and c.height == requested_h), None)
    if exact is not None and exact.max_fps >= target_fps:
        return exact

    # Prioritize modes that meet target_fps (or achieve the highest available FPS)
    top_fps = max(c.max_fps for c in entries)
    desired_fps = target_fps if top_fps >= target_fps else top_fps
    fast_modes = [c for c in entries if c.max_fps >= desired_fps - 0.1]
    if not fast_modes:
        return exact or entries[0]

    # Among high-FPS modes, pick the closest (preferring <= requested size when stepping down)
    req_px = requested_w * requested_h
    under_or_eq = [c for c in fast_modes if c.width * c.height <= req_px]
    pool = under_or_eq if under_or_eq else fast_modes
    return max(pool, key=lambda c: (c.width * c.height, c.max_fps))


def negotiate_camera_mode(
    capabilities: Sequence[FormatCapability],
    requested_format: str = "auto",
    width: int = 640,
    height: int = 480,
    target_fps: float = 30.0,
    windows_mode: bool = False,
) -> NegotiatedCameraMode:
    """Negotiate the optimal pixel format & resolution prioritizing FPS over quality.

    Rules:
    - Uncompressed equivalent: ``YUYV`` on Linux, ``YUY2`` on Windows.
    - Explicit ``"mjpeg"`` -> select ``MJPG`` if supported (else fall back to uncompressed).
    - Explicit ``"yuyv"`` -> select ``YUYV`` / ``YUY2``.
    - ``"auto"`` -> prefer ``MJPG`` over ``YUYV``/``YUY2`` whenever ``MJPG`` achieves higher FPS
      at the requested resolution OR whenever ``YUYV``/``YUY2`` supports lower resolutions (overall
      or at ``target_fps``) than ``MJPG``; always prioritize FPS over resolution/quality.
    """
    fmt_req = (requested_format or "auto").strip().lower()
    if fmt_req == "mjpg":
        fmt_req = "mjpeg"
    elif fmt_req == "yuy2":
        fmt_req = "yuyv"

    yuv_fourcc = "YUY2" if windows_mode else "YUYV"
    mjpg_caps = [c for c in capabilities if c.fourcc.upper() in ("MJPG", "JPEG")]
    yuv_caps = [c for c in capabilities if c.fourcc.upper() in ("YUYV", "YUY2")]

    # No capability table available (e.g., Windows DirectShow or restricted device)
    if not capabilities:
        if fmt_req == "yuyv":
            return NegotiatedCameraMode(yuv_fourcc, width, height, target_fps, "explicit_yuv")
        return NegotiatedCameraMode(
            "MJPG",
            width,
            height,
            target_fps,
            "explicit_mjpeg" if fmt_req == "mjpeg" else "auto_prefer_mjpeg",
        )

    # Explicit MJPEG
    if fmt_req == "mjpeg":
        if mjpg_caps:
            chosen = _pick_highest_fps_mode(mjpg_caps, width, height, target_fps)
            assert chosen is not None
            return NegotiatedCameraMode(
                chosen.fourcc, chosen.width, chosen.height, min(target_fps, chosen.max_fps) or target_fps, "explicit_mjpeg"
            )
        if yuv_caps:
            chosen = _pick_highest_fps_mode(yuv_caps, width, height, target_fps)
            assert chosen is not None
            return NegotiatedCameraMode(
                chosen.fourcc, chosen.width, chosen.height, min(target_fps, chosen.max_fps) or target_fps, "mjpeg_unavailable_fallback_yuv"
            )
        return NegotiatedCameraMode("MJPG", width, height, target_fps, "explicit_mjpeg_unprobed")

    # Explicit YUYV / YUY2
    if fmt_req == "yuyv":
        if yuv_caps:
            chosen = _match_resolution_cap(yuv_caps, width, height)
            assert chosen is not None
            return NegotiatedCameraMode(
                chosen.fourcc, chosen.width, chosen.height, min(target_fps, chosen.max_fps) or target_fps, "explicit_yuv"
            )
        return NegotiatedCameraMode(yuv_fourcc, width, height, target_fps, "explicit_yuv_unprobed")

    # Auto-negotiation: prioritize FPS over quality & prefer MJPEG when YUV supports lower resolutions
    if mjpg_caps and yuv_caps:
        mjpg_req = _match_resolution_cap(mjpg_caps, width, height)
        yuv_req = _match_resolution_cap(yuv_caps, width, height)
        assert mjpg_req is not None and yuv_req is not None

        mjpg_max_fast_px = _max_pixels(mjpg_caps, min_fps=target_fps)
        yuv_max_fast_px = _max_pixels(yuv_caps, min_fps=target_fps)
        mjpg_max_any_px = _max_pixels(mjpg_caps, min_fps=0.0)
        yuv_max_any_px = _max_pixels(yuv_caps, min_fps=0.0)

        # 1. Strictly higher FPS at requested resolution wins (FPS over quality)
        if mjpg_req.max_fps > yuv_req.max_fps + 0.5:
            best = _pick_highest_fps_mode(mjpg_caps, width, height, target_fps)
            assert best is not None
            return NegotiatedCameraMode(
                best.fourcc, best.width, best.height, min(target_fps, best.max_fps) or target_fps, "auto_mjpeg_higher_fps"
            )
        if yuv_req.max_fps > mjpg_req.max_fps + 0.5:
            best = _pick_highest_fps_mode(yuv_caps, width, height, target_fps)
            assert best is not None
            return NegotiatedCameraMode(
                best.fourcc, best.width, best.height, min(target_fps, best.max_fps) or target_fps, "auto_yuv_higher_fps"
            )

        # 2. Prefer MJPEG on cameras where YUYV/YUY2 supports lower high-FPS or max resolution
        if yuv_max_fast_px < mjpg_max_fast_px or yuv_max_any_px < mjpg_max_any_px:
            best = _pick_highest_fps_mode(mjpg_caps, width, height, target_fps)
            assert best is not None
            return NegotiatedCameraMode(
                best.fourcc, best.width, best.height, min(target_fps, best.max_fps) or target_fps, "auto_mjpeg_higher_res_cap"
            )

        # 3. Otherwise YUYV matches MJPEG in both FPS and resolution ceiling
        best = _pick_highest_fps_mode(yuv_caps, width, height, target_fps)
        assert best is not None
        return NegotiatedCameraMode(
            best.fourcc, best.width, best.height, min(target_fps, best.max_fps) or target_fps, "auto_yuv_equal_fps"
        )

    if mjpg_caps:
        best = _pick_highest_fps_mode(mjpg_caps, width, height, target_fps)
        assert best is not None
        return NegotiatedCameraMode(
            best.fourcc, best.width, best.height, min(target_fps, best.max_fps) or target_fps, "auto_mjpeg_only"
        )

    if yuv_caps:
        best = _pick_highest_fps_mode(yuv_caps, width, height, target_fps)
        assert best is not None
        return NegotiatedCameraMode(
            best.fourcc, best.width, best.height, min(target_fps, best.max_fps) or target_fps, "auto_yuv_only"
        )

    best_any = _pick_highest_fps_mode(capabilities, width, height, target_fps)
    if best_any is not None:
        return NegotiatedCameraMode(
            best_any.fourcc, best_any.width, best_any.height, min(target_fps, best_any.max_fps) or target_fps, "auto_first_available"
        )
    return NegotiatedCameraMode(yuv_fourcc, width, height, target_fps, "auto_default")


def _apply_capture_props(
    cap: Any,
    fourcc: str,
    width: int,
    height: int,
    fps: float,
) -> tuple[str, int, int, float]:
    """Set FOURCC BEFORE width/height/fps (required by V4L2 & DirectShow) and read back actuals."""
    if fourcc:
        cap.set(cv2.CAP_PROP_FOURCC, _fourcc_int(fourcc))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, int(width))
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, int(height))
    cap.set(cv2.CAP_PROP_FPS, float(fps))
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

    actual_fourcc = decode_fourcc(cap.get(cv2.CAP_PROP_FOURCC))
    actual_w = int(round(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or width))
    actual_h = int(round(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or height))
    actual_fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    return actual_fourcc, actual_w, actual_h, actual_fps


def configure_windows_dshow_format(
    cap: Any,
    requested_format: str,
    width: int,
    height: int,
    target_fps: float,
) -> tuple[str, int, int, float]:
    """Apply MJPEG or YUY2 through Windows DirectShow, prioritizing FPS in Auto mode."""
    fmt_req = (requested_format or "auto").strip().lower()
    if fmt_req == "mjpg":
        fmt_req = "mjpeg"
    elif fmt_req == "yuy2":
        fmt_req = "yuyv"

    if fmt_req == "yuyv":
        return _apply_capture_props(cap, "YUY2", width, height, target_fps)

    if fmt_req == "mjpeg":
        actual_fmt, aw, ah, afps = _apply_capture_props(cap, "MJPG", width, height, target_fps)
        if actual_fmt and actual_fmt != "MJPG":
            logger.debug("DirectShow camera reported %s instead of requested MJPG", actual_fmt)
        return actual_fmt or "MJPG", aw, ah, afps

    # Auto mode on Windows DirectShow:
    # Try MJPG first (higher HD resolution + higher FPS on USB cameras).
    m_fmt, mw, mh, mfps = _apply_capture_props(cap, "MJPG", width, height, target_fps)
    mjpg_accepted = m_fmt == "MJPG"
    if mjpg_accepted and (mfps <= 0.0 or mfps >= target_fps - 2.0):
        return m_fmt, mw, mh, mfps

    # If MJPG was rejected or reported noticeably low FPS, try YUY2 and keep whichever gives better FPS
    y_fmt, yw, yh, yfps = _apply_capture_props(cap, "YUY2", width, height, target_fps)
    if mjpg_accepted and mfps > yfps + 1.0:
        return _apply_capture_props(cap, "MJPG", width, height, target_fps)

    # Prioritize FPS over quality: if YUY2 at HD drops well below target_fps, step down to 640x480
    if yfps > 0.0 and yfps < target_fps - 5.0 and width * height > 640 * 480:
        f_fmt, fw, fh, ffps = _apply_capture_props(cap, "YUY2", 640, 480, target_fps)
        if ffps > yfps + 2.0:
            return f_fmt or "YUY2", fw, fh, ffps
        return _apply_capture_props(cap, "YUY2", width, height, target_fps)

    return y_fmt or "YUY2", yw, yh, yfps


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
        pixel_format: str = "auto",
    ) -> None:
        self.device = device
        self.width = width
        self.height = height
        self.fps = fps
        self.mirror = mirror
        self.pixel_format = pixel_format
        self._cap: cv2.VideoCapture | None = None
        self.active_device_path: str = ""
        self.active_pixel_format: str = ""
        self.active_resolution: tuple[int, int] = (width, height)

    def open(self) -> str:
        """Open the requested camera device and negotiate V4L2 / DirectShow pixel format."""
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
            # Prefer DirectShow on Windows so MJPEG / YUY2 FourCC negotiation is reliable
            cap: Any = cv2.VideoCapture(idx, dshow)
            if not cap.isOpened():
                cap.release()
                cap = cv2.VideoCapture(idx, msmf)
            if not cap.isOpened():
                cap.release()
                cap = cv2.VideoCapture(idx)
            if not cap.isOpened():
                cap.release()
                raise RuntimeError(f"Failed to open camera device: {target}")

            actual_fmt, aw, ah, afps = configure_windows_dshow_format(
                cap, self.pixel_format, self.width, self.height, float(self.fps)
            )
            self.active_pixel_format = actual_fmt
            self.active_resolution = (aw, ah)
            logger.info(
                "Opened Windows camera %s via DirectShow: format=%s (%s), %dx%d @ %.1f FPS",
                target,
                actual_fmt or "default",
                self.pixel_format,
                aw,
                ah,
                afps,
            )
        else:
            # Probe V4L2 capabilities BEFORE opening OpenCV capture so negotiation is exact
            v4l2_caps = query_v4l2_capabilities(target)
            mode = negotiate_camera_mode(
                v4l2_caps,
                requested_format=self.pixel_format,
                width=self.width,
                height=self.height,
                target_fps=float(self.fps),
                windows_mode=False,
            )

            cap = cv2.VideoCapture(target, cv2.CAP_V4L2)
            if not cap.isOpened():
                idx = _parse_video_index(target)
                cap = cv2.VideoCapture(idx, cv2.CAP_V4L2)
            if not cap.isOpened():
                cap.release()
                raise RuntimeError(f"Failed to open camera device: {target}")

            actual_fmt, aw, ah, afps = _apply_capture_props(
                cap, mode.fourcc, mode.width, mode.height, mode.target_fps
            )
            self.active_pixel_format = actual_fmt or mode.fourcc
            self.active_resolution = (aw, ah)
            logger.info(
                "Opened Linux V4L2 camera %s: format=%s (req=%s, reason=%s), %dx%d @ %.1f FPS",
                target,
                self.active_pixel_format,
                self.pixel_format,
                mode.reason,
                aw,
                ah,
                afps,
            )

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
            self.active_pixel_format = ""
