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
