"""Unit tests for AppConfig persistence and sensitivity threshold calculations."""

from __future__ import annotations

from pathlib import Path

from hand_mpris.config import AppConfig


def test_config_roundtrip(tmp_path: Path) -> None:
    cfg_file = tmp_path / "config.json"
    assert AppConfig().experimental_voice_search is False
    assert AppConfig().voice_auto_language is False
    assert AppConfig().voice_whisper_model == "base"
    assert AppConfig().voice_default_music_service == "ytmusic"
    assert AppConfig().voice_search_engine == "google"
    original = AppConfig(
        service_enabled=True,
        camera_device="/dev/video2",
        swipe_sensitivity=0.8,
        volume_sensitivity=0.75,
        volume_step_percent=8,
        pose_responsiveness=0.9,
        swipe_cooldown_sec=0.6,
        preferred_player="org.mpris.MediaPlayer2.spotify",
        experimental_voice_search=True,
        voice_browser="google-chrome",
        voice_language="pt-BR",
        voice_auto_language=True,
        voice_whisper_model="small",
        voice_default_music_service="youtube",
        voice_search_engine="duckduckgo",
        voice_site_shortcuts={"meu site": "https://example.org"},
    )
    original.save(cfg_file)
    loaded = AppConfig.load(cfg_file)
    assert loaded == original


def test_config_clamping_and_derived_thresholds() -> None:
    low = AppConfig(
        swipe_sensitivity=0.0,
        volume_sensitivity=0.0,
        volume_step_percent=1,
        pose_responsiveness=0.0,
        swipe_cooldown_sec=0.05,
    ).clamp()
    high = AppConfig(
        swipe_sensitivity=5.0,
        volume_sensitivity=5.0,
        volume_step_percent=50,
        pose_responsiveness=5.0,
        swipe_cooldown_sec=10.0,
    ).clamp()

    assert low.swipe_sensitivity == 0.1
    assert high.swipe_sensitivity == 1.0
    assert low.volume_step_percent == 2
    assert high.volume_step_percent == 15
    assert low.swipe_cooldown_sec == 0.3
    assert high.swipe_cooldown_sec == 2.0

    # Higher sensitivity -> smaller required displacement / fewer debounce frames
    assert high.swipe_threshold_palm_units < low.swipe_threshold_palm_units
    assert high.volume_step_palm_units < low.volume_step_palm_units
    assert high.pose_debounce_frames < low.pose_debounce_frames
    assert high.circular_volume_step_rad < low.circular_volume_step_rad


def test_v030_experimental_defaults_and_clamping(tmp_path: Path) -> None:
    defaults = AppConfig()
    assert defaults.app_mode == "mpris"
    assert defaults.experimental_circular_volume is False
    assert defaults.mouse_tracking_mode == "relative"
    assert defaults.mouse_drag_enabled is True
    assert defaults.picture_countdown_sec == 3
    assert defaults.picture_date_format == "dd-MM-yy"
    assert defaults.show_tracking_overlay is True

    cfg = AppConfig(
        app_mode="invalid_mode",
        experimental_circular_volume=True,
        mouse_tracking_mode="bad",
        mouse_sensitivity=5.0,
        mouse_smoothing=-1.0,
        mouse_pinch_sensitivity=0.0,
        mouse_active_margin=0.9,
        picture_countdown_sec=99,
        picture_date_format="   ",
    ).clamp()
    assert cfg.app_mode == "mpris"
    assert cfg.mouse_tracking_mode == "relative"
    assert cfg.mouse_sensitivity == 1.0
    assert cfg.mouse_smoothing == 0.0
    assert cfg.mouse_pinch_sensitivity == 0.1
    assert cfg.mouse_active_margin == 0.30
    assert cfg.picture_countdown_sec == 15
    assert cfg.picture_date_format == "dd-MM-yy"

    cfg_file = tmp_path / "v030.json"
    saved = AppConfig(
        app_mode="picture",
        experimental_circular_volume=True,
        mouse_tracking_mode="absolute",
        mouse_sensitivity=0.8,
        mouse_smoothing=0.4,
        mouse_pinch_sensitivity=0.7,
        mouse_active_margin=0.20,
        mouse_drag_enabled=False,
        picture_countdown_sec=5,
        picture_date_format="yyyy-MM-dd",
        show_tracking_overlay=False,
    )
    saved.save(cfg_file)
    loaded = AppConfig.load(cfg_file)
    assert loaded == saved
