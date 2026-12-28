"""Thread-safe discrete event bus for Hand-MPRIS core and plugin notifications."""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from typing import Any, Mapping

from hand_mpris_sdk.events import EventHandler, PluginEvent, Subscription

logger = logging.getLogger(__name__)


@dataclass
class _ListenerEntry:
    owner_id: str
    topic_pattern: str
    handler: EventHandler


def _topic_matches(pattern: str, topic: str) -> bool:
    if pattern == "*" or pattern == topic:
        return True
    if pattern.endswith(".*"):
        prefix = pattern[:-1]  # keeps trailing '.'
        return topic.startswith(prefix)
    return False


class EventBus:
    """Discrete publish/subscribe bus with owner-scoped cleanup and fault isolation.

    High-frequency vision frames MUST NOT be routed through ``EventBus``; use
    ``VisionPipelineHub`` instead.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._listeners: list[_ListenerEntry] = []

    def subscribe(
        self,
        topic_pattern: str,
        handler: EventHandler,
        *,
        owner_id: str = "core",
    ) -> Subscription:
        """Subscribe ``handler`` to ``topic_pattern`` (exact, ``prefix.*``, or ``*``)."""
        pattern = str(topic_pattern or "").strip()
        if not pattern:
            raise ValueError("Event topic pattern must be non-empty")
        entry = _ListenerEntry(owner_id=owner_id, topic_pattern=pattern, handler=handler)
        with self._lock:
            self._listeners.append(entry)

        def _remove() -> None:
            with self._lock:
                try:
                    self._listeners.remove(entry)
                except ValueError:
                    pass

        return Subscription(_remove, label=f"event:{owner_id}:{pattern}")

    def unsubscribe_owner(self, owner_id: str) -> int:
        """Remove all subscriptions registered by ``owner_id``; return removed count."""
        with self._lock:
            before = len(self._listeners)
            self._listeners = [e for e in self._listeners if e.owner_id != owner_id]
            return before - len(self._listeners)

    def publish(
        self,
        topic: str,
        payload: Mapping[str, Any] | None = None,
        *,
        source: str = "core",
    ) -> PluginEvent:
        """Publish a discrete event synchronously to matching listeners with fault isolation."""
        event = PluginEvent(topic=topic, source=source, payload=payload or {})
        with self._lock:
            targets = [e for e in self._listeners if _topic_matches(e.topic_pattern, topic)]

        for entry in targets:
            try:
                entry.handler(event)
            except Exception:
                logger.exception(
                    "Event listener for owner '%s' failed on topic '%s'",
                    entry.owner_id,
                    topic,
                )
        return event

    @property
    def subscriber_count(self) -> int:
        with self._lock:
            return len(self._listeners)
