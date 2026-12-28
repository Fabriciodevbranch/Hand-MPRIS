"""End-to-end validation of the Phase 1 minimal example plugin and GestureService hook."""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pytest

from hand_mpris.config import AppConfig
from hand_mpris.plugin_runtime.manager import PluginManager
from hand_mpris.service import GestureService
from hand_mpris.tracker import DetectedHand, HandFrame
from hand_mpris_sdk.capabilities import Capability
from hand_mpris_sdk.models import CORE_MEDIA_MODE_ID, HealthStatus, PluginState

EXAMPLES_DIR = (
    Path(__file__).resolve().parents[2]
    / "src"
    / "hand_mpris"
    / "plugins"
    / "examples"
)
EXAMPLE_ID = "io.handmpris.example.gesture-telemetry"
EXAMPLE_MODE_ID = "example.telemetry_inspect"
STATS_ACTION_ID = f"{EXAMPLE_ID}.get_stats"
TELEMETRY_TOPIC = f"{EXAMPLE_ID}.summary"


def test_example_plugin_full_lifecycle_and_service_integration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pm = PluginManager(external_dirs=[EXAMPLES_DIR], current_platform="linux")
    discovered = pm.discover(
        plugin_configs={EXAMPLE_ID: {"sample_interval_frames": 2, "register_inspect_mode": True}}
    )
    assert any(r.plugin_id == EXAMPLE_ID for r in discovered)

    rec = pm.get_plugin(EXAMPLE_ID)
    assert rec is not None
    assert rec.state == PluginState.INSTALLED
    assert rec.instance is None

    # Config validation rejects out-of-range sample_interval_frames on activate
    pm.grant_capabilities(EXAMPLE_ID, [Capability.VISION_LANDMARKS_READ])
    pm.update_plugin_config(EXAMPLE_ID, {"sample_interval_frames": 999})
    failed_rec = pm.activate(EXAMPLE_ID)
    assert failed_rec.state == PluginState.FAILED
    assert "between 1 and 120" in failed_rec.error

    # Fix config, recover, and activate cleanly
    pm.update_plugin_config(EXAMPLE_ID, {"sample_interval_frames": 2, "register_inspect_mode": True})
    active_rec = pm.recover(EXAMPLE_ID, reactivate=True)
    assert active_rec.state == PluginState.ACTIVE
    assert pm.vision_hub.subscriber_count == 1
    assert pm.mode_manager.has_mode(EXAMPLE_MODE_ID)
    assert len(pm.get_ui_contributions("dashboard_card")) == 1

    telemetry_events = []
    pm.event_bus.subscribe(TELEMETRY_TOPIC, telemetry_events.append)

    # Wire into GestureService with mocked camera + tracker and run briefly
    dummy_lm = tuple((0.5, 0.5, 0.0) for _ in range(21))

    class _FakeMedia:
        def close(self):
            pass

    class _FakeCamera:
        def __init__(self, *a, **kw):
            self.active_device_path = "/dev/video-mock"
            self.active_pixel_format = "MJPG"

        def open(self):
            return "/dev/video-mock"

        def read(self):
            return np.zeros((240, 320, 3), dtype=np.uint8)

        def release(self):
            pass

    class _FakeTracker:
        def process(self, _frame, timestamp=None, mirrored=True):
            return HandFrame(
                timestamp=timestamp or time.monotonic(),
                landmarks=dummy_lm,
                handedness="Right",
                confidence=0.92,
                hands=(DetectedHand(landmarks=dummy_lm, handedness="Right", confidence=0.92),),
            )

        def close(self):
            pass

    monkeypatch.setattr("hand_mpris.service.CameraCapture", _FakeCamera)
    monkeypatch.setattr("hand_mpris.service.HandTracker", _FakeTracker)

    service = GestureService(
        config=AppConfig(service_enabled=False, show_preview=False, target_fps=60),
        mpris=_FakeMedia(),
        plugin_manager=pm,
    )
    try:
        pm.mode_manager.switch_mode(EXAMPLE_MODE_ID)
        assert pm.mode_manager.active_mode_id == EXAMPLE_MODE_ID

        service.start()
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            stats = pm.invoke_action(STATS_ACTION_ID)
            if stats["frames_seen"] >= 4 and len(telemetry_events) >= 1:
                break
            time.sleep(0.02)
        service.stop()

        stats = pm.invoke_action(STATS_ACTION_ID)
        assert stats["frames_seen"] >= 4
        assert stats["frames_with_hands"] >= 4
        assert stats["max_hands_seen"] == 1
        assert stats["mode_changes_seen"] >= 1
        assert stats["resource_open"] is True
        assert len(telemetry_events) >= 1

        health = pm.health_report()[EXAMPLE_ID]
        assert health.status == HealthStatus.HEALTHY

        # Disabling releases all resources, unregisters mode/actions/UI, and restores core.media
        inst_ref = active_rec.instance
        assert inst_ref is not None
        pm.disable(EXAMPLE_ID)
        assert active_rec.state == PluginState.DISABLED
        assert active_rec.instance is None
        assert pm.vision_hub.subscriber_count == 0
        assert pm.mode_manager.active_mode_id == CORE_MEDIA_MODE_ID
        assert not pm.mode_manager.has_mode(EXAMPLE_MODE_ID)
        assert pm.get_ui_contributions() == []
        assert inst_ref.get_stats()["resource_open"] is False
        assert inst_ref.get_stats()["resource_cleanups"] == 1
    finally:
        service.shutdown()


def test_core_gesture_service_works_with_all_plugins_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Primary success criterion: core remains fully functional when every plugin is disabled."""
    pm = PluginManager(external_dirs=[EXAMPLES_DIR], current_platform="linux")
    pm.discover()
    for rec in pm.list_plugins():
        pm.disable(rec.plugin_id)
    assert pm.vision_hub.subscriber_count == 0
    assert pm.mode_manager.active_mode_id == CORE_MEDIA_MODE_ID

    actions_received = []

    class _FakeMedia:
        def play(self, _pref=""):
            return type("R", (), {"ok": True, "action": "Play", "player_name": "Mock", "detail": "Play -> Mock"})()

        def close(self):
            pass

    class _FakeCamera:
        def __init__(self, *a, **kw):
            self.active_device_path = "/dev/video-mock"
            self.active_pixel_format = "MJPG"

        def open(self):
            return "/dev/video-mock"

        def read(self):
            return np.zeros((240, 320, 3), dtype=np.uint8)

        def release(self):
            pass

    class _FakeTracker:
        def process(self, _frame, timestamp=None, mirrored=True):
            return HandFrame(timestamp=timestamp or time.monotonic(), landmarks=None)

        def close(self):
            pass

    monkeypatch.setattr("hand_mpris.service.CameraCapture", _FakeCamera)
    monkeypatch.setattr("hand_mpris.service.HandTracker", _FakeTracker)

    svc = GestureService(
        config=AppConfig(service_enabled=False, show_preview=False),
        mpris=_FakeMedia(),
        on_action=lambda _e, r: actions_received.append(r),
        plugin_manager=pm,
    )
    try:
        svc.start()
        time.sleep(0.08)
        res = svc.trigger_media_action("play")
        assert res.ok is True
        assert len(actions_received) == 1
        svc.stop()
    finally:
        svc.shutdown()
