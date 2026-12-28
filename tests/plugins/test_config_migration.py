"""Tests for v1.x -> v2.0 configuration migration, schema separation, and atomic writes."""

from __future__ import annotations

import json
from pathlib import Path

from hand_mpris.config import AppConfig
from hand_mpris.plugin_runtime.config_migration import (
    BUNDLED_AIR_MOUSE_ID,
    BUNDLED_PICTURE_CAPTURE_ID,
    BUNDLED_VOICE_ASSISTANT_ID,
    CONFIG_SCHEMA_VERSION,
    VersionedConfig,
    atomic_write_json,
    load_versioned_config,
    migrate_v1_dict_to_v2,
    save_versioned_config,
)
from hand_mpris_sdk.models import CORE_MEDIA_MODE_ID


def test_v1_to_v2_migration_preserves_all_preferences_losslessly(tmp_path: Path) -> None:
    v1_cfg = AppConfig(
        ui_theme="olive",
        service_enabled=True,
        camera_device="/dev/video4",
        camera_format="mjpeg",
        swipe_sensitivity=0.82,
        volume_sensitivity=0.71,
        volume_step_percent=7,
        preferred_player="org.mpris.MediaPlayer2.spotify",
        app_mode="picture",
        experimental_voice_search=True,
        voice_browser="firefox",
        voice_language="pt-BR",
        voice_auto_language=True,
        voice_whisper_model="small",
        voice_default_music_service="youtube",
        voice_search_engine="duckduckgo",
        voice_site_shortcuts={"news": "https://example.org"},
        experimental_circular_volume=True,
        mouse_primary_hand="left",
        mouse_tracking_mode="absolute",
        mouse_sensitivity=0.77,
        mouse_smoothing=0.35,
        mouse_pinch_sensitivity=0.64,
        mouse_active_margin=0.22,
        mouse_drag_enabled=False,
        picture_countdown_sec=6,
        picture_date_format="yyyy-MM-dd",
    )
    cfg_path = tmp_path / "config.json"
    v1_cfg.save(cfg_path)

    v2, migrated = load_versioned_config(cfg_path, write_migrated=True)
    assert migrated is True
    assert v2.schema_version == CONFIG_SCHEMA_VERSION

    # Backup of original v1 config was created
    backup = tmp_path / "config.v1.backup.json"
    assert backup.is_file()
    backup_raw = json.loads(backup.read_text(encoding="utf-8"))
    assert backup_raw["ui_theme"] == "olive"
    assert "schema_version" not in backup_raw

    # Check separated v2 sections
    assert v2.core["ui_theme"] == "olive"
    assert v2.core["camera_device"] == "/dev/video4"
    assert v2.core["active_mode"] == BUNDLED_PICTURE_CAPTURE_ID
    assert v2.plugins_enabled[BUNDLED_PICTURE_CAPTURE_ID] is True
    assert v2.plugins_enabled[BUNDLED_VOICE_ASSISTANT_ID] is True
    assert v2.plugins_enabled[BUNDLED_AIR_MOUSE_ID] is False
    assert v2.plugins_configs[BUNDLED_AIR_MOUSE_ID]["primary_hand"] == "left"
    assert v2.plugins_configs[BUNDLED_PICTURE_CAPTURE_ID]["countdown_sec"] == 6
    assert v2.plugins_configs[BUNDLED_VOICE_ASSISTANT_ID]["whisper_model"] == "small"

    # Re-loading now detects v2 directly (not re-migrated)
    v2_reloaded, migrated_again = load_versioned_config(cfg_path, write_migrated=True)
    assert migrated_again is False
    assert v2_reloaded.to_dict() == v2.to_dict()

    # Roundtrip projection back to legacy AppConfig matches v1_cfg identically
    projected = v2_reloaded.to_legacy_app_config()
    assert projected == v1_cfg.clamp()


def test_atomic_write_and_corrupt_config_recovery(tmp_path: Path) -> None:
    target = tmp_path / "nested" / "config.json"
    v2 = migrate_v1_dict_to_v2({"ui_theme": "dark", "app_mode": "mpris"})
    v2.plugins_grants["io.example.test"] = ["vision.landmarks.read"]
    save_versioned_config(target, v2)

    assert target.is_file()
    # No leftover temp files in directory
    leftovers = [p for p in target.parent.iterdir() if p.name.endswith(".tmp")]
    assert leftovers == []

    loaded, was_migrated = load_versioned_config(target)
    assert was_migrated is False
    assert loaded.core["ui_theme"] == "dark"
    assert loaded.core["active_mode"] == CORE_MEDIA_MODE_ID
    assert loaded.plugins_grants["io.example.test"] == ["vision.landmarks.read"]

    # Corrupt file falls back cleanly to defaults without raising
    bad = tmp_path / "corrupt.json"
    bad.write_text("{corrupt", encoding="utf-8")
    fallback, _ = load_versioned_config(bad)
    assert isinstance(fallback, VersionedConfig)
    assert fallback.core["ui_theme"] == "lavender"

    # Direct atomic write helper
    extra = tmp_path / "atomic.json"
    atomic_write_json(extra, {"ok": True})
    assert json.loads(extra.read_text(encoding="utf-8")) == {"ok": True}
