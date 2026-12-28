"""Tests for PluginManager lifecycle transitions, fault isolation, and interaction modes."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hand_mpris.plugin_runtime.manager import PluginManager
from hand_mpris_sdk.capabilities import Capability
from hand_mpris_sdk.events import TOPIC_MODE_CHANGED, TOPIC_PLUGIN_STATE_CHANGED
from hand_mpris_sdk.models import CORE_MEDIA_MODE_ID, PluginState, VisionFrame


def _write_plugin(
    root: Path,
    folder: str,
    *,
    plugin_id: str,
    code: str,
    bundled: bool = False,
    api_version: str = "1.0",
    platforms: list[str] | None = None,
    capabilities: list[str] | None = None,
    dependencies: list[str] | None = None,
) -> Path:
    pdir = root / folder
    pdir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "schema_version": 1,
        "id": plugin_id,
        "name": folder,
        "version": "1.0.0",
        "api_version": api_version,
        "description": f"Test plugin {plugin_id}",
        "author": "Test",
        "entrypoint": f"{folder}.plugin:TestPlugin",
        "platforms": platforms or ["linux", "windows"],
        "capabilities": capabilities or ["vision.landmarks.read"],
        "dependencies": dependencies or [],
        "bundled": bundled,
    }
    (pdir / "plugin.json").write_text(json.dumps(manifest), encoding="utf-8")
    (pdir / "plugin.py").write_text(code, encoding="utf-8")
    return pdir


_GOOD_PLUGIN_CODE = """
from hand_mpris_sdk import (
    ActionSpec, Capability, HandMprisPlugin, InteractionModeSpec,
    PluginMetadata, UIContributionSpec, VisionFrame,
)

class _Mode:
    def __init__(self, pid):
        self.mode_spec = InteractionModeSpec(
            mode_id="test.custom",
            display_name="Custom Mode",
            description="Test mode",
            plugin_id=pid,
        )
        self.events = []

    def on_enter(self):
        self.events.append("enter")

    def on_vision_frame(self, frame: VisionFrame):
        self.events.append(f"frame:{frame.timestamp}")
        return len(self.events)

    def on_exit(self):
        self.events.append("exit")

    def reset(self):
        self.events.append("reset")

class TestPlugin(HandMprisPlugin):
    cleaned_count = 0

    def __init__(self):
        self._meta = PluginMetadata(
            id="io.example.good",
            name="Good",
            version="1.0.0",
            api_version="1.0",
            description="Good plugin",
            author="Test",
            capabilities=(Capability.VISION_LANDMARKS_READ,),
        )
        self._ctx = None
        self.mode = None
        self.received_events = []
        self.received_frames = []

    @property
    def metadata(self):
        return self._meta

    def initialize(self, context):
        self._ctx = context

    def activate(self):
        self._ctx.acquire_resource("handle", self._on_clean)
        self._ctx.subscribe_event("custom.*", self.received_events.append)
        self._ctx.subscribe_vision(self.received_frames.append)
        self.mode = _Mode(self._ctx.plugin_id)
        self._ctx.register_interaction_mode(self.mode)
        self._ctx.register_action(
            ActionSpec("io.example.good.ping", "Ping", "Ping action", self._ctx.plugin_id),
            lambda: "pong",
        )
        self._ctx.register_ui_contribution(
            UIContributionSpec("io.example.good.tab", self._ctx.plugin_id, "sidebar_tab", "Good Tab")
        )

    def _on_clean(self):
        TestPlugin.cleaned_count += 1

    def deactivate(self):
        pass

    def shutdown(self):
        pass
"""

_FAILING_ACTIVATE_CODE = """
from pathlib import Path
from hand_mpris_sdk import Capability, HandMprisPlugin, PluginMetadata

class TestPlugin(HandMprisPlugin):
    def __init__(self):
        self._meta = PluginMetadata(
            id="io.example.flaky",
            name="Flaky",
            version="1.0.0",
            api_version="1.0",
            description="Fails when configured to fail on activate",
            author="Test",
            capabilities=(Capability.VISION_LANDMARKS_READ,),
        )
        self._ctx = None

    @property
    def metadata(self):
        return self._meta

    def initialize(self, context):
        self._ctx = context

    def activate(self):
        marker = self._ctx.config.get("cleanup_marker")
        self._ctx.acquire_resource("temp", lambda: self._cleanup(marker))
        self._ctx.subscribe_vision(lambda _f: None)
        if self._ctx.config.get("should_fail", True):
            raise RuntimeError("Simulated hardware init failure")

    def _cleanup(self, marker):
        if marker:
            Path(marker).write_text("cleaned", encoding="utf-8")

    def deactivate(self):
        pass

    def shutdown(self):
        pass
"""

_CRASHING_VISION_CODE = """
from hand_mpris_sdk import Capability, HandMprisPlugin, PluginMetadata

class TestPlugin(HandMprisPlugin):
    def __init__(self):
        self._meta = PluginMetadata(
            id="io.example.crashy",
            name="Crashy",
            version="1.0.0",
            api_version="1.0",
            description="Throws on every vision frame",
            author="Test",
            capabilities=(Capability.VISION_LANDMARKS_READ,),
        )
        self._ctx = None

    @property
    def metadata(self):
        return self._meta

    def initialize(self, context):
        self._ctx = context

    def activate(self):
        self._ctx.subscribe_vision(self._boom)

    def _boom(self, _frame):
        raise ValueError("vision frame crash")

    def deactivate(self):
        pass

    def shutdown(self):
        pass
"""


def test_lifecycle_states_idempotency_and_cleanup(tmp_path: Path) -> None:
    ext_dir = tmp_path / "ext"
    bundled_dir = tmp_path / "bundled"
    _write_plugin(ext_dir, "good_plug", plugin_id="io.example.good", code=_GOOD_PLUGIN_CODE)
    _write_plugin(
        bundled_dir,
        "incompat_plug",
        plugin_id="io.handmpris.future",
        code=_GOOD_PLUGIN_CODE,
        bundled=True,
        api_version="9.0",
    )

    pm = PluginManager(
        bundled_dirs=[bundled_dir],
        external_dirs=[ext_dir],
        current_platform="linux",
    )

    state_events = []
    pm.event_bus.subscribe(TOPIC_PLUGIN_STATE_CHANGED, state_events.append)

    records = pm.discover()
    assert len(records) == 2

    # Incompatible plugin cannot be enabled
    incompat = pm.get_plugin("io.handmpris.future")
    assert incompat is not None and incompat.state == PluginState.INCOMPATIBLE
    with pytest.raises(RuntimeError):
        pm.enable("io.handmpris.future")

    # Bundled plugin cannot be uninstalled
    with pytest.raises(PermissionError):
        pm.registry.unregister("io.handmpris.future")

    # External plugin starts INSTALLED; enabling transitions to ENABLED without activating!
    good = pm.get_plugin("io.example.good")
    assert good is not None and good.state == PluginState.INSTALLED
    assert good.instance is None

    pm.grant_capabilities("io.example.good", [Capability.VISION_LANDMARKS_READ])
    pm.enable("io.example.good")
    pm.enable("io.example.good")  # Idempotent
    assert good.state == PluginState.ENABLED
    assert good.instance is None  # Lazy: not loaded/active yet!
    assert pm.vision_hub.subscriber_count == 0

    # Activate transitions to ACTIVE and registers mode, action, UI, subscriptions
    pm.activate("io.example.good")
    pm.activate("io.example.good")  # Idempotent
    assert good.state == PluginState.ACTIVE
    assert pm.vision_hub.subscriber_count == 1
    assert pm.invoke_action("io.example.good.ping") == "pong"
    assert len(pm.get_ui_contributions("sidebar_tab")) == 1
    assert pm.mode_manager.has_mode("test.custom")

    # Switch exclusive mode & verify frame dispatch and clean reset/exit on switch back
    mode_events = []
    pm.event_bus.subscribe(TOPIC_MODE_CHANGED, mode_events.append)
    pm.mode_manager.switch_mode("test.custom")
    assert pm.mode_manager.active_mode_id == "test.custom"
    pm.mode_manager.dispatch_vision_frame(VisionFrame(timestamp=1.0))
    pm.vision_hub.publish_frame(VisionFrame(timestamp=2.0))
    pm.event_bus.publish("custom.hello", {"v": 1})

    inst = good.instance
    assert inst is not None
    assert len(inst.received_frames) == 1
    assert len(inst.received_events) == 1
    assert inst.mode.events == ["enter", "frame:1.0"]

    # Disable plugin while its mode is active -> resets & exits mode, restores core.media, cleans everything!
    pm.disable("io.example.good")
    assert good.state == PluginState.DISABLED
    assert good.instance is None
    assert pm.mode_manager.active_mode_id == CORE_MEDIA_MODE_ID
    assert not pm.mode_manager.has_mode("test.custom")
    assert pm.vision_hub.subscriber_count == 0
    assert len(pm.get_ui_contributions()) == 0
    assert len(pm.list_actions()) == 0
    assert inst.mode.events == ["enter", "frame:1.0", "reset", "exit"]
    assert type(inst).cleaned_count >= 1
    assert any(e.payload["active_mode"] == CORE_MEDIA_MODE_ID for e in mode_events)

    # Core media mode cannot be unregistered
    with pytest.raises(ValueError):
        pm.mode_manager.unregister_mode(CORE_MEDIA_MODE_ID)

    pm.shutdown_all()


def test_activation_failure_cleanup_and_recovery(tmp_path: Path) -> None:
    ext_dir = tmp_path / "ext"
    marker = tmp_path / "cleanup_marker.txt"
    _write_plugin(ext_dir, "flaky_plug", plugin_id="io.example.flaky", code=_FAILING_ACTIVATE_CODE)

    pm = PluginManager(external_dirs=[ext_dir], current_platform="linux")
    pm.discover(
        plugin_configs={
            "io.example.flaky": {"should_fail": True, "cleanup_marker": str(marker)}
        }
    )
    pm.grant_capabilities("io.example.flaky", [Capability.VISION_LANDMARKS_READ])

    # First activation fails gracefully (does NOT raise to crash core) and cleans up handles
    rec = pm.activate("io.example.flaky")
    assert rec.state == PluginState.FAILED
    assert "Simulated hardware init failure" in rec.error
    assert rec.instance is None
    assert pm.vision_hub.subscriber_count == 0
    assert marker.read_text(encoding="utf-8") == "cleaned"

    # Fix configuration and recover cleanly
    pm.update_plugin_config("io.example.flaky", {"should_fail": False, "cleanup_marker": str(marker)})
    recovered = pm.recover("io.example.flaky", reactivate=True)
    assert recovered.state == PluginState.ACTIVE
    assert recovered.error == ""
    assert pm.vision_hub.subscriber_count == 1
    pm.shutdown_all()


def test_repeated_vision_fault_isolates_crashing_plugin(tmp_path: Path) -> None:
    ext_dir = tmp_path / "ext"
    _write_plugin(ext_dir, "crashy_plug", plugin_id="io.example.crashy", code=_CRASHING_VISION_CODE)

    pm = PluginManager(external_dirs=[ext_dir], current_platform="linux")
    pm.discover()
    pm.grant_capabilities("io.example.crashy", [Capability.VISION_LANDMARKS_READ])
    pm.activate("io.example.crashy")

    # Core keeps running while faulty plugin is isolated after hitting fault budget
    for i in range(6):
        pm.vision_hub.publish_frame(VisionFrame(timestamp=float(i)))

    rec = pm.get_plugin("io.example.crashy")
    assert rec is not None
    assert rec.state == PluginState.FAILED
    assert "Vision processing failed repeatedly" in rec.error
    assert pm.vision_hub.subscriber_count == 0
    pm.shutdown_all()
