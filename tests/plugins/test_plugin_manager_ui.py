"""Headless PySide6 tests for Phase 5 Plugin Manager UI and dynamic window integration."""

from __future__ import annotations

import json
import os
import zipfile
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from hand_mpris.config import VALID_UI_THEMES, AppConfig
from hand_mpris.mpris import MediaTrackStatus, PlayerInfo
from hand_mpris.plugin_runtime.config_migration import (
    BUNDLED_AIR_MOUSE_ID,
    BUNDLED_PICTURE_CAPTURE_ID,
    BUNDLED_VOICE_ASSISTANT_ID,
)
from hand_mpris_sdk.models import PluginState


def _ensure_qapp():
    qt_widgets = pytest.importorskip("PySide6.QtWidgets")
    app = qt_widgets.QApplication.instance()
    if app is None:
        app = qt_widgets.QApplication([])
    return app


def _build_ext_ui_plugin_zip(zip_path: Path) -> Path:
    manifest = {
        "schema_version": 1,
        "id": "com.example.ui-demo",
        "name": "UI Demo Plugin",
        "version": "1.0.0",
        "api_version": "1.0",
        "description": "Contributes a dynamic sidebar tab and dashboard card.",
        "author": "UI Tester",
        "entrypoint": "ui_demo.plugin:UIDemoPlugin",
        "platforms": ["linux", "windows"],
        "capabilities": ["vision.landmarks.read"],
        "dependencies": [],
        "bundled": False,
    }
    code = """
from hand_mpris_sdk import Capability, HandMprisPlugin, PluginMetadata, UIContributionSpec

class UIDemoPlugin(HandMprisPlugin):
    @property
    def metadata(self):
        return PluginMetadata(
            id="com.example.ui-demo",
            name="UI Demo Plugin",
            version="1.0.0",
            api_version="1.0",
            description="Dynamic UI demo",
            author="UI Tester",
            capabilities=(Capability.VISION_LANDMARKS_READ,),
        )

    def initialize(self, context):
        self._ctx = context

    def activate(self):
        self._ctx.register_ui_contribution(
            UIContributionSpec(
                contribution_id="com.example.ui-demo.tab",
                plugin_id="com.example.ui-demo",
                slot="sidebar_tab",
                title="UI Demo",
                icon="★",
                factory=lambda _parent=None: "Hello from dynamic plugin tab!",
            )
        )
        self._ctx.register_ui_contribution(
            UIContributionSpec(
                contribution_id="com.example.ui-demo.card",
                plugin_id="com.example.ui-demo",
                slot="dashboard_card",
                title="UI Demo Card",
                icon="★",
                factory=lambda _parent=None: "Dynamic dashboard status OK",
            )
        )

    def deactivate(self):
        pass

    def shutdown(self):
        pass
"""
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("ui_demo/plugin.json", json.dumps(manifest))
        zf.writestr("ui_demo/plugin.py", code)
    return zip_path


def test_plugin_manager_ui_bundled_controls_and_dynamic_third_party_contributions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ensure_qapp()
    from hand_mpris.ui.window import HandMprisWindow

    class _FakeMedia:
        def list_players(self):
            return [PlayerInfo("org.mpris.MediaPlayer2.spotify", "Spotify", "Playing")]

        def get_media_status(self, _pref="", _fb=True):
            return MediaTrackStatus(player_name="Spotify", playback_status="Playing")

        def close(self):
            pass

    monkeypatch.setattr("hand_mpris.ui.window.create_media_controller", lambda: _FakeMedia())
    monkeypatch.setattr("hand_mpris.ui.window.list_cameras", lambda: [])
    monkeypatch.setattr(
        "hand_mpris.service.default_external_plugins_dir",
        lambda: tmp_path / "ext_plugins",
    )

    cfg_path = tmp_path / "config.json"
    win = HandMprisWindow(config=AppConfig(service_enabled=False), config_path=cfg_path)
    try:
        # Navigate to the Plugins tab
        win._select_tab("plugins")
        assert win._active_tab == "plugins"
        pmw = win._plugin_manager_widget
        assert pmw.core_card is not None

        # All 3 bundled plugins appear in Plugin Manager cards
        for pid in (BUNDLED_AIR_MOUSE_ID, BUNDLED_PICTURE_CAPTURE_ID, BUNDLED_VOICE_ASSISTANT_ID):
            assert pid in pmw._cards

        # Disabling Air-Mouse via Plugin Manager hides its sidebar entry
        pmw.set_plugin_enabled(BUNDLED_AIR_MOUSE_ID, False)
        assert win._service.plugin_manager.get_plugin(BUNDLED_AIR_MOUSE_ID).state == PluginState.DISABLED
        assert win._nav_buttons["mouse"].isHidden() is True

        # Re-enabling Air-Mouse restores its sidebar entry and switches mode
        pmw.set_plugin_enabled(BUNDLED_AIR_MOUSE_ID, True)
        assert win._config.app_mode == "mouse"
        assert win._nav_buttons["mouse"].isHidden() is False
        win._on_return_to_mpris()

        # Install a local third-party .zip plugin & activate it -> dynamic tab & card mount!
        zpath = _build_ext_ui_plugin_zip(tmp_path / "ui-demo.zip")
        installed = pmw.install_from_path(zpath)
        assert installed is not None
        assert "com.example.ui-demo" in pmw._cards

        pmw.set_plugin_enabled("com.example.ui-demo", True)
        assert "com.example.ui-demo.tab" in win._dynamic_tab_buttons
        assert "com.example.ui-demo.card" in win._dynamic_dashboard_cards

        # Select the dynamically registered third-party sidebar tab
        win._select_tab("com.example.ui-demo.tab")
        assert win._active_tab == "com.example.ui-demo.tab"

        # Disable the third-party plugin -> dynamic tab & card removed, returns to Home!
        pmw.set_plugin_enabled("com.example.ui-demo", False)
        assert "com.example.ui-demo.tab" not in win._dynamic_tab_buttons
        assert "com.example.ui-demo.card" not in win._dynamic_dashboard_cards
        assert win._active_tab == "home"

        # Theme switching applies cleanly across all 5 themes with Plugin Manager mounted
        for theme_key in VALID_UI_THEMES:
            win._on_theme_card_clicked(theme_key)
            assert win._config.ui_theme == theme_key

        # Remove third-party plugin cleanly
        assert pmw.remove_plugin("com.example.ui-demo") is True
        assert "com.example.ui-demo" not in pmw._cards
    finally:
        win.close()
