"""Unit tests for v0.3.0 experimental Picture Capture Mode."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

from hand_mpris.config import AppConfig
from hand_mpris.picture_mode import (
    PictureCaptureController,
    build_picture_folder,
    build_picture_path,
    format_date_pattern,
    save_picture,
)
from hand_mpris.tracker import HandFrame


def _make_pose_hand(open_hand: bool) -> tuple[tuple[float, float, float], ...]:
    cx, cy, scale = 0.5, 0.5, 0.14
    lm = [(cx, cy, 0.0) for _ in range(21)]
    lm[0] = (cx, cy + 0.65 * scale, 0.0)
    mcp_xs = [-0.30, -0.08, 0.14, 0.34]
    mcp_ys = [-0.25, -0.35, -0.30, -0.20]
    for idx, (mcp, pip, dip, tip) in enumerate(
        [(5, 6, 7, 8), (9, 10, 11, 12), (13, 14, 15, 16), (17, 18, 19, 20)]
    ):
        mx = cx + mcp_xs[idx] * scale
        my = cy + mcp_ys[idx] * scale
        lm[mcp] = (mx, my, 0.0)
        if open_hand:
            lm[pip] = (mx, my - 0.45 * scale, 0.0)
            lm[dip] = (mx, my - 0.72 * scale, 0.0)
            lm[tip] = (mx, my - 0.98 * scale, 0.0)
        else:
            lm[pip] = (mx, my + 0.15 * scale, 0.0)
            lm[dip] = (mx, my + 0.28 * scale, 0.0)
            lm[tip] = (mx, my + 0.35 * scale, 0.0)
    return tuple(lm)


def test_date_format_and_path_pattern(tmp_path: Path) -> None:
    dt = datetime(2026, 12, 12, 14, 52, 8)
    assert format_date_pattern(dt, "dd-MM-yy") == "12-12-26"
    assert format_date_pattern(dt, "yyyy-MM-dd") == "2026-12-12"
    assert format_date_pattern(dt, "dd/MM/yyyy") == "12-12-2026"
    assert format_date_pattern(dt, "") == "12-12-26"

    folder = build_picture_folder(dt=dt, date_format="dd-MM-yy", base_dir=tmp_path)
    assert folder == tmp_path / "hand_mpris_12-12-26"

    path = build_picture_path(dt=dt, date_format="dd-MM-yy", base_dir=tmp_path)
    assert path == tmp_path / "hand_mpris_12-12-26" / "hand_mpris_12-12-26_14-52-08.jpg"


def test_save_picture_creates_folder_and_unique_jpg(tmp_path: Path) -> None:
    dt = datetime(2026, 7, 5, 9, 3, 4)
    img = np.full((120, 160, 3), (200, 160, 230), dtype=np.uint8)

    p1 = save_picture(img, date_format="dd-MM-yy", base_dir=tmp_path, dt=dt)
    assert p1.exists()
    assert p1.parent.name == "hand_mpris_05-07-26"
    assert p1.name == "hand_mpris_05-07-26_09-03-04.jpg"

    loaded = cv2.imread(str(p1))
    assert loaded is not None
    assert loaded.shape == (120, 160, 3)

    # Same-second second capture must not overwrite the first
    p2 = save_picture(img, date_format="dd-MM-yy", base_dir=tmp_path, dt=dt)
    assert p2.exists()
    assert p2 != p1
    assert p2.name == "hand_mpris_05-07-26_09-03-04_1.jpg"


def test_picture_countdown_continues_hands_free_and_triggers() -> None:
    cfg = AppConfig(
        app_mode="picture",
        picture_countdown_sec=3,
        pose_responsiveness=0.9,  # 2 debounce frames
    )
    ctrl = PictureCaptureController(cfg)

    # Establish OPEN pose
    t = 0.0
    for _ in range(3):
        snap = ctrl.update(HandFrame(timestamp=t, landmarks=_make_pose_hand(open_hand=True)))
        assert not snap.counting_down
        assert not snap.trigger_capture
        t += 0.04

    # Transition OPEN -> CLOSED -> starts 3-second countdown
    started_at = None
    for _ in range(3):
        snap = ctrl.update(HandFrame(timestamp=t, landmarks=_make_pose_hand(open_hand=False)))
        if snap.counting_down and started_at is None:
            started_at = t
        t += 0.04
    assert started_at is not None

    # User drops hand out of frame to pose -> countdown MUST continue smoothly!
    mid = ctrl.update(HandFrame(timestamp=started_at + 1.5, landmarks=None))
    assert mid.counting_down is True
    assert 1.4 <= mid.remaining_sec <= 1.6
    assert mid.trigger_capture is False

    # Timer expires -> fires capture and flash!
    fire = ctrl.update(HandFrame(timestamp=started_at + 3.05, landmarks=None))
    assert fire.trigger_capture is True
    assert fire.counting_down is False
    assert fire.flash_alpha > 0.5
