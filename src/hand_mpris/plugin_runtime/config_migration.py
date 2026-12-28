"""Versioned configuration schema (v2.0), atomic persistence, and v1.x lossless migration."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from hand_mpris.config import AppConfig
from hand_mpris_sdk.models import CORE_MEDIA_MODE_ID

CONFIG_SCHEMA_VERSION = 2

# Stable first-party bundled plugin IDs (used when migrating v1.x flat keys)
BUNDLED_AIR_MOUSE_ID = "io.handmpris.air-mouse"
BUNDLED_PICTURE_CAPTURE_ID = "io.handmpris.picture-capture"
BUNDLED_VOICE_ASSISTANT_ID = "io.handmpris.voice-assistant"

_V1_MODE_TO_V2: dict[str, str] = {
    "mpris": CORE_MEDIA_MODE_ID,
    "mouse": BUNDLED_AIR_MOUSE_ID,
    "picture": BUNDLED_PICTURE_CAPTURE_ID,
}

_CORE_KEYS: tuple[str, ...] = (
    "ui_theme",
    "service_enabled",
    "camera_device",
    "mirror_video",
    "show_preview",
    "show_tracking_overlay",
    "frame_width",
    "frame_height",
    "target_fps",
    "camera_format",
    "swipe_sensitivity",
    "volume_sensitivity",
    "volume_step_percent",
    "pose_responsiveness",
    "swipe_cooldown_sec",
    "entry_grace_sec",
    "open_close_window_sec",
    "bottom_edge_guard",
    "require_open_for_motion",
    "preferred_player",
    "fallback_system_volume",
    "experimental_circular_volume",
)

_MOUSE_KEY_MAP: dict[str, str] = {
    "mouse_primary_hand": "primary_hand",
    "mouse_tracking_mode": "tracking_mode",
    "mouse_sensitivity": "sensitivity",
    "mouse_smoothing": "smoothing",
    "mouse_pinch_sensitivity": "pinch_sensitivity",
    "mouse_active_margin": "active_margin",
    "mouse_drag_enabled": "drag_enabled",
}

_PICTURE_KEY_MAP: dict[str, str] = {
    "picture_countdown_sec": "countdown_sec",
    "picture_date_format": "date_format",
}

_VOICE_KEY_MAP: dict[str, str] = {
    "voice_browser": "browser",
    "voice_language": "language",
    "voice_auto_language": "auto_language",
    "voice_whisper_model": "whisper_model",
    "voice_default_music_service": "default_music_service",
    "voice_search_engine": "search_engine",
    "voice_site_shortcuts": "site_shortcuts",
}


@dataclass
class VersionedConfig:
    """Structured v2.0 configuration separating core settings from plugin state."""

    schema_version: int = CONFIG_SCHEMA_VERSION
    core: dict[str, Any] = field(default_factory=dict)
    plugins_enabled: dict[str, bool] = field(default_factory=dict)
    plugins_configs: dict[str, dict[str, Any]] = field(default_factory=dict)
    plugins_grants: dict[str, list[str]] = field(default_factory=dict)
    plugins_installed: dict[str, dict[str, Any]] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "core": dict(self.core),
            "plugins": {
                "enabled": dict(self.plugins_enabled),
                "configs": {k: dict(v) for k, v in self.plugins_configs.items()},
                "grants": {k: list(v) for k, v in self.plugins_grants.items()},
                "installed": {k: dict(v) for k, v in self.plugins_installed.items()},
            },
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "VersionedConfig":
        if not isinstance(raw, Mapping):
            return migrate_v1_dict_to_v2({})
        if raw.get("schema_version") == CONFIG_SCHEMA_VERSION and isinstance(raw.get("core"), Mapping):
            plugins_sec = raw.get("plugins")
            plugins_map = plugins_sec if isinstance(plugins_sec, Mapping) else {}
            enabled = {
                str(k): bool(v)
                for k, v in (plugins_map.get("enabled") or {}).items()
            } if isinstance(plugins_map.get("enabled"), Mapping) else {}
            configs = {
                str(k): dict(v)
                for k, v in (plugins_map.get("configs") or {}).items()
                if isinstance(v, Mapping)
            } if isinstance(plugins_map.get("configs"), Mapping) else {}
            grants = {
                str(k): [str(c) for c in v]
                for k, v in (plugins_map.get("grants") or {}).items()
                if isinstance(v, list)
            } if isinstance(plugins_map.get("grants"), Mapping) else {}
            installed = {
                str(k): dict(v)
                for k, v in (plugins_map.get("installed") or {}).items()
                if isinstance(v, Mapping)
            } if isinstance(plugins_map.get("installed"), Mapping) else {}
            return cls(
                schema_version=CONFIG_SCHEMA_VERSION,
                core=dict(raw["core"]),
                plugins_enabled=enabled,
                plugins_configs=configs,
                plugins_grants=grants,
                plugins_installed=installed,
            )
        return migrate_v1_dict_to_v2(raw)

    def to_legacy_app_config(self) -> AppConfig:
        """Project v2 structured config back to ``AppConfig`` for backward compatibility."""
        flat: dict[str, Any] = {}
        for k in _CORE_KEYS:
            if k in self.core:
                flat[k] = self.core[k]

        active_mode = str(self.core.get("active_mode", CORE_MEDIA_MODE_ID))
        if active_mode == BUNDLED_AIR_MOUSE_ID:
            flat["app_mode"] = "mouse"
        elif active_mode == BUNDLED_PICTURE_CAPTURE_ID:
            flat["app_mode"] = "picture"
        else:
            flat["app_mode"] = "mpris"

        mouse_cfg = self.plugins_configs.get(BUNDLED_AIR_MOUSE_ID, {})
        for v1_k, v2_k in _MOUSE_KEY_MAP.items():
            if v2_k in mouse_cfg:
                flat[v1_k] = mouse_cfg[v2_k]

        pic_cfg = self.plugins_configs.get(BUNDLED_PICTURE_CAPTURE_ID, {})
        for v1_k, v2_k in _PICTURE_KEY_MAP.items():
            if v2_k in pic_cfg:
                flat[v1_k] = pic_cfg[v2_k]

        flat["experimental_voice_search"] = bool(
            self.plugins_enabled.get(BUNDLED_VOICE_ASSISTANT_ID, False)
        )
        voice_cfg = self.plugins_configs.get(BUNDLED_VOICE_ASSISTANT_ID, {})
        for v1_k, v2_k in _VOICE_KEY_MAP.items():
            if v2_k in voice_cfg:
                flat[v1_k] = voice_cfg[v2_k]

        return AppConfig(**flat).clamp()


def migrate_v1_dict_to_v2(raw_v1: Mapping[str, Any]) -> VersionedConfig:
    """Losslessly migrate a flat v1.x ``config.json`` dictionary into ``VersionedConfig`` v2."""
    # Pass through AppConfig clamping first so defaults and bounds remain identical
    defaults = AppConfig()
    valid_v1 = {
        k: v for k, v in raw_v1.items() if hasattr(defaults, k)
    } if isinstance(raw_v1, Mapping) else {}
    try:
        app_cfg = AppConfig(**valid_v1).clamp()
    except TypeError:
        app_cfg = AppConfig().clamp()

    core_section: dict[str, Any] = {k: getattr(app_cfg, k) for k in _CORE_KEYS}
    core_section["active_mode"] = _V1_MODE_TO_V2.get(app_cfg.app_mode, CORE_MEDIA_MODE_ID)

    plugins_enabled: dict[str, bool] = {
        BUNDLED_AIR_MOUSE_ID: app_cfg.app_mode == "mouse",
        BUNDLED_PICTURE_CAPTURE_ID: app_cfg.app_mode == "picture",
        BUNDLED_VOICE_ASSISTANT_ID: bool(app_cfg.experimental_voice_search),
    }

    plugins_configs: dict[str, dict[str, Any]] = {
        BUNDLED_AIR_MOUSE_ID: {
            v2_k: getattr(app_cfg, v1_k) for v1_k, v2_k in _MOUSE_KEY_MAP.items()
        },
        BUNDLED_PICTURE_CAPTURE_ID: {
            v2_k: getattr(app_cfg, v1_k) for v1_k, v2_k in _PICTURE_KEY_MAP.items()
        },
        BUNDLED_VOICE_ASSISTANT_ID: {
            v2_k: getattr(app_cfg, v1_k) for v1_k, v2_k in _VOICE_KEY_MAP.items()
        },
    }

    return VersionedConfig(
        schema_version=CONFIG_SCHEMA_VERSION,
        core=core_section,
        plugins_enabled=plugins_enabled,
        plugins_configs=plugins_configs,
        plugins_grants={},
        plugins_installed={},
    )


def atomic_write_json(path: Path, payload: Mapping[str, Any]) -> Path:
    """Atomically persist JSON using a sibling temp file, fsync, and ``os.replace``."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=str(path.parent),
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, sort_keys=False)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
        return path
    except Exception:
        try:
            if tmp_path.exists():
                tmp_path.unlink()
        except OSError:
            pass
        raise


def load_versioned_config(
    path: Path,
    *,
    write_migrated: bool = False,
) -> tuple[VersionedConfig, bool]:
    """Load a v1.x or v2.0 config file; return ``(config, was_migrated_from_v1)``.

    When ``write_migrated`` is True and a v1.x file is detected, backs up the
    original file to ``<stem>.v1.backup.json`` before atomically writing v2.
    """
    if not path.is_file():
        return migrate_v1_dict_to_v2({}), False

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return migrate_v1_dict_to_v2({}), False

    if not isinstance(raw, Mapping):
        return migrate_v1_dict_to_v2({}), False

    is_v2 = raw.get("schema_version") == CONFIG_SCHEMA_VERSION and isinstance(
        raw.get("core"), Mapping
    )
    cfg = VersionedConfig.from_dict(raw)

    if not is_v2 and write_migrated:
        backup_path = path.with_name(f"{path.stem}.v1.backup{path.suffix}")
        if not backup_path.exists():
            atomic_write_json(backup_path, raw)
        atomic_write_json(path, cfg.to_dict())

    return cfg, (not is_v2)


def save_versioned_config(path: Path, cfg: VersionedConfig) -> Path:
    """Persist ``VersionedConfig`` atomically to ``path``."""
    return atomic_write_json(path, cfg.to_dict())
