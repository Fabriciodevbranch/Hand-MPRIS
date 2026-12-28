"""Minimal reference plugin validating the Hand-MPRIS v2.0 public SDK contracts.

Notice this plugin imports ONLY ``hand_mpris_sdk`` and Python standard library
modules — never private ``hand_mpris`` internals.
"""

from __future__ import annotations

import threading
from typing import Any, Mapping

from hand_mpris_sdk import (
    ActionSpec,
    Capability,
    ConfigValidationResult,
    HandMprisPlugin,
    HealthStatus,
    InteractionModeSpec,
    PluginContext,
    PluginEvent,
    PluginHealth,
    PluginMetadata,
    TOPIC_MODE_CHANGED,
    UIContributionSpec,
    VisionFrame,
)

PLUGIN_ID = "io.handmpris.example.gesture-telemetry"
EXAMPLE_MODE_ID = "example.telemetry_inspect"
STATS_ACTION_ID = f"{PLUGIN_ID}.get_stats"
TELEMETRY_TOPIC = f"{PLUGIN_ID}.summary"


class _TelemetryInspectMode:
    """Optional exclusive interaction mode demonstrating safe enter/reset/exit."""

    def __init__(self, plugin: "GestureTelemetryPlugin") -> None:
        self._plugin = plugin
        self._spec = InteractionModeSpec(
            mode_id=EXAMPLE_MODE_ID,
            display_name="Telemetry Inspect (Example)",
            description="Passive inspection mode counting frames while active.",
            plugin_id=PLUGIN_ID,
            exclusive=True,
            icon="◎",
        )
        self.active = False
        self.mode_frames = 0
        self.reset_count = 0

    @property
    def mode_spec(self) -> InteractionModeSpec:
        return self._spec

    def on_enter(self) -> None:
        self.active = True

    def on_vision_frame(self, frame: VisionFrame) -> dict[str, Any]:
        self.mode_frames += 1
        return {
            "mode": EXAMPLE_MODE_ID,
            "hand_count": frame.hand_count,
            "mode_frames": self.mode_frames,
        }

    def on_exit(self) -> None:
        self.active = False

    def reset(self) -> None:
        self.reset_count += 1


class GestureTelemetryPlugin(HandMprisPlugin):
    """Minimal SDK v1.0 example plugin tracking local in-memory hand frame telemetry."""

    def __init__(self) -> None:
        self._metadata = PluginMetadata(
            id=PLUGIN_ID,
            name="Gesture Telemetry (Example)",
            version="1.0.0",
            api_version="1.0",
            description="Minimal reference plugin demonstrating Hand-MPRIS SDK v1.0.",
            author="Hand-MPRIS",
            platforms=("linux", "windows"),
            capabilities=(Capability.VISION_LANDMARKS_READ,),
            dependencies=(),
            bundled=False,
            license="MIT",
        )
        self._lock = threading.Lock()
        self._ctx: PluginContext | None = None
        self._active = False
        self._sample_interval = 10
        self._register_mode = True
        self._mode_handler: _TelemetryInspectMode | None = None

        self._frames_seen = 0
        self._frames_with_hands = 0
        self._max_hands_seen = 0
        self._mode_changes_seen = 0
        self._resource_open = False
        self._resource_cleanups = 0

    @property
    def metadata(self) -> PluginMetadata:
        return self._metadata

    def validate_config(self, config: Mapping[str, Any]) -> ConfigValidationResult:
        if not isinstance(config, Mapping):
            return ConfigValidationResult.fail("Configuration must be a mapping")

        errors: list[str] = []
        raw_interval = config.get("sample_interval_frames", 10)
        if isinstance(raw_interval, bool) or not isinstance(raw_interval, int):
            errors.append("'sample_interval_frames' must be an integer")
        elif not (1 <= raw_interval <= 120):
            errors.append("'sample_interval_frames' must be between 1 and 120")

        raw_reg_mode = config.get("register_inspect_mode", True)
        if not isinstance(raw_reg_mode, bool):
            errors.append("'register_inspect_mode' must be a boolean")

        if errors:
            return ConfigValidationResult.fail(*errors)
        return ConfigValidationResult.ok(
            {
                "sample_interval_frames": int(raw_interval),
                "register_inspect_mode": bool(raw_reg_mode),
            }
        )

    def on_config_updated(self, config: Mapping[str, Any]) -> None:
        with self._lock:
            self._sample_interval = int(config.get("sample_interval_frames", 10))
            self._register_mode = bool(config.get("register_inspect_mode", True))

    def initialize(self, context: PluginContext) -> None:
        self._ctx = context
        self.on_config_updated(context.config)

    def activate(self) -> None:
        if self._ctx is None:
            raise RuntimeError("Plugin must be initialized before activate()")
        if self._active:
            return

        self._resource_open = True
        self._ctx.acquire_resource("telemetry_buffer", self._release_buffer)
        self._ctx.subscribe_vision(self._on_vision_frame, include_raw_frame=False)
        self._ctx.subscribe_event(TOPIC_MODE_CHANGED, self._on_mode_changed)
        self._ctx.register_action(
            ActionSpec(
                action_id=STATS_ACTION_ID,
                display_name="Get Gesture Telemetry Stats",
                description="Return local in-memory hand-frame counters.",
                plugin_id=PLUGIN_ID,
            ),
            self.get_stats,
        )
        self._ctx.register_ui_contribution(
            UIContributionSpec(
                contribution_id=f"{PLUGIN_ID}.dashboard_card",
                plugin_id=PLUGIN_ID,
                slot="dashboard_card",
                title="Gesture Telemetry (Example)",
                icon="◎",
                order=200,
                factory=lambda _parent=None: self.get_stats(),
            )
        )
        if self._register_mode:
            self._mode_handler = _TelemetryInspectMode(self)
            self._ctx.register_interaction_mode(self._mode_handler)

        self._active = True

    def deactivate(self) -> None:
        if not self._active:
            return
        self._active = False
        self._mode_handler = None
        self._release_buffer()

    def shutdown(self) -> None:
        self.deactivate()
        self._ctx = None

    def health(self) -> PluginHealth:
        with self._lock:
            status = HealthStatus.HEALTHY if self._active else HealthStatus.STOPPED
            return PluginHealth(
                status=status,
                message="Collecting landmark telemetry" if self._active else "Stopped",
                details={
                    "frames_seen": self._frames_seen,
                    "frames_with_hands": self._frames_with_hands,
                    "resource_open": self._resource_open,
                },
            )

    def get_stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "frames_seen": self._frames_seen,
                "frames_with_hands": self._frames_with_hands,
                "max_hands_seen": self._max_hands_seen,
                "mode_changes_seen": self._mode_changes_seen,
                "resource_open": self._resource_open,
                "resource_cleanups": self._resource_cleanups,
                "mode_frames": self._mode_handler.mode_frames if self._mode_handler else 0,
            }

    def _release_buffer(self) -> None:
        with self._lock:
            if self._resource_open:
                self._resource_open = False
                self._resource_cleanups += 1

    def _on_vision_frame(self, frame: VisionFrame) -> None:
        emit_summary = False
        summary: dict[str, Any] = {}
        with self._lock:
            self._frames_seen += 1
            if frame.hand_count > 0:
                self._frames_with_hands += 1
                if frame.hand_count > self._max_hands_seen:
                    self._max_hands_seen = frame.hand_count
            if self._frames_seen % self._sample_interval == 0:
                emit_summary = True
                summary = {
                    "frames_seen": self._frames_seen,
                    "frames_with_hands": self._frames_with_hands,
                    "max_hands_seen": self._max_hands_seen,
                }
        if emit_summary and self._ctx is not None:
            self._ctx.publish_event(TELEMETRY_TOPIC, summary)

    def _on_mode_changed(self, _event: PluginEvent) -> None:
        with self._lock:
            self._mode_changes_seen += 1
