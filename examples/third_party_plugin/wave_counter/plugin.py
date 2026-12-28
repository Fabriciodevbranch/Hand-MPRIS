"""Standalone third-party example plugin using ONLY ``hand_mpris_sdk``."""

from __future__ import annotations

import threading
from typing import Any, Mapping

from hand_mpris_sdk import (
    ActionFeedback,
    ActionSpec,
    Capability,
    ConfigValidationResult,
    HandMprisPlugin,
    HealthStatus,
    PluginContext,
    PluginHealth,
    PluginMetadata,
    UIContributionSpec,
    VisionFrame,
    compute_palm_metrics,
)

PLUGIN_ID = "com.example.wave-counter"
STATS_ACTION_ID = f"{PLUGIN_ID}.stats"
WAVE_TOPIC = f"{PLUGIN_ID}.wave"


class WaveCounterPlugin(HandMprisPlugin):
    """Counts horizontal hand reversals ("waves") in the shared vision stream."""

    def __init__(self) -> None:
        self._metadata = PluginMetadata(
            id=PLUGIN_ID,
            name="Wave Counter",
            version="1.0.0",
            api_version="1.0",
            description="Counts horizontal hand waves using Hand-MPRIS SDK v1.0.",
            author="Community Example",
            platforms=("linux", "windows"),
            capabilities=(Capability.VISION_LANDMARKS_READ,),
            dependencies=(),
            bundled=False,
            license="MIT",
        )
        self._lock = threading.Lock()
        self._ctx: PluginContext | None = None
        self._active = False
        self._threshold_palm = 0.35
        self._anchor_x: float | None = None
        self._last_dir: int = 0
        self._waves = 0
        self._frames = 0
        self._cleaned = False

    @property
    def metadata(self) -> PluginMetadata:
        return self._metadata

    def validate_config(self, config: Mapping[str, Any]) -> ConfigValidationResult:
        if not isinstance(config, Mapping):
            return ConfigValidationResult.fail("Config must be a JSON object")
        raw = config.get("threshold_palm_units", 0.35)
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            return ConfigValidationResult.fail("'threshold_palm_units' must be a number")
        val = float(raw)
        if not (0.1 <= val <= 2.0):
            return ConfigValidationResult.fail("'threshold_palm_units' must be between 0.1 and 2.0")
        return ConfigValidationResult.ok({"threshold_palm_units": val})

    def on_config_updated(self, config: Mapping[str, Any]) -> None:
        with self._lock:
            self._threshold_palm = float(config.get("threshold_palm_units", 0.35))

    def initialize(self, context: PluginContext) -> None:
        with self._lock:
            self._ctx = context
            self._threshold_palm = float(context.config.get("threshold_palm_units", 0.35))

    def activate(self) -> None:
        with self._lock:
            if self._ctx is None:
                raise RuntimeError("WaveCounterPlugin must be initialized before activate()")
            if self._active:
                return
            ctx = self._ctx
            self._active = True
            self._cleaned = False

        ctx.acquire_resource("wave_state", self._reset_state)
        ctx.subscribe_vision(self._on_frame, include_raw_frame=False)
        ctx.register_action(
            ActionSpec(
                action_id=STATS_ACTION_ID,
                display_name="Wave Counter Stats",
                description="Return total waves and frames observed.",
                plugin_id=PLUGIN_ID,
            ),
            self.get_stats,
        )
        ctx.register_ui_contribution(
            UIContributionSpec(
                contribution_id=f"{PLUGIN_ID}.card",
                plugin_id=PLUGIN_ID,
                slot="dashboard_card",
                title="Wave Counter",
                icon="👋",
                order=250,
                factory=lambda _parent=None: f"Waves detected: {self.get_stats()['waves']}",
            )
        )

    def _reset_state(self) -> None:
        with self._lock:
            self._anchor_x = None
            self._last_dir = 0
            self._cleaned = True

    def deactivate(self) -> None:
        self._reset_state()
        with self._lock:
            self._active = False

    def shutdown(self) -> None:
        self.deactivate()
        with self._lock:
            self._ctx = None

    def get_stats(self) -> dict[str, Any]:
        with self._lock:
            return {
                "waves": self._waves,
                "frames": self._frames,
                "cleaned": self._cleaned,
            }

    def _on_frame(self, frame: VisionFrame) -> None:
        primary = frame.primary_hand
        if primary is None or len(primary.landmarks) < 21:
            with self._lock:
                self._anchor_x = None
                self._last_dir = 0
                self._frames += 1
            return

        (cx, _cy), palm_size = compute_palm_metrics(primary.landmarks)
        wave_fired = False
        wave_total = 0

        with self._lock:
            self._frames += 1
            if self._anchor_x is None:
                self._anchor_x = cx
                return
            ndx = (cx - self._anchor_x) / palm_size
            if abs(ndx) >= self._threshold_palm:
                direction = 1 if ndx > 0 else -1
                if self._last_dir != 0 and direction != self._last_dir:
                    self._waves += 1
                    wave_fired = True
                    wave_total = self._waves
                self._last_dir = direction
                self._anchor_x = cx
            ctx = self._ctx

        if wave_fired and ctx is not None:
            ctx.publish_event(WAVE_TOPIC, {"waves": wave_total, "timestamp": frame.timestamp})
            ctx.emit_action_feedback(
                ActionFeedback(
                    ok=True,
                    action="wave_detected",
                    target="Wave Counter",
                    detail=f"Wave #{wave_total} detected",
                )
            )

    def health(self) -> PluginHealth:
        with self._lock:
            return PluginHealth(
                status=HealthStatus.HEALTHY if self._active else HealthStatus.STOPPED,
                message=f"{self._waves} waves counted" if self._active else "Stopped",
                details={"waves": self._waves, "frames": self._frames},
            )
