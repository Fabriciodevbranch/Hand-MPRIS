"""Unit tests for Linux V4L2 & Windows DirectShow pixel format negotiation (Auto / MJPEG / YUYV / YUY2)."""

from __future__ import annotations

from pathlib import Path

import cv2

from hand_mpris.camera import (
    FormatCapability,
    camera_format_options,
    configure_windows_dshow_format,
    decode_fourcc,
    negotiate_camera_mode,
)
from hand_mpris.config import AppConfig


def test_camera_format_options_per_os() -> None:
    linux_opts = camera_format_options(windows_mode=False)
    win_opts = camera_format_options(windows_mode=True)
    assert linux_opts == (("auto", "Auto"), ("mjpeg", "MJPEG"), ("yuyv", "YUYV"))
    assert win_opts == (("auto", "Auto"), ("mjpeg", "MJPEG"), ("yuyv", "YUY2"))


def test_camera_format_config_normalization_and_roundtrip(tmp_path: Path) -> None:
    assert AppConfig().camera_format == "auto"
    assert AppConfig(camera_format="YUY2").clamp().camera_format == "yuyv"
    assert AppConfig(camera_format="MJPG").clamp().camera_format == "mjpeg"
    assert AppConfig(camera_format="unknown").clamp().camera_format == "auto"

    cfg_file = tmp_path / "fmt.json"
    AppConfig(camera_format="mjpeg").save(cfg_file)
    assert AppConfig.load(cfg_file).camera_format == "mjpeg"


def test_auto_prefers_mjpeg_when_yuyv_has_lower_fps_or_lower_resolution() -> None:
    # Real-world USB webcam profile: YUYV caps at 640x480@30fps and 1280x720@10fps,
    # while MJPG delivers 30fps all the way up to 1920x1080.
    caps = [
        FormatCapability("YUYV", 640, 480, 30.0),
        FormatCapability("YUYV", 1280, 720, 10.0),
        FormatCapability("MJPG", 640, 480, 30.0),
        FormatCapability("MJPG", 1280, 720, 30.0),
        FormatCapability("MJPG", 1920, 1080, 30.0),
    ]

    # At 1280x720: MJPG wins on strictly higher FPS (30 vs 10)
    hd = negotiate_camera_mode(caps, "auto", 1280, 720, 30.0, windows_mode=False)
    assert hd.fourcc == "MJPG"
    assert (hd.width, hd.height) == (1280, 720)
    assert hd.target_fps == 30.0

    # At 640x480: even though both hit 30fps, YUYV supports lower high-FPS resolution than MJPG -> prefer MJPG
    sd = negotiate_camera_mode(caps, "auto", 640, 480, 30.0, windows_mode=False)
    assert sd.fourcc == "MJPG"
    assert (sd.width, sd.height) == (640, 480)
    assert sd.target_fps == 30.0


def test_auto_prioritizes_fps_over_quality_when_only_yuyv_exists() -> None:
    # Camera with YUYV only: 1280x720 drops to 10fps while 640x480 runs at 30fps
    caps = [
        FormatCapability("YUYV", 640, 480, 30.0),
        FormatCapability("YUYV", 1280, 720, 10.0),
    ]
    chosen = negotiate_camera_mode(caps, "auto", 1280, 720, 30.0, windows_mode=False)
    assert chosen.fourcc == "YUYV"
    assert (chosen.width, chosen.height) == (640, 480)
    assert chosen.target_fps == 30.0


def test_explicit_yuyv_and_mjpeg_selection_with_fallback() -> None:
    caps = [
        FormatCapability("YUYV", 640, 480, 30.0),
        FormatCapability("YUYV", 1280, 720, 10.0),
        FormatCapability("MJPG", 1280, 720, 30.0),
    ]
    yuyv = negotiate_camera_mode(caps, "yuyv", 1280, 720, 30.0, windows_mode=False)
    assert yuyv.fourcc == "YUYV"
    assert (yuyv.width, yuyv.height) == (1280, 720)

    mjpeg = negotiate_camera_mode(caps, "mjpeg", 1280, 720, 30.0, windows_mode=False)
    assert mjpeg.fourcc == "MJPG"
    assert (mjpeg.width, mjpeg.height) == (1280, 720)

    # Explicit MJPEG on a camera that only offers YUYV falls back safely
    yuyv_only = [FormatCapability("YUYV", 640, 480, 30.0)]
    fb = negotiate_camera_mode(yuyv_only, "mjpeg", 640, 480, 30.0, windows_mode=False)
    assert fb.fourcc == "YUYV"


def test_windows_directshow_mjpeg_and_yuy2_negotiation() -> None:
    class _FakeDShowCap:
        def __init__(self, support_mjpeg: bool, yuy2_hd_fps: float = 10.0) -> None:
            self.support_mjpeg = support_mjpeg
            self.yuy2_hd_fps = yuy2_hd_fps
            self.set_calls: list[tuple[int, float]] = []
            self.fourcc = cv2.VideoWriter_fourcc(*"YUY2")
            self.w = 640
            self.h = 480
            self.fps = 30.0

        def set(self, prop: int, val: float) -> bool:
            self.set_calls.append((prop, val))
            if prop == cv2.CAP_PROP_FOURCC:
                code = decode_fourcc(val)
                if code == "MJPG" and self.support_mjpeg:
                    self.fourcc = int(val)
                else:
                    self.fourcc = cv2.VideoWriter_fourcc(*"YUY2")
            elif prop == cv2.CAP_PROP_FRAME_WIDTH:
                self.w = int(val)
            elif prop == cv2.CAP_PROP_FRAME_HEIGHT:
                self.h = int(val)
            elif prop == cv2.CAP_PROP_FPS:
                cur_code = decode_fourcc(self.fourcc)
                if cur_code == "YUY2" and self.w * self.h > 640 * 480:
                    self.fps = self.yuy2_hd_fps
                else:
                    self.fps = float(val)
            return True

        def get(self, prop: int) -> float:
            if prop == cv2.CAP_PROP_FOURCC:
                return float(self.fourcc)
            if prop == cv2.CAP_PROP_FRAME_WIDTH:
                return float(self.w)
            if prop == cv2.CAP_PROP_FRAME_HEIGHT:
                return float(self.h)
            if prop == cv2.CAP_PROP_FPS:
                return float(self.fps)
            return 0.0

    # 1. Camera supports MJPEG on DirectShow -> Auto selects MJPG at 1280x720@30fps
    cap_mjpg = _FakeDShowCap(support_mjpeg=True)
    fmt, w, h, fps = configure_windows_dshow_format(cap_mjpg, "auto", 1280, 720, 30.0)
    assert fmt == "MJPG"
    assert (w, h) == (1280, 720)
    assert fps == 30.0
    # Verify FOURCC was applied BEFORE width/height/fps
    assert cap_mjpg.set_calls[0][0] == cv2.CAP_PROP_FOURCC

    # 2. Explicit YUY2 selection sets YUY2 via DirectShow
    cap_yuy2 = _FakeDShowCap(support_mjpeg=True)
    fmt2, w2, h2, _fps2 = configure_windows_dshow_format(cap_yuy2, "yuyv", 640, 480, 30.0)
    assert fmt2 == "YUY2"
    assert (w2, h2) == (640, 480)

    # 3. Auto on camera WITHOUT MJPEG where HD YUY2 drops to 10fps -> steps down to 640x480@30fps
    cap_nomjpg = _FakeDShowCap(support_mjpeg=False, yuy2_hd_fps=10.0)
    fmt3, w3, h3, fps3 = configure_windows_dshow_format(cap_nomjpg, "auto", 1280, 720, 30.0)
    assert fmt3 == "YUY2"
    assert (w3, h3) == (640, 480)
    assert fps3 == 30.0
