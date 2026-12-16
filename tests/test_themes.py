"""Unit tests for v1.0.0 multi-theme config and Qt QSS theme generation."""

from __future__ import annotations

from pathlib import Path

from hand_mpris.config import VALID_UI_THEMES, AppConfig
from hand_mpris.ui.themes import THEME_OPTIONS, build_stylesheet, get_theme


def test_ui_theme_default_and_persistence(tmp_path: Path) -> None:
    assert AppConfig().ui_theme == "lavender"
    assert set(VALID_UI_THEMES) == {"lavender", "pink", "blue", "olive", "dark"}
    assert [k for k, _ in THEME_OPTIONS] == ["lavender", "pink", "blue", "olive", "dark"]

    for theme_key in VALID_UI_THEMES:
        cfg_file = tmp_path / f"cfg_{theme_key}.json"
        cfg = AppConfig(ui_theme=theme_key)
        cfg.save(cfg_file)
        loaded = AppConfig.load(cfg_file)
        assert loaded.ui_theme == theme_key

    # Unknown theme falls back cleanly to default lavender
    invalid = AppConfig(ui_theme="neon-green").clamp()
    assert invalid.ui_theme == "lavender"


def test_all_five_themes_generate_valid_qss() -> None:
    for key in VALID_UI_THEMES:
        spec = get_theme(key)
        assert spec.key == key
        qss = build_stylesheet(key)
        assert "QMainWindow" in qss
        assert "QFrame#sidebarRail" in qss
        assert "QFrame#dashCard" in qss
        assert spec.window_bg in qss
        assert spec.accent in qss
        assert spec.accent_alt in qss
        assert len(spec.overlay_skeleton_bgr) == 3

    assert get_theme("dark").is_dark is True
    assert get_theme("lavender").is_dark is False
    assert get_theme("pink").is_dark is False
    assert get_theme("blue").is_dark is False
    assert get_theme("olive").is_dark is False
    assert "Olive" in get_theme("olive").label
