"""Bundled Air-Mouse plugin implementing the public ``HandMprisPlugin`` SDK."""

from __future__ import annotations

import threading
from typing import Any, Callable, Mapping

from hand_mpris_sdk import (
    ActionFeedback,
    ActionSpec,
    Capability,
    ConfigValidationResult,
    HandMprisPlugin,
    HealthStatus,
    InteractionModeSpec,
    ModeFrameResult,
    PluginContext,
    PluginHealth,
    PluginMetadata,
    UIContributionSpec,
    VisionFrame,
)

from .controller import MouseInputController, probe_mouse_backend
from .overlay import render_mouse_overlay
from .tracker import AirMouseConfig, MouseGestureTracker, MouseSnapshot

PLUGIN_ID = "io.handmpris.air-mouse"
MODE_ID = PLUGIN_ID
PROBE_ACTION_ID = f"{PLUGIN_ID}.probe_backend"


class _AirMouseInteractionMode:
    """Exclusive interaction mode handler guaranteeing input release on exit."""

    def __init__(self, plugin: "AirMousePlugin") -> None:
        self._plugin = plugin
        self._spec = InteractionModeSpec(
            mode_id=MODE_ID,
            display_name="Air-Mouse",
            description="Dual-hand virtual mouse with pinch clicks and 2D X/Y scroll.",
            plugin_id=PLUGIN_ID,
            exclusive=True,
            icon="◎",
        )

    @property
    def mode_spec(self) -> InteractionModeSpec:
        return self._spec

    def on_enter(self) -> None:
        self._plugin.reset_tracker()

    def on_vision_frame(self, frame: VisionFrame) -> ModeFrameResult:
        return self._plugin.process_mode_frame(frame)

    def on_exit(self) -> None:
        # Always release held buttons and close virtual pointer device when leaving Air-Mouse
        self._plugin.release_input_and_reset()

    def reset(self) -> None:
        self._plugin.reset_tracker()


class AirMousePlugin(HandMprisPlugin):
    """First-party bundled Air-Mouse plugin built strictly on ``hand_mpris_sdk``."""

    def __init__(
        self,
        input_controller_factory: Callable[[], MouseInputController] | None = None,
    ) -> None:
        self._metadata = PluginMetadata(
            id=PLUGIN_ID,
            name="Air-Mouse",
            version="2.0.0",
            api_version="1.0",
            description=(
                "Control the desktop pointer using hand gestures, pinch clicks, "
                "hold-to-drag, and dual-hand 2D X/Y scrolling."
            ),
            author="Hand-MPRIS",
            platforms=("linux", "windows"),
            capabilities=(
                Capability.VISION_LANDMARKS_READ,
                Capability.INPUT_POINTER_CONTROL,
            ),
            dependencies=(),
            bundled=True,
            license="MIT",
        )
        self._lock = threading.Lock()
        self._ctx: PluginContext | None = None
        self._input_factory = input_controller_factory or MouseInputController
        self._mouse_cfg = AirMouseConfig().clamp()
        self._tracker: MouseGestureTracker | None = None
        self._input: MouseInputController | None = None
        self._active = False

    @property
    def metadata(self) -> PluginMetadata:
        return self._metadata

    @property
    def input_controller(self) -> MouseInputController | None:
        with self._lock:
            return self._input

    @property
    def backend_label(self) -> str:
        with self._lock:
            if self._input is not None:
                return self._input.backend_label
        ok, msg = probe_mouse_backend()
        return msg if ok else f"Unavailable: {msg}"

    def validate_config(self, config: Mapping[str, Any]) -> ConfigValidationResult:
        if not isinstance(config, Mapping):
            return ConfigValidationResult.fail("Air-Mouse config must be a mapping")

        errors: list[str] = []
        raw_hand = str(
            config.get("primary_hand", config.get("mouse_primary_hand", "right"))
        ).strip().lower()
        if raw_hand not in ("right", "left"):
            errors.append("'primary_hand' must be 'right' or 'left'")

        raw_mode = str(
            config.get("tracking_mode", config.get("mouse_tracking_mode", "relative"))
        ).strip().lower()
        if raw_mode not in ("relative", "absolute"):
            errors.append("'tracking_mode' must be 'relative' or 'absolute'")

        def _num(key: str, legacy_key: str, default: float, lo: float, hi: float) -> float:
            val = config.get(key, config.get(legacy_key, default))
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                errors.append(f"'{key}' must be a number in [{lo}, {hi}]")
                return default
            return max(lo, min(hi, float(val)))

        sens = _num("sensitivity", "mouse_sensitivity", 0.55, 0.1, 1.0)
        smooth = _num("smoothing", "mouse_smoothing", 0.55, 0.0, 1.0)
        pinch = _num("pinch_sensitivity", "mouse_pinch_sensitivity", 0.55, 0.1, 1.0)
        margin = _num("active_margin", "mouse_active_margin", 0.15, 0.05, 0.30)

        raw_drag = config.get("drag_enabled", config.get("mouse_drag_enabled", True))
        if not isinstance(raw_drag, bool):
            errors.append("'drag_enabled' must be a boolean")
            drag_val = True
        else:
            drag_val = raw_drag

        if errors:
            return ConfigValidationResult.fail(*errors)

        return ConfigValidationResult.ok(
            {
                "primary_hand": raw_hand,
                "tracking_mode": raw_mode,
                "sensitivity": sens,
                "smoothing": smooth,
                "pinch_sensitivity": pinch,
                "active_margin": margin,
                "drag_enabled": drag_val,
                "frame_width": int(config.get("frame_width", 640)),
                "frame_height": int(config.get("frame_height", 480)),
            }
        )

    def _apply_config_locked(self, config: Mapping[str, Any]) -> None:
        self._mouse_cfg = AirMouseConfig(
            mouse_primary_hand=str(
                config.get("primary_hand", config.get("mouse_primary_hand", "right"))
            ),
            mouse_tracking_mode=str(
                config.get("tracking_mode", config.get("mouse_tracking_mode", "relative"))
            ),
            mouse_sensitivity=float(
                config.get("sensitivity", config.get("mouse_sensitivity", 0.55))
            ),
            mouse_smoothing=float(
                config.get("smoothing", config.get("mouse_smoothing", 0.55))
            ),
            mouse_pinch_sensitivity=float(
                config.get("pinch_sensitivity", config.get("mouse_pinch_sensitivity", 0.55))
            ),
            mouse_active_margin=float(
                config.get("active_margin", config.get("mouse_active_margin", 0.15))
            ),
            mouse_drag_enabled=bool(
                config.get("drag_enabled", config.get("mouse_drag_enabled", True))
            ),
            frame_width=int(config.get("frame_width", 640)),
            frame_height=int(config.get("frame_height", 480)),
        ).clamp()
        if self._tracker is not None:
            self._tracker.update_config(self._mouse_cfg)

    def on_config_updated(self, config: Mapping[str, Any]) -> None:
        with self._lock:
            self._apply_config_locked(config)

    def initialize(self, context: PluginContext) -> None:
        with self._lock:
            self._ctx = context
            self._apply_config_locked(context.config)

    def activate(self) -> None:
        with self._lock:
            if self._ctx is None:
                raise RuntimeError("AirMousePlugin must be initialized before activate()")
            if self._active:
                return
            ctx = self._ctx

        ctx.require_capability(Capability.VISION_LANDMARKS_READ)
        ctx.require_capability(Capability.INPUT_POINTER_CONTROL)

        with self._lock:
            self._tracker = MouseGestureTracker(self._mouse_cfg)
            self._input = self._input_factory()
            self._active = True

        ctx.acquire_resource("virtual_mouse_device", self.release_input_and_reset)
        ctx.register_interaction_mode(_AirMouseInteractionMode(self))
        ctx.register_action(
            ActionSpec(
                action_id=PROBE_ACTION_ID,
                display_name="Probe Virtual Mouse Backend",
                description="Inspect OS virtual mouse availability (uinput/xdotool/Win32).",
                plugin_id=PLUGIN_ID,
            ),
            probe_mouse_backend,
        )
        ctx.register_ui_contribution(
            UIContributionSpec(
                contribution_id=f"{PLUGIN_ID}.sidebar_tab",
                plugin_id=PLUGIN_ID,
                slot="sidebar_tab",
                title="Air-Mouse",
                icon="◎",
                order=20,
            )
        )
        ctx.register_ui_contribution(
            UIContributionSpec(
                contribution_id=f"{PLUGIN_ID}.overlay_renderer",
                plugin_id=PLUGIN_ID,
                slot="overlay_renderer",
                title="Air-Mouse HUD Overlay",
                order=20,
                factory=lambda overlay_ctx: render_mouse_overlay(overlay_ctx),
            )
        )

    def deactivate(self) -> None:
        self.release_input_and_reset()
        with self._lock:
            self._active = False
            self._tracker = None
            self._input = None

    def shutdown(self) -> None:
        self.deactivate()
        with self._lock:
            self._ctx = None

    def reset_tracker(self) -> None:
        with self._lock:
            if self._tracker is not None:
                self._tracker.reset()

    def release_input_and_reset(self) -> None:
        """Deterministically release any held mouse buttons, close OS device, and reset FSM."""
        with self._lock:
            tracker = self._tracker
            inp = self._input
        if tracker is not None:
            tracker.reset()
        if inp is not None:
            inp.close()

    def process_mode_frame(self, frame: VisionFrame) -> ModeFrameResult:
        with self._lock:
            tracker = self._tracker
            inp = self._input
            cfg = self._mouse_cfg
            ctx = self._ctx

        if tracker is None or inp is None:
            return ModeFrameResult(pose_label="Idle", state="Active")

        if ctx is not None:
            ctx.require_capability(Capability.INPUT_POINTER_CONTROL)

        inp.ensure_open(cfg.mouse_tracking_mode)
        snap: MouseSnapshot = tracker.update(frame)

        actions: list[ActionFeedback] = []
        for mev in snap.events:
            emitted, desc = inp.dispatch(mev)
            if emitted and desc:
                fb = ActionFeedback(
                    ok=True,
                    action=mev.event_type.value,
                    target="Mouse",
                    detail=desc,
                )
                actions.append(fb)
                if ctx is not None:
                    ctx.emit_action_feedback(fb)

        return ModeFrameResult(
            pose_label=snap.pose_label,
            state="Active",
            snapshot=snap,
            actions=tuple(actions),
            status_extra={"mouse_backend": inp.backend_label},
        )

    def health(self) -> PluginHealth:
        with self._lock:
            if not self._active:
                return PluginHealth(status=HealthStatus.STOPPED, message="Stopped")
            inp = self._input
            ready = bool(inp and inp.is_ready)
            label = inp.backend_label if inp else "Not initialized"
        ok_probe, probe_msg = probe_mouse_backend()
        status = HealthStatus.HEALTHY if (ready or ok_probe) else HealthStatus.DEGRADED
        return PluginHealth(
            status=status,
            message=label if ready else probe_msg,
            details={"device_open": ready, "backend": label},
        )
