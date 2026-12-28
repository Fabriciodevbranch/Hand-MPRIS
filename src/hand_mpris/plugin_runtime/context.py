"""Capability-scoped plugin host context with deterministic resource cleanup."""

from __future__ import annotations

import logging
import threading
from types import MappingProxyType
from typing import Any, Callable, Mapping

from hand_mpris.plugin_runtime.events import EventBus
from hand_mpris.plugin_runtime.modes import InteractionModeManager
from hand_mpris.plugin_runtime.permissions import PermissionPolicy
from hand_mpris.plugin_runtime.vision_hub import VisionPipelineHub
from hand_mpris_sdk.capabilities import Capability, CapabilityDeniedError
from hand_mpris_sdk.contracts import (
    ActionHandler,
    BrowserTabService,
    InteractionModeHandler,
    MediaControlService,
    VisionSubscriber,
)
from hand_mpris_sdk.events import TOPIC_ACTION_EXECUTED, EventHandler, Subscription
from hand_mpris_sdk.models import (
    ActionFeedback,
    ActionSpec,
    MediaCommandResult,
    UIContributionSpec,
    VisionFrame,
)

logger = logging.getLogger(__name__)


class CapabilityGatedMediaService:
    """Proxy wrapping core media controller with per-operation capability checks."""

    def __init__(
        self,
        plugin_id: str,
        permissions: PermissionPolicy,
        media_controller: Any,
        preferred_player_getter: Callable[[], str] | None = None,
        fallback_volume_getter: Callable[[], bool] | None = None,
    ) -> None:
        self._plugin_id = plugin_id
        self._permissions = permissions
        self._media = media_controller
        self._preferred_player = preferred_player_getter or (lambda: "")
        self._fallback_volume = fallback_volume_getter or (lambda: True)

    def _to_result(self, raw: Any, action: str) -> MediaCommandResult:
        if isinstance(raw, MediaCommandResult):
            return raw
        return MediaCommandResult(
            ok=bool(getattr(raw, "ok", False)),
            action=str(getattr(raw, "action", action)),
            target=str(getattr(raw, "player_name", "") or ""),
            detail=str(getattr(raw, "detail", "") or ""),
            volume_level=getattr(raw, "volume_level", None),
        )

    def play(self) -> MediaCommandResult:
        self._permissions.require(self._plugin_id, Capability.MEDIA_PLAYBACK_CONTROL)
        if self._media is None:
            return MediaCommandResult(False, "play", "", "Media controller unavailable")
        return self._to_result(self._media.play(self._preferred_player()), "play")

    def pause(self) -> MediaCommandResult:
        self._permissions.require(self._plugin_id, Capability.MEDIA_PLAYBACK_CONTROL)
        if self._media is None:
            return MediaCommandResult(False, "pause", "", "Media controller unavailable")
        return self._to_result(self._media.pause(self._preferred_player()), "pause")

    def next_track(self) -> MediaCommandResult:
        self._permissions.require(self._plugin_id, Capability.MEDIA_PLAYBACK_CONTROL)
        if self._media is None:
            return MediaCommandResult(False, "next", "", "Media controller unavailable")
        return self._to_result(self._media.next_track(self._preferred_player()), "next")

    def previous_track(self) -> MediaCommandResult:
        self._permissions.require(self._plugin_id, Capability.MEDIA_PLAYBACK_CONTROL)
        if self._media is None:
            return MediaCommandResult(False, "previous", "", "Media controller unavailable")
        return self._to_result(
            self._media.previous_track(self._preferred_player()), "previous"
        )

    def adjust_volume(self, delta_percent: int) -> MediaCommandResult:
        self._permissions.require(self._plugin_id, Capability.MEDIA_VOLUME_CONTROL)
        if self._media is None:
            return MediaCommandResult(False, "volume", "", "Media controller unavailable")
        return self._to_result(
            self._media.adjust_volume(
                int(delta_percent),
                self._preferred_player(),
                self._fallback_volume(),
            ),
            "volume",
        )


class CapabilityGatedBrowserService:
    """Proxy wrapping the core browser tab manager with capability verification."""

    def __init__(
        self,
        plugin_id: str,
        permissions: PermissionPolicy,
        tab_manager: Any,
    ) -> None:
        self._plugin_id = plugin_id
        self._permissions = permissions
        self._tab_manager = tab_manager

    @property
    def is_extension_connected(self) -> bool:
        self._permissions.require(self._plugin_id, Capability.BROWSER_TABS_CONTROL)
        return bool(getattr(self._tab_manager, "is_extension_connected", False))

    def open_url(self, url: str, browser_cmd: str = "") -> tuple[bool, str]:
        self._permissions.require(self._plugin_id, Capability.BROWSER_TABS_CONTROL)
        if self._tab_manager is None:
            return False, "Browser tab service unavailable"
        res = self._tab_manager.open_url(url, browser_cmd=browser_cmd)
        return bool(res.ok), str(res.detail)

    def close_last_tab(self) -> tuple[bool, str]:
        self._permissions.require(self._plugin_id, Capability.BROWSER_TABS_CONTROL)
        if self._tab_manager is None:
            return False, "Browser tab service unavailable"
        res = self._tab_manager.close_last_tab()
        return bool(res.ok), str(res.detail)


class ScopedPluginContext:
    """Per-plugin ``PluginContext`` implementation tracking every registration for cleanup."""

    def __init__(
        self,
        *,
        plugin_id: str,
        permissions: PermissionPolicy,
        event_bus: EventBus,
        vision_hub: VisionPipelineHub,
        mode_manager: InteractionModeManager,
        config: Mapping[str, Any],
        register_action_cb: Callable[[ActionSpec, ActionHandler], Subscription],
        register_ui_cb: Callable[[UIContributionSpec], Subscription],
        media_controller: Any = None,
        tab_manager: Any = None,
        set_core_suppression_cb: Callable[[str, bool, str], None] | None = None,
    ) -> None:
        self._plugin_id = plugin_id
        self._permissions = permissions
        self._event_bus = event_bus
        self._vision_hub = vision_hub
        self._mode_manager = mode_manager
        self._register_action_cb = register_action_cb
        self._register_ui_cb = register_ui_cb
        self._media_controller = media_controller
        self._tab_manager = tab_manager
        self._set_core_suppression_cb = set_core_suppression_cb
        self._logger = logging.getLogger(f"hand_mpris.plugin.{plugin_id}")

        self._lock = threading.Lock()
        self._config: Mapping[str, Any] = MappingProxyType(dict(config))
        self._subscriptions: list[Subscription] = []
        self._revoked = False

    @property
    def plugin_id(self) -> str:
        return self._plugin_id

    @property
    def granted_capabilities(self) -> frozenset[Capability]:
        return self._permissions.get_granted(self._plugin_id)

    @property
    def config(self) -> Mapping[str, Any]:
        with self._lock:
            return self._config

    @property
    def logger(self) -> logging.Logger:
        return self._logger

    def update_config_view(self, new_config: Mapping[str, Any]) -> None:
        with self._lock:
            self._config = MappingProxyType(dict(new_config))

    def has_capability(self, capability: Capability) -> bool:
        return self._permissions.has_capability(self._plugin_id, capability)

    def require_capability(self, capability: Capability, detail: str = "") -> None:
        self._permissions.require(self._plugin_id, capability, detail)

    def _track(self, sub: Subscription) -> Subscription:
        with self._lock:
            if self._revoked:
                sub.unsubscribe()
                raise RuntimeError(f"Plugin context for '{self._plugin_id}' has been revoked")
            self._subscriptions.append(sub)
        return sub

    def subscribe_event(self, topic: str, handler: EventHandler) -> Subscription:
        sub = self._event_bus.subscribe(topic, handler, owner_id=self._plugin_id)
        return self._track(sub)

    def publish_event(
        self, topic: str, payload: Mapping[str, Any] | None = None
    ) -> None:
        self._event_bus.publish(topic, payload or {}, source=self._plugin_id)

    def subscribe_vision(
        self,
        handler: VisionSubscriber | Callable[[VisionFrame], Any],
        *,
        include_raw_frame: bool = False,
    ) -> Subscription:
        self.require_capability(
            Capability.VISION_LANDMARKS_READ,
            "Required to subscribe to the shared vision pipeline",
        )
        if include_raw_frame:
            self.require_capability(
                Capability.CAMERA_FRAMES_READ,
                "Required to access raw camera frames",
            )
        sub = self._vision_hub.subscribe(
            handler,
            owner_id=self._plugin_id,
            include_raw_frame=include_raw_frame,
        )
        return self._track(sub)

    def register_interaction_mode(
        self, handler: InteractionModeHandler
    ) -> Subscription:
        if handler.mode_spec.plugin_id != self._plugin_id:
            raise ValueError(
                f"Interaction mode plugin_id '{handler.mode_spec.plugin_id}' "
                f"does not match owning plugin '{self._plugin_id}'"
            )
        self.require_capability(
            Capability.VISION_LANDMARKS_READ,
            "Interaction modes consume vision frames",
        )
        sub = self._mode_manager.register_mode(handler)
        return self._track(sub)

    def register_action(
        self, spec: ActionSpec, handler: ActionHandler
    ) -> Subscription:
        if spec.plugin_id != self._plugin_id:
            raise ValueError(
                f"Action plugin_id '{spec.plugin_id}' does not match '{self._plugin_id}'"
            )
        sub = self._register_action_cb(spec, handler)
        return self._track(sub)

    def register_ui_contribution(self, spec: UIContributionSpec) -> Subscription:
        if spec.plugin_id != self._plugin_id:
            raise ValueError(
                f"UI contribution plugin_id '{spec.plugin_id}' does not match '{self._plugin_id}'"
            )
        sub = self._register_ui_cb(spec)
        return self._track(sub)

    def acquire_resource(
        self, resource_key: str, cleanup: Callable[[], None]
    ) -> Subscription:
        if not callable(cleanup):
            raise TypeError("Resource cleanup callback must be callable")
        sub = Subscription(cleanup, label=f"resource:{self._plugin_id}:{resource_key}")
        return self._track(sub)

    def emit_action_feedback(self, feedback: ActionFeedback) -> None:
        self._event_bus.publish(
            TOPIC_ACTION_EXECUTED,
            {
                "plugin_id": self._plugin_id,
                "ok": feedback.ok,
                "action": feedback.action,
                "target": feedback.target,
                "detail": feedback.detail,
                "volume_level": feedback.volume_level,
                "volume_backend": feedback.volume_backend,
                "feedback": feedback,
            },
            source=self._plugin_id,
        )

    def set_core_gesture_suppression(
        self, suppressed: bool, reason: str = ""
    ) -> None:
        if self._set_core_suppression_cb is not None:
            self._set_core_suppression_cb(self._plugin_id, bool(suppressed), reason)

    def get_media_controller(self) -> MediaControlService:
        if not (
            self.has_capability(Capability.MEDIA_PLAYBACK_CONTROL)
            or self.has_capability(Capability.MEDIA_VOLUME_CONTROL)
        ):
            raise CapabilityDeniedError(
                self._plugin_id,
                Capability.MEDIA_PLAYBACK_CONTROL,
                "Requires media.playback.control or media.volume.control",
            )
        return CapabilityGatedMediaService(
            plugin_id=self._plugin_id,
            permissions=self._permissions,
            media_controller=self._media_controller,
        )

    def get_browser_tab_service(self) -> BrowserTabService:
        self.require_capability(Capability.BROWSER_TABS_CONTROL)
        return CapabilityGatedBrowserService(
            plugin_id=self._plugin_id,
            permissions=self._permissions,
            tab_manager=self._tab_manager,
        )

    @property
    def active_handle_count(self) -> int:
        with self._lock:
            return sum(1 for s in self._subscriptions if s.active)

    def revoke_all(self, *, mark_revoked: bool = False) -> int:
        """Deterministically release every subscription, mode, action, UI item, and resource."""
        with self._lock:
            subs = list(reversed(self._subscriptions))
            self._subscriptions.clear()
            if mark_revoked:
                self._revoked = True

        released = 0
        for sub in subs:
            if sub.active:
                released += 1
            try:
                sub.unsubscribe()
            except Exception:
                logger.exception(
                    "Cleanup error while revoking handle '%s' for plugin '%s'",
                    sub.label,
                    self._plugin_id,
                )

        # Belt-and-suspenders sweep on core hubs so nothing leaks even on partial failures
        self._event_bus.unsubscribe_owner(self._plugin_id)
        self._vision_hub.unsubscribe_owner(self._plugin_id)
        self._mode_manager.unregister_plugin_modes(self._plugin_id)
        if self._set_core_suppression_cb is not None:
            self._set_core_suppression_cb(self._plugin_id, False, "revoked")
        return released
