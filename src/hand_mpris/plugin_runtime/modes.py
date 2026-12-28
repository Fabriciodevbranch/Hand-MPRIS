"""Exclusive interaction mode registry and safe state-transition coordinator."""

from __future__ import annotations

import logging
import threading
from typing import Any

from hand_mpris.plugin_runtime.events import EventBus
from hand_mpris_sdk.contracts import InteractionModeHandler
from hand_mpris_sdk.events import TOPIC_MODE_CHANGED, Subscription
from hand_mpris_sdk.models import CORE_MEDIA_MODE_ID, InteractionModeSpec, VisionFrame

logger = logging.getLogger(__name__)


class _CoreMediaPlaceholderHandler:
    """Built-in anchor mode ensuring core media mode is always registered and non-removable."""

    def __init__(self) -> None:
        self._spec = InteractionModeSpec(
            mode_id=CORE_MEDIA_MODE_ID,
            display_name="Media Control",
            description="Built-in gesture-based media playback and volume control.",
            plugin_id="core",
            exclusive=True,
        )

    @property
    def mode_spec(self) -> InteractionModeSpec:
        return self._spec

    def on_enter(self) -> None:
        return

    def on_vision_frame(self, frame: VisionFrame) -> Any:
        return None

    def on_exit(self) -> None:
        return

    def reset(self) -> None:
        return


class InteractionModeManager:
    """Manages exclusive gesture interaction modes with deterministic transitions.

    Invariants:
      - ``core.media`` (core media control) is always available and cannot be removed.
      - Only one exclusive interaction mode is active at any point in time.
      - Switching modes resets and exits the outgoing mode cleanly (releasing held
        input states/timers) before entering the incoming mode, without restarting
        the shared camera or MediaPipe tracker.
      - Unregistering the currently active plugin mode automatically falls back
        to ``core.media``.
    """

    def __init__(
        self,
        event_bus: EventBus | None = None,
        core_handler: InteractionModeHandler | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self._event_bus = event_bus
        self._handlers: dict[str, InteractionModeHandler] = {}
        self._active_mode_id: str = CORE_MEDIA_MODE_ID

        default_handler: InteractionModeHandler = core_handler or _CoreMediaPlaceholderHandler()
        self._handlers[CORE_MEDIA_MODE_ID] = default_handler

    @property
    def active_mode_id(self) -> str:
        with self._lock:
            return self._active_mode_id

    @property
    def active_handler(self) -> InteractionModeHandler:
        with self._lock:
            return self._handlers[self._active_mode_id]

    def list_modes(self) -> list[InteractionModeSpec]:
        with self._lock:
            return [h.mode_spec for h in self._handlers.values()]

    def has_mode(self, mode_id: str) -> bool:
        with self._lock:
            return mode_id in self._handlers

    def register_mode(self, handler: InteractionModeHandler) -> Subscription:
        """Dynamically register a plugin-provided interaction mode."""
        spec = handler.mode_spec
        mode_id = spec.mode_id.strip()
        if not mode_id:
            raise ValueError("Interaction mode_id must be non-empty")
        if mode_id == CORE_MEDIA_MODE_ID:
            raise ValueError(f"Mode id '{CORE_MEDIA_MODE_ID}' is reserved for core")

        with self._lock:
            if mode_id in self._handlers:
                raise ValueError(f"Interaction mode '{mode_id}' is already registered")
            self._handlers[mode_id] = handler

        def _unregister() -> None:
            self.unregister_mode(mode_id)

        return Subscription(_unregister, label=f"mode:{spec.plugin_id}:{mode_id}")

    def unregister_mode(self, mode_id: str) -> bool:
        """Unregister a dynamic mode; falls back to core media mode if currently active."""
        if mode_id == CORE_MEDIA_MODE_ID:
            raise ValueError("Core media interaction mode cannot be unregistered")

        fallback_needed = False
        with self._lock:
            if mode_id not in self._handlers:
                return False
            fallback_needed = self._active_mode_id == mode_id

        if fallback_needed:
            self.switch_mode(CORE_MEDIA_MODE_ID)

        with self._lock:
            removed = self._handlers.pop(mode_id, None)
        return removed is not None

    def unregister_plugin_modes(self, plugin_id: str) -> int:
        """Unregister all modes owned by ``plugin_id``."""
        with self._lock:
            mode_ids = [
                mid
                for mid, h in self._handlers.items()
                if mid != CORE_MEDIA_MODE_ID and h.mode_spec.plugin_id == plugin_id
            ]
        count = 0
        for mid in mode_ids:
            if self.unregister_mode(mid):
                count += 1
        return count

    def switch_mode(self, mode_id: str) -> InteractionModeSpec:
        """Atomically switch exclusive interaction mode, resetting and exiting the old one."""
        with self._lock:
            if mode_id not in self._handlers:
                raise KeyError(f"Interaction mode '{mode_id}' is not registered")
            prev_id = self._active_mode_id
            if prev_id == mode_id:
                return self._handlers[mode_id].mode_spec

            prev_handler = self._handlers[prev_id]
            next_handler = self._handlers[mode_id]

            try:
                prev_handler.reset()
            except Exception:
                logger.exception("Error resetting outgoing mode '%s'", prev_id)
            try:
                prev_handler.on_exit()
            except Exception:
                logger.exception("Error exiting outgoing mode '%s'", prev_id)

            try:
                next_handler.on_enter()
            except Exception:
                logger.exception(
                    "Error entering mode '%s'; reverting to '%s'",
                    mode_id,
                    CORE_MEDIA_MODE_ID,
                )
                self._active_mode_id = CORE_MEDIA_MODE_ID
                try:
                    self._handlers[CORE_MEDIA_MODE_ID].on_enter()
                except Exception:
                    pass
                raise

            self._active_mode_id = mode_id
            next_spec = next_handler.mode_spec

        if self._event_bus is not None:
            self._event_bus.publish(
                TOPIC_MODE_CHANGED,
                {
                    "previous_mode": prev_id,
                    "active_mode": mode_id,
                    "plugin_id": next_spec.plugin_id,
                },
                source="core.modes",
            )
        return next_spec

    def reset_active_mode(self) -> None:
        with self._lock:
            handler = self._handlers[self._active_mode_id]
        try:
            handler.reset()
        except Exception:
            logger.exception("Failed resetting active mode '%s'", self._active_mode_id)

    def dispatch_vision_frame(self, frame: VisionFrame) -> Any:
        """Route a vision frame to the currently active exclusive interaction mode."""
        with self._lock:
            mode_id = self._active_mode_id
            handler = self._handlers[mode_id]
        try:
            return handler.on_vision_frame(frame)
        except Exception:
            logger.exception(
                "Active interaction mode '%s' failed while processing frame; reverting to core",
                mode_id,
            )
            if mode_id != CORE_MEDIA_MODE_ID:
                self.switch_mode(CORE_MEDIA_MODE_ID)
            return None
