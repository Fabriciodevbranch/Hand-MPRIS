"""Strongly typed plugin protocols and abstract base classes for Hand-MPRIS."""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from typing import Any, Callable, Mapping, Protocol, runtime_checkable

from hand_mpris_sdk.capabilities import Capability
from hand_mpris_sdk.events import EventHandler, Subscription
from hand_mpris_sdk.models import (
    ActionFeedback,
    ActionSpec,
    ConfigValidationResult,
    HealthStatus,
    InteractionModeSpec,
    MediaCommandResult,
    ModeFrameResult,
    OverlayRenderContext,
    PluginHealth,
    PluginMetadata,
    UIContributionSpec,
    VisionFrame,
)

ActionHandler = Callable[..., Any]


@runtime_checkable
class VisionSubscriber(Protocol):
    """Low-latency consumer of immutable hand-tracking frames."""

    def on_vision_frame(self, frame: VisionFrame) -> Any:
        """Process a single vision frame from the shared core pipeline."""
        ...


@runtime_checkable
class InteractionModeHandler(Protocol):
    """Handler for an exclusive gesture interaction mode registered by core or a plugin."""

    @property
    def mode_spec(self) -> InteractionModeSpec:
        """Return immutable metadata describing this interaction mode."""
        ...

    def on_enter(self) -> None:
        """Called when this mode becomes the active exclusive interaction mode."""
        ...

    def on_vision_frame(self, frame: VisionFrame) -> Any:
        """Consume a vision frame while this mode is active."""
        ...

    def on_exit(self) -> None:
        """Called when leaving this mode; must release held input states and pending timers."""
        ...

    def reset(self) -> None:
        """Reset internal gesture state machines without tearing down the mode."""
        ...


@runtime_checkable
class MediaControlService(Protocol):
    """Capability-gated proxy to core cross-platform media and volume controls."""

    def play(self) -> MediaCommandResult: ...

    def pause(self) -> MediaCommandResult: ...

    def next_track(self) -> MediaCommandResult: ...

    def previous_track(self) -> MediaCommandResult: ...

    def adjust_volume(self, delta_percent: int) -> MediaCommandResult: ...


@runtime_checkable
class BrowserTabService(Protocol):
    """Capability-gated proxy to the core localhost browser bridge and FILO tab manager."""

    @property
    def is_extension_connected(self) -> bool: ...

    def open_url(self, url: str, browser_cmd: str = "") -> tuple[bool, str]: ...

    def close_last_tab(self) -> tuple[bool, str]: ...


@runtime_checkable
class PluginContext(Protocol):
    """Capability-scoped host API provided to a plugin during initialization."""

    @property
    def plugin_id(self) -> str: ...

    @property
    def granted_capabilities(self) -> frozenset[Capability]: ...

    @property
    def config(self) -> Mapping[str, Any]: ...

    @property
    def logger(self) -> logging.Logger: ...

    def has_capability(self, capability: Capability) -> bool: ...

    def require_capability(self, capability: Capability, detail: str = "") -> None: ...

    def subscribe_event(self, topic: str, handler: EventHandler) -> Subscription: ...

    def publish_event(
        self, topic: str, payload: Mapping[str, Any] | None = None
    ) -> None: ...

    def subscribe_vision(
        self,
        handler: VisionSubscriber | Callable[[VisionFrame], Any],
        *,
        include_raw_frame: bool = False,
    ) -> Subscription: ...

    def register_interaction_mode(
        self, handler: InteractionModeHandler
    ) -> Subscription: ...

    def register_action(
        self, spec: ActionSpec, handler: ActionHandler
    ) -> Subscription: ...

    def register_ui_contribution(self, spec: UIContributionSpec) -> Subscription: ...

    def acquire_resource(
        self, resource_key: str, cleanup: Callable[[], None]
    ) -> Subscription: ...

    def emit_action_feedback(self, feedback: ActionFeedback) -> None: ...

    def set_core_gesture_suppression(
        self, suppressed: bool, reason: str = ""
    ) -> None: ...

    def get_media_controller(self) -> MediaControlService: ...

    def get_browser_tab_service(self) -> BrowserTabService: ...


class HandMprisPlugin(ABC):
    """Base contract implemented by all first-party bundled and third-party plugins.

    Lifecycle methods MUST be idempotent wherever practical:
    - ``validate_config`` may be called before ``initialize`` and on live config updates.
    - ``initialize`` receives the capability-scoped ``PluginContext`` without starting
      heavy hardware or background workers.
    - ``activate`` registers subscriptions, modes, actions, UI contributions, and acquires
      runtime resources.
    - ``deactivate`` releases active resources and subscriptions (the runtime also
      deterministically revokes all context-tracked handles).
    - ``shutdown`` performs final teardown before the plugin instance is discarded.
    """

    @property
    @abstractmethod
    def metadata(self) -> PluginMetadata:
        """Return immutable plugin identity and capability metadata."""

    def validate_config(self, config: Mapping[str, Any]) -> ConfigValidationResult:
        """Validate and normalize plugin configuration. Defaults to accepting any mapping."""
        if not isinstance(config, Mapping):
            return ConfigValidationResult.fail("Plugin configuration must be a JSON object")
        return ConfigValidationResult.ok(dict(config))

    def on_config_updated(self, config: Mapping[str, Any]) -> None:
        """Optional hook called when validated configuration changes while active."""

    @abstractmethod
    def initialize(self, context: PluginContext) -> None:
        """Bind host context and perform lightweight setup."""

    @abstractmethod
    def activate(self) -> None:
        """Start processing and register dynamic modes, actions, subscriptions, and UI."""

    @abstractmethod
    def deactivate(self) -> None:
        """Stop processing and release active handles, timers, and subscriptions."""

    @abstractmethod
    def shutdown(self) -> None:
        """Perform final cleanup prior to unloading/disabling."""

    def health(self) -> PluginHealth:
        """Report current operational health."""
        return PluginHealth(status=HealthStatus.HEALTHY, message="OK")
