"""Discrete event contracts and subscription handles for Hand-MPRIS plugins."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Callable, Mapping

# Standard core event topics (discrete lifecycle, mode, status & action notifications)
TOPIC_PLUGIN_STATE_CHANGED = "plugin.state.changed"
TOPIC_MODE_CHANGED = "core.mode.changed"
TOPIC_SERVICE_STATE_CHANGED = "core.service.state.changed"
TOPIC_ACTION_EXECUTED = "core.action.executed"
TOPIC_MEDIA_STATUS_UPDATED = "core.media.status.updated"
TOPIC_CONFIG_UPDATED = "core.config.updated"


@dataclass(frozen=True)
class PluginEvent:
    """Immutable discrete notification routed through the runtime event bus."""

    topic: str
    source: str
    payload: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))
    timestamp: float = field(default_factory=time.monotonic)

    def __post_init__(self) -> None:
        if not isinstance(self.payload, MappingProxyType):
            object.__setattr__(self, "payload", MappingProxyType(dict(self.payload)))


EventHandler = Callable[[PluginEvent], None]


class Subscription:
    """Idempotent handle representing a registered callback, mode, UI item, or resource."""

    def __init__(self, on_unsubscribe: Callable[[], None], label: str = "") -> None:
        self._lock = threading.Lock()
        self._on_unsubscribe: Callable[[], None] | None = on_unsubscribe
        self._active = True
        self.label = label

    @property
    def active(self) -> bool:
        with self._lock:
            return self._active

    def unsubscribe(self) -> None:
        """Release the underlying registration. Safe to invoke multiple times."""
        with self._lock:
            if not self._active:
                return
            self._active = False
            cb = self._on_unsubscribe
            self._on_unsubscribe = None
        if cb is not None:
            cb()

    def __enter__(self) -> "Subscription":
        return self

    def __exit__(self, *_exc: Any) -> None:
        self.unsubscribe()
