"""Headless Qt smoke tests for the redesigned multi-tab Hand MPRIS dashboard."""

from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from hand_mpris.config import VALID_UI_THEMES, AppConfig
from hand_mpris.gestures import GestureEvent, GestureSnapshot, GestureType, HandPose
from hand_mpris.mpris import ActionResult, MediaTrackStatus, PlayerInfo
from hand_mpris.service import ServiceStatus
from hand_mpris.tracker import HandFrame
from hand_mpris.ui.overlay import render_preview_overlay


def _ensure_qapp():
    qt_widgets = pytest.importorskip("PySide6.QtWidgets")
    app = qt_widgets.QApplication.instance()
    if app is None:
        app = qt_widgets.QApplication([])
    return app


def test_format_media_time_and_process_metrics() -> None:
    pytest.importorskip("PySide6.QtWidgets")
    from hand_mpris.ui.dashboard_widgets import ProcessMetrics
    from hand_mpris.ui.media_card import format_media_time

    assert format_media_time(None) == "--:--"
    assert format_media_time(0) == "00:00"
    assert format_media_time(102.4) == "01:42"
    assert format_media_time(3665) == "1:01:05"

    metrics = ProcessMetrics()
    cpu, mem = metrics.sample()
    assert 0.0 <= cpu <= 100.0
    assert mem >= 0


def test_overlay_respects_show_overlay_flag_and_confidence_hud() -> None:
    frame = np.zeros((240, 320, 3), dtype=np.uint8)
    hf = HandFrame(timestamp=1.0, landmarks=None, handedness="Right", confidence=0.96)
    snap = GestureSnapshot(
        pose=HandPose.OPEN,
        raw_pose=HandPose.OPEN,
        palm_center=None,
        palm_size=0.0,
        trail=(),
        events=(),
    )

    raw = render_preview_overlay(frame, hf, snap, theme_key="olive", show_overlay=False)
    assert raw.shape == (240, 320, 3)
    assert int(raw.sum()) == 0

    drawn = render_preview_overlay(frame, hf, snap, theme_key="olive", show_overlay=True)
    assert drawn.shape == (240, 320, 3)
    assert int(drawn.sum()) > 0


def test_dashboard_window_tabs_themes_modes_and_media_card(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ensure_qapp()
    from hand_mpris.ui.window import HandMprisWindow, _TAB_ORDER

    class _FakeMedia:
        def list_players(self):
            return [PlayerInfo("org.mpris.MediaPlayer2.spotify", "Spotify", "Playing")]

        def get_media_status(self, _pref="", _fb=True):
            return MediaTrackStatus(
                player_name="Spotify",
                bus_name="org.mpris.MediaPlayer2.spotify",
                playback_status="Playing",
                title="Neon Horizons",
                artist="Masty Music",
                position_sec=102.0,
                duration_sec=230.0,
                volume_percent=78,
                volume_backend="PipeWire",
            )

        def close(self):
            pass

    monkeypatch.setattr("hand_mpris.ui.window.create_media_controller", lambda: _FakeMedia())
    monkeypatch.setattr("hand_mpris.ui.window.list_cameras", lambda: [])

    cfg_path = tmp_path / "config.json"
    win = HandMprisWindow(config=AppConfig(service_enabled=False), config_path=cfg_path)
    try:
        # Navigate through every tab in the sidebar rail
        for tab_key in _TAB_ORDER:
            win._select_tab(tab_key)
            assert win._active_tab == tab_key

        # Switch across all 5 themes including Olive & Soft Purple
        for theme_key in VALID_UI_THEMES:
            win._on_theme_card_clicked(theme_key)
            assert win._config.ui_theme == theme_key

        # Cycle theme wraps cleanly
        win._on_cycle_theme()
        assert win._config.ui_theme == VALID_UI_THEMES[0]

        # Push live media status & verify MediaStatusCard updates
        win._apply_media_poll(
            [PlayerInfo("org.mpris.MediaPlayer2.spotify", "Spotify", "Playing")],
            MediaTrackStatus(
                player_name="Spotify",
                playback_status="Playing",
                title="Neon Horizons",
                artist="Masty Music",
                position_sec=102.0,
                duration_sec=230.0,
                volume_percent=78,
                volume_backend="PipeWire",
            ),
        )
        assert win._media_card._time_lbl.text() == "01:42 / 03:50"
        assert win._media_card.volume_gauge._volume_percent == 78

        # Push service status & action log entry
        win._apply_status_ui(
            ServiceStatus(
                running=True,
                state="Active",
                camera_path="/dev/video0",
                fps=30.0,
                hand_pose=HandPose.OPEN,
                app_mode="mpris",
                pose_label="Open",
                hand_confidence=0.95,
            )
        )
        win._apply_action_ui(
            GestureEvent(GestureType.PAUSE, 1.0),
            ActionResult(True, "Pause", "Spotify", "Pause → Spotify"),
        )
        assert "Pause → Spotify" in win._action_log.toPlainText()

        # Verify action log appends chronologically and auto-scrolls to the bottom
        for i in range(15):
            win._append_action_log(f"Event {i}")
        lines = win._action_log.toPlainText().splitlines()
        assert lines[-1].endswith("Event 14")
        sb = win._action_log.verticalScrollBar()
        assert sb.value() == sb.maximum()

        # Verify primary mouse hand selector in Mouse Settings
        win._on_mouse_primary_hand_selected(1)
        assert win._config.mouse_primary_hand == "left"
        win._on_mouse_primary_hand_selected(0)
        assert win._config.mouse_primary_hand == "right"

        # Verify camera format combobox sync between Home and Settings
        win._on_camera_format_selected(1)  # MJPEG
        assert win._config.camera_format == "mjpeg"
        assert win._home_fmt_combo.currentIndex() == 1
        assert win._fmt_row.selected_index() == 1
        win._on_camera_format_selected(2)  # YUYV / YUY2
        assert win._config.camera_format == "yuyv"
        win._on_camera_format_selected(0)  # Auto
        assert win._config.camera_format == "auto"

        # Switch modes: Mouse -> Picture -> MPRIS
        win._on_mouse_mode_toggled(True)
        assert win._config.app_mode == "mouse"
        assert win._gesture_meters_stack.currentIndex() == 1

        win._on_picture_mode_toggled(True)
        assert win._config.app_mode == "picture"
        assert win._gesture_meters_stack.currentIndex() == 2

        win._on_return_to_mpris()
        assert win._config.app_mode == "mpris"
        assert win._gesture_meters_stack.currentIndex() == 0
    finally:
        win.close()
