"""Tests for Phase 4 — Core Browser Bridge & Bundled Voice Assistant plugin."""

from __future__ import annotations

import ast
import time

import numpy as np
import pytest

from hand_mpris.config import AppConfig
from hand_mpris.mpris import ActionResult
from hand_mpris.plugin_runtime.config_migration import (
    BUNDLED_AIR_MOUSE_ID,
    BUNDLED_PICTURE_CAPTURE_ID,
    BUNDLED_VOICE_ASSISTANT_ID,
)
from hand_mpris.plugin_runtime.manager import PluginManager
from hand_mpris.plugins.bundled import BUNDLED_PLUGINS_DIR
from hand_mpris.plugins.bundled.voice_assistant.plugin import (
    CLOSE_TAB_ACTION_ID,
    PLUGIN_ID,
)
from hand_mpris.service import GestureService
from hand_mpris.tab_manager import TabActionResult
from hand_mpris_sdk.events import TOPIC_SERVICE_STATE_CHANGED
from hand_mpris_sdk.models import (
    CORE_MEDIA_MODE_ID,
    HandLandmarkData,
    PluginState,
    VisionFrame,
)


def _one_finger_landmarks() -> tuple[tuple[float, float, float], ...]:
    lm = [(0.5, 0.5, 0.0) for _ in range(21)]
    lm[0] = (0.5, 0.72, 0.0)
    # Index extended upright
    lm[5] = (0.44, 0.56, 0.0)
    lm[6] = (0.44, 0.44, 0.0)
    lm[8] = (0.44, 0.28, 0.0)
    # Middle, ring, pinky curled
    for mcp, pip, tip, dx in ((9, 10, 12, 0.0), (13, 14, 16, 0.06), (17, 18, 20, 0.12)):
        lm[mcp] = (0.5 + dx, 0.56, 0.0)
        lm[pip] = (0.5 + dx, 0.54, 0.0)
        lm[tip] = (0.5 + dx, 0.60, 0.0)
    return tuple(lm)


def test_voice_assistant_plugin_has_no_private_core_imports() -> None:
    plugin_dir = BUNDLED_PLUGINS_DIR / "voice_assistant"
    for py_file in plugin_dir.glob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("hand_mpris."), (
                        f"{py_file.name} imports private core module {alias.name}"
                    )
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                assert not node.module.startswith("hand_mpris."), (
                    f"{py_file.name} imports private core module {node.module}"
                )


def test_core_spotify_web_fallback_works_with_voice_assistant_disabled() -> None:
    """Disabling Voice Assistant must NOT break core Spotify Web Connect fallback."""

    class _NoMprisMedia:
        def pause(self, _pref=""):
            return ActionResult(False, "Pause", "", "No active MPRIS media player found")

        def close(self):
            pass

    class _ConnectedTabManager:
        is_extension_connected = True
        extension_version = "2.0.0"
        has_spotify_web_tab = True

        def __init__(self) -> None:
            self.media_commands: list[str] = []

        def start_bridge(self) -> bool:
            return True

        def stop(self) -> None:
            pass

        def send_media_command(self, cmd: str) -> TabActionResult:
            self.media_commands.append(cmd)
            return TabActionResult(True, "ok", "extension", "Pause → Spotify Web")

    tabs = _ConnectedTabManager()
    svc = GestureService(
        config=AppConfig(
            service_enabled=False,
            app_mode="mpris",
            experimental_voice_search=False,  # Voice Assistant disabled!
        ),
        mpris=_NoMprisMedia(),  # type: ignore[arg-type]
        tab_manager=tabs,  # type: ignore[arg-type]
    )
    try:
        voice_rec = svc.plugin_manager.get_plugin(BUNDLED_VOICE_ASSISTANT_ID)
        assert voice_rec is not None
        assert voice_rec.state != PluginState.ACTIVE
        assert voice_rec.instance is None

        res = svc.trigger_media_action("pause")
        assert res.ok is True
        assert res.player_name == "Spotify Web"
        assert tabs.media_commands == ["pause"]
    finally:
        svc.shutdown()


def test_voice_plugin_uses_public_media_and_browser_contracts_and_lazy_resources() -> None:
    media_calls: list[tuple[str, int | None]] = []
    opened_urls: list[str] = []
    closed_tabs: list[int] = []

    class _FakeMedia:
        def pause(self, _pref=""):
            media_calls.append(("pause", None))
            return ActionResult(True, "Pause", "Spotify", "Pause → Spotify")

        def adjust_volume(self, delta, _pref="", _fb=True):
            media_calls.append(("volume", delta))
            return ActionResult(True, "Volume Up", "PipeWire", "Volume 75%")

    class _FakeTabs:
        is_extension_connected = True

        def open_url(self, url: str, browser_cmd: str = "") -> TabActionResult:
            opened_urls.append(url)
            return TabActionResult(True, "opened", "extension", "Chrome")

        def close_last_tab(self) -> TabActionResult:
            closed_tabs.append(1)
            return TabActionResult(True, "closed", "extension", "Closed app tab")

    pm = PluginManager(
        bundled_dirs=[BUNDLED_PLUGINS_DIR],
        current_platform="linux",
        media_controller=_FakeMedia(),
        tab_manager=_FakeTabs(),
    )
    pm.discover(
        plugin_configs={
            PLUGIN_ID: {
                "auto_language": True,
                "whisper_model": "base",
                "volume_step_percent": 7,
            }
        }
    )

    rec = pm.get_plugin(PLUGIN_ID)
    assert rec is not None and rec.instance is None  # Lazy before activation

    pm.activate(PLUGIN_ID)
    assert rec.state == PluginState.ACTIVE
    inst = rec.instance
    assert inst is not None

    # Inject mock recorder + mock whisper factory to verify lazy preload/unload without downloading models
    preload_calls: list[str] = []
    unload_calls: list[int] = []
    mic_cancelled: list[int] = []

    class _FakeRecorder:
        sample_rate = 16000
        is_recording = False

        def start(self):
            self.is_recording = True
            return True, "Mock Mic"

        def stop(self):
            self.is_recording = False
            return b""

        def cancel(self):
            self.is_recording = False
            mic_cancelled.append(1)

    class _FakeWhisper:
        status_text = "Disabled"

        def preload_async(self, size="base"):
            preload_calls.append(size)
            self.status_text = f"Ready ({size})"

        def unload(self):
            unload_calls.append(1)
            self.status_text = "Disabled"

    inst._recorder = _FakeRecorder()
    inst._whisper = _FakeWhisper()

    # 1. Service start event triggers Whisper preload; service stop unloads Whisper & cancels mic
    pm.event_bus.publish(TOPIC_SERVICE_STATE_CHANGED, {"running": True})
    assert preload_calls == ["base"]
    pm.event_bus.publish(TOPIC_SERVICE_STATE_CHANGED, {"running": False})
    assert len(unload_calls) == 1
    assert len(mic_cancelled) == 1

    # 2. Voice playback & volume commands execute strictly via core MediaControlService
    r_pause = inst.execute_transcript("pause music")
    assert r_pause.ok is True
    r_vol = inst.execute_transcript("volume up")
    assert r_vol.ok is True
    assert media_calls == [("pause", None), ("volume", 7)]

    # 3. Website command & close tab execute strictly via core BrowserTabService
    r_site = inst.execute_transcript("open github.com")
    assert r_site.ok is True
    assert opened_urls == ["https://github.com"]
    ok_close, _ = pm.invoke_action(CLOSE_TAB_ACTION_ID)
    assert ok_close is True and len(closed_tabs) == 1

    # 4. 1-finger start sets core gesture suppression; disabling releases it deterministically!
    for i in range(6):
        pm.vision_hub.publish_frame(
            VisionFrame(
                timestamp=1.0 + i * 0.04,
                hands=(HandLandmarkData(_one_finger_landmarks(), "Right", 0.95),),
            )
        )
    assert pm.is_core_gesture_suppressed is True

    pm.disable(PLUGIN_ID)
    assert rec.state == PluginState.DISABLED
    assert rec.instance is None
    assert pm.is_core_gesture_suppressed is False
    assert pm.vision_hub.subscriber_count == 0
    assert len(unload_calls) >= 2
    pm.shutdown_all()


def test_gesture_service_dynamic_mode_switching_across_bundled_plugins(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify GestureService lazily activates/deactivates bundled plugins across mode transitions."""

    class _FakeMedia:
        def close(self):
            pass

    class _FakeTabs:
        is_extension_connected = False
        extension_version = ""
        has_spotify_web_tab = False

        def start_bridge(self) -> bool:
            return True

        def stop(self) -> None:
            pass

    svc = GestureService(
        config=AppConfig(service_enabled=False, app_mode="mpris", experimental_voice_search=False),
        mpris=_FakeMedia(),  # type: ignore[arg-type]
        tab_manager=_FakeTabs(),  # type: ignore[arg-type]
    )
    try:
        pm = svc.plugin_manager
        # Default mpris mode with voice off: ALL 3 bundled plugins remain inactive & unloaded!
        for pid in (BUNDLED_AIR_MOUSE_ID, BUNDLED_PICTURE_CAPTURE_ID, BUNDLED_VOICE_ASSISTANT_ID):
            rec = pm.get_plugin(pid)
            assert rec is not None
            assert rec.state != PluginState.ACTIVE
            assert rec.instance is None
        assert pm.mode_manager.active_mode_id == CORE_MEDIA_MODE_ID

        # Switch to picture mode -> Picture Capture activates, others remain unloaded
        svc.update_config(AppConfig(app_mode="picture"))
        assert pm.get_plugin(BUNDLED_PICTURE_CAPTURE_ID).state == PluginState.ACTIVE
        assert pm.mode_manager.active_mode_id == BUNDLED_PICTURE_CAPTURE_ID
        assert pm.get_plugin(BUNDLED_AIR_MOUSE_ID).instance is None

        # Switch to mouse mode -> Picture Capture disables, Air-Mouse activates
        svc.update_config(AppConfig(app_mode="mouse"))
        assert pm.get_plugin(BUNDLED_AIR_MOUSE_ID).state == PluginState.ACTIVE
        assert pm.mode_manager.active_mode_id == BUNDLED_AIR_MOUSE_ID
        assert pm.get_plugin(BUNDLED_PICTURE_CAPTURE_ID).state == PluginState.DISABLED
        assert pm.get_plugin(BUNDLED_PICTURE_CAPTURE_ID).instance is None

        # Return to mpris with voice enabled -> Air-Mouse disables, Voice Assistant activates
        svc.update_config(AppConfig(app_mode="mpris", experimental_voice_search=True))
        assert pm.mode_manager.active_mode_id == CORE_MEDIA_MODE_ID
        assert pm.get_plugin(BUNDLED_AIR_MOUSE_ID).state == PluginState.DISABLED
        assert pm.get_plugin(BUNDLED_VOICE_ASSISTANT_ID).state == PluginState.ACTIVE

        # Disable voice -> ALL optional plugins disabled & unloaded, core intact
        svc.update_config(AppConfig(app_mode="mpris", experimental_voice_search=False))
        assert pm.get_plugin(BUNDLED_VOICE_ASSISTANT_ID).state == PluginState.DISABLED
        assert pm.get_plugin(BUNDLED_VOICE_ASSISTANT_ID).instance is None
    finally:
        svc.shutdown()
