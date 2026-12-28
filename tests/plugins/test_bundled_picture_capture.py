"""Tests for Phase 2 — Bundled Picture Capture plugin."""

from __future__ import annotations

import ast
from pathlib import Path

import numpy as np

from hand_mpris.plugin_runtime.manager import PluginManager
from hand_mpris.plugins.bundled import BUNDLED_PLUGINS_DIR
from hand_mpris.plugins.bundled.picture_capture.plugin import (
    CANCEL_COUNTDOWN_ACTION_ID,
    MODE_ID,
    PLUGIN_ID,
    PREVIEW_PATH_ACTION_ID,
)
from hand_mpris_sdk.capabilities import Capability
from hand_mpris_sdk.events import TOPIC_ACTION_EXECUTED
from hand_mpris_sdk.models import (
    CORE_MEDIA_MODE_ID,
    HandLandmarkData,
    OverlayRenderContext,
    PluginState,
    VisionFrame,
)


def _make_hand_landmarks(open_hand: bool) -> tuple[tuple[float, float, float], ...]:
    lm = [(0.5, 0.5, 0.0) for _ in range(21)]
    lm[0] = (0.5, 0.72, 0.0)
    for mcp, pip, tip, dx in (
        (5, 6, 8, -0.08),
        (9, 10, 12, 0.0),
        (13, 14, 16, 0.07),
        (17, 18, 20, 0.13),
    ):
        lm[mcp] = (0.5 + dx, 0.56, 0.0)
        if open_hand:
            lm[pip] = (0.5 + dx, 0.44, 0.0)
            lm[tip] = (0.5 + dx, 0.30, 0.0)
        else:
            lm[pip] = (0.5 + dx, 0.54, 0.0)
            lm[tip] = (0.5 + dx, 0.60, 0.0)
    return tuple(lm)


def _vframe(ts: float, open_hand: bool | None, raw: np.ndarray | None = None) -> VisionFrame:
    hands = ()
    if open_hand is not None:
        hands = (
            HandLandmarkData(
                landmarks=_make_hand_landmarks(open_hand),
                handedness="Right",
                confidence=0.95,
            ),
        )
    return VisionFrame(timestamp=ts, hands=hands, raw_frame=raw)


def test_picture_capture_plugin_has_no_private_core_imports() -> None:
    plugin_dir = BUNDLED_PLUGINS_DIR / "picture_capture"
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


def test_picture_capture_bundled_lifecycle_capture_overlay_and_cleanup(tmp_path: Path) -> None:
    pm = PluginManager(bundled_dirs=[BUNDLED_PLUGINS_DIR], current_platform="linux")
    pm.discover(
        plugin_configs={
            PLUGIN_ID: {
                "countdown_sec": 2,
                "date_format": "yyyy-MM-dd",
                "pose_responsiveness": 1.0,
                "output_base_dir": str(tmp_path),
            }
        }
    )

    rec = pm.get_plugin(PLUGIN_ID)
    assert rec is not None
    assert rec.is_bundled is True
    assert rec.state == PluginState.INSTALLED
    assert set(rec.manifest.capabilities) == {
        Capability.VISION_LANDMARKS_READ,
        Capability.CAMERA_FRAMES_READ,
        Capability.FILESYSTEM_PICTURES_WRITE,
    }

    # Invalid config fails gracefully on activate
    pm.update_plugin_config(PLUGIN_ID, {"countdown_sec": 99})
    failed = pm.activate(PLUGIN_ID)
    assert failed.state == PluginState.FAILED

    # Fix config, recover, and activate
    pm.update_plugin_config(
        PLUGIN_ID,
        {
            "countdown_sec": 2,
            "date_format": "yyyy-MM-dd",
            "pose_responsiveness": 1.0,
            "output_base_dir": str(tmp_path),
        },
    )
    active = pm.recover(PLUGIN_ID, reactivate=True)
    assert active.state == PluginState.ACTIVE
    assert pm.mode_manager.has_mode(MODE_ID)
    assert str(tmp_path) in pm.invoke_action(PREVIEW_PATH_ACTION_ID)

    # Switch into dynamic Picture Capture mode
    pm.mode_manager.switch_mode(MODE_ID)
    assert pm.mode_manager.active_mode_id == MODE_ID

    action_events = []
    pm.event_bus.subscribe(TOPIC_ACTION_EXECUTED, action_events.append)

    raw_img = np.full((120, 160, 3), 180, dtype=np.uint8)
    # 1. Confirm Open hand
    for i in range(3):
        pm.mode_manager.dispatch_vision_frame(_vframe(1.0 + i * 0.05, True, raw_img))
    # 2. Close hand -> starts 2s countdown
    for i in range(3):
        res = pm.mode_manager.dispatch_vision_frame(_vframe(1.20 + i * 0.05, False, raw_img))
    assert res.state == "Countdown"
    assert res.countdown_sec > 0.0

    # Render overlay via registered UI contribution while counting down
    renderers = [c for c in pm.get_ui_contributions("overlay_renderer") if c.plugin_id == PLUGIN_ID]
    assert len(renderers) == 1 and callable(renderers[0].factory)
    rgb_overlay = renderers[0].factory(
        OverlayRenderContext(
            canvas=raw_img.copy(),
            vision_frame=_vframe(1.5, None),
            snapshot=res.snapshot,
        )
    )
    assert rgb_overlay.shape == (120, 160, 3)

    # 3. Drop hand & let countdown elapse -> saves JPEG and emits ActionFeedback!
    res_done = pm.mode_manager.dispatch_vision_frame(_vframe(3.50, None, raw_img))
    assert any(a.ok and a.action == "picture_capture" for a in res_done.actions)
    assert any(e.payload.get("action") == "picture_capture" for e in action_events)
    saved_files = list(tmp_path.rglob("*.jpg"))
    assert len(saved_files) == 1

    # 4. Start another countdown then disable plugin -> countdown cancelled & core.media restored
    for i in range(3):
        pm.mode_manager.dispatch_vision_frame(_vframe(6.0 + i * 0.05, True, raw_img))
    for i in range(3):
        pm.mode_manager.dispatch_vision_frame(_vframe(6.2 + i * 0.05, False, raw_img))
    pm.invoke_action(CANCEL_COUNTDOWN_ACTION_ID)

    pm.disable(PLUGIN_ID)
    assert active.state == PluginState.DISABLED
    assert active.instance is None
    assert pm.mode_manager.active_mode_id == CORE_MEDIA_MODE_ID
    assert not pm.mode_manager.has_mode(MODE_ID)
    assert pm.get_ui_contributions() == []
    pm.shutdown_all()


def test_picture_capture_denies_activation_without_required_capabilities() -> None:
    pm = PluginManager(bundled_dirs=[BUNDLED_PLUGINS_DIR], current_platform="linux")
    pm.discover()
    pm.grant_capabilities(PLUGIN_ID, [Capability.VISION_LANDMARKS_READ])  # Missing camera/fs caps
    rec = pm.activate(PLUGIN_ID)
    assert rec.state == PluginState.FAILED
    assert "camera.frames.read" in rec.error
    pm.shutdown_all()
