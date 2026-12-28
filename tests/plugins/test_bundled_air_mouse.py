"""Tests for Phase 3 — Bundled Air-Mouse plugin."""

from __future__ import annotations

import ast

import numpy as np

from hand_mpris.plugin_runtime.manager import PluginManager
from hand_mpris.plugins.bundled import BUNDLED_PLUGINS_DIR
from hand_mpris.plugins.bundled.air_mouse.controller import (
    MouseInputController,
    _MOUSEEVENTF_HWHEEL,
    _MOUSEEVENTF_LEFTDOWN,
    _MOUSEEVENTF_LEFTUP,
    _MOUSEEVENTF_WHEEL,
)
from hand_mpris.plugins.bundled.air_mouse.plugin import (
    MODE_ID,
    PLUGIN_ID,
    PROBE_ACTION_ID,
)
from hand_mpris_sdk.capabilities import Capability
from hand_mpris_sdk.models import (
    CORE_MEDIA_MODE_ID,
    HandLandmarkData,
    OverlayRenderContext,
    PluginState,
    VisionFrame,
)


def _mouse_hand(cx: float, cy: float, pinch: str = "none") -> tuple[tuple[float, float, float], ...]:
    scale = 0.14
    lm = [(cx, cy, 0.0) for _ in range(21)]
    lm[0] = (cx, cy + 0.65 * scale, 0.0)
    lm[5] = (cx - 0.10 * scale, cy - 0.30 * scale, 0.0)
    lm[9] = (cx + 0.05 * scale, cy - 0.35 * scale, 0.0)
    lm[13] = (cx + 0.20 * scale, cy - 0.28 * scale, 0.0)
    lm[17] = (cx + 0.32 * scale, cy - 0.18 * scale, 0.0)
    lm[4] = (cx - 0.55 * scale, cy - 0.10 * scale, 0.0)
    lm[8] = (cx - 0.15 * scale, cy - 1.10 * scale, 0.0)
    lm[12] = (cx + 0.05 * scale, cy - 1.15 * scale, 0.0)
    if pinch == "left":
        lm[4] = (cx - 0.20 * scale, cy - 0.55 * scale, 0.0)
        lm[8] = (cx - 0.18 * scale, cy - 0.56 * scale, 0.0)
    elif pinch == "right":
        lm[4] = (cx + 0.02 * scale, cy - 0.55 * scale, 0.0)
        lm[12] = (cx + 0.04 * scale, cy - 0.56 * scale, 0.0)
    return tuple(lm)


def test_air_mouse_plugin_has_no_private_core_imports() -> None:
    plugin_dir = BUNDLED_PLUGINS_DIR / "air_mouse"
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


def test_air_mouse_dual_hand_scroll_and_guaranteed_button_release_on_deactivate() -> None:
    pm = PluginManager(bundled_dirs=[BUNDLED_PLUGINS_DIR], current_platform="linux")
    pm.discover(
        plugin_configs={
            PLUGIN_ID: {
                "primary_hand": "right",
                "tracking_mode": "relative",
                "smoothing": 0.0,
                "drag_enabled": True,
            }
        }
    )

    rec = pm.get_plugin(PLUGIN_ID)
    assert rec is not None and rec.is_bundled is True
    assert set(rec.manifest.capabilities) == {
        Capability.VISION_LANDMARKS_READ,
        Capability.INPUT_POINTER_CONTROL,
    }

    pm.activate(PLUGIN_ID)
    assert rec.state == PluginState.ACTIVE
    assert pm.mode_manager.has_mode(MODE_ID)
    ok_probe, msg_probe = pm.invoke_action(PROBE_ACTION_ID)
    assert isinstance(ok_probe, bool) and isinstance(msg_probe, str)

    # Inject mock Win32 sender into active MouseInputController so no OS device is required
    sent: list[tuple[int, int, int, int]] = []
    fake_ctrl = MouseInputController(
        win32_sender=lambda dx, dy, flags, data=0: (sent.append((dx, dy, flags, data)), True)[1]
    )
    fake_ctrl._backend = "win32"
    fake_ctrl._tracking_mode = "relative"
    rec.instance._input = fake_ctrl

    pm.mode_manager.switch_mode(MODE_ID)
    assert pm.mode_manager.active_mode_id == MODE_ID

    # 1. Dual-hand secondary pinch scroll emits X & Y scroll wheel events
    for i in range(3):
        right = HandLandmarkData(_mouse_hand(0.60, 0.50), "Right", 0.95)
        left = HandLandmarkData(_mouse_hand(0.25, 0.50, pinch="left"), "Left", 0.95)
        pm.mode_manager.dispatch_vision_frame(VisionFrame(0.10 + i * 0.03, hands=(right, left)))

    right_moved = HandLandmarkData(_mouse_hand(0.75, 0.35), "Right", 0.95)
    left_held = HandLandmarkData(_mouse_hand(0.25, 0.50, pinch="left"), "Left", 0.95)
    scroll_res = pm.mode_manager.dispatch_vision_frame(
        VisionFrame(0.25, hands=(right_moved, left_held))
    )
    assert scroll_res.snapshot.scroll_mode is True
    flags_sent = {c[2] for c in sent}
    assert _MOUSEEVENTF_WHEEL in flags_sent
    assert _MOUSEEVENTF_HWHEEL in flags_sent

    # Render overlay via Air-Mouse plugin UI contribution
    renderers = [c for c in pm.get_ui_contributions("overlay_renderer") if c.plugin_id == PLUGIN_ID]
    assert len(renderers) == 1
    rgb = renderers[0].factory(
        OverlayRenderContext(
            canvas=np.zeros((120, 160, 3), dtype=np.uint8),
            vision_frame=VisionFrame(0.25, hands=(right_moved, left_held)),
            snapshot=scroll_res.snapshot,
        )
    )
    assert rgb.shape == (120, 160, 3)

    # 2. Release secondary pinch, then engage primary LEFT_DOWN drag!
    for i in range(3):
        right = HandLandmarkData(_mouse_hand(0.60, 0.50), "Right", 0.95)
        left = HandLandmarkData(_mouse_hand(0.25, 0.50, pinch="none"), "Left", 0.95)
        pm.mode_manager.dispatch_vision_frame(VisionFrame(0.40 + i * 0.03, hands=(right, left)))

    for i in range(3):
        right_drag = HandLandmarkData(_mouse_hand(0.60, 0.50, pinch="left"), "Right", 0.95)
        pm.mode_manager.dispatch_vision_frame(VisionFrame(0.60 + i * 0.03, hands=(right_drag,)))

    assert sent[-1][2] == _MOUSEEVENTF_LEFTDOWN
    assert fake_ctrl.left_is_down is True

    # 3. Switching mode away or disabling MUST guarantee LEFT_UP is sent immediately!
    pm.disable(PLUGIN_ID)
    assert sent[-1][2] == _MOUSEEVENTF_LEFTUP
    assert fake_ctrl.left_is_down is False
    assert fake_ctrl.is_ready is False
    assert rec.state == PluginState.DISABLED
    assert pm.mode_manager.active_mode_id == CORE_MEDIA_MODE_ID
    pm.shutdown_all()
