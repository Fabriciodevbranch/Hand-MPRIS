"""Plugin registry tracking discovered metadata, lifecycle state, and runtime records."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any

from hand_mpris.plugin_runtime.manifest import CompatibilityResult, PluginManifest
from hand_mpris_sdk.capabilities import Capability
from hand_mpris_sdk.contracts import HandMprisPlugin
from hand_mpris_sdk.models import HealthStatus, PluginHealth, PluginState


@dataclass
class PluginRecord:
    """Mutable runtime record maintained by ``PluginRegistry`` for one plugin."""

    manifest: PluginManifest
    state: PluginState = PluginState.INSTALLED
    enabled: bool = False
    source: str = "external"  # "bundled" or "external"
    compatibility: CompatibilityResult = field(
        default_factory=lambda: CompatibilityResult(compatible=True)
    )
    granted_capabilities: frozenset[Capability] = field(default_factory=frozenset)
    config: dict[str, Any] = field(default_factory=dict)
    instance: HandMprisPlugin | None = None
    initialized: bool = False
    error: str = ""
    last_health: PluginHealth = field(
        default_factory=lambda: PluginHealth(status=HealthStatus.STOPPED, message="Not active")
    )

    @property
    def plugin_id(self) -> str:
        return self.manifest.id

    @property
    def is_bundled(self) -> bool:
        return self.manifest.bundled


class PluginRegistry:
    """Thread-safe registry of discovered plugins enforcing unique IDs and bundled invariants."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._records: dict[str, PluginRecord] = {}

    def register(self, record: PluginRecord) -> None:
        with self._lock:
            if record.plugin_id in self._records:
                raise ValueError(f"Plugin '{record.plugin_id}' is already registered")
            self._records[record.plugin_id] = record

    def upsert(self, record: PluginRecord) -> None:
        with self._lock:
            self._records[record.plugin_id] = record

    def unregister(self, plugin_id: str) -> PluginRecord | None:
        with self._lock:
            rec = self._records.get(plugin_id)
            if rec is None:
                return None
            if rec.is_bundled:
                raise PermissionError(
                    f"Bundled first-party plugin '{plugin_id}' cannot be uninstalled"
                )
            return self._records.pop(plugin_id, None)

    def get(self, plugin_id: str) -> PluginRecord | None:
        with self._lock:
            return self._records.get(plugin_id)

    def require(self, plugin_id: str) -> PluginRecord:
        rec = self.get(plugin_id)
        if rec is None:
            raise KeyError(f"Plugin '{plugin_id}' is not registered")
        return rec

    def list_all(self) -> list[PluginRecord]:
        with self._lock:
            return sorted(self._records.values(), key=lambda r: (not r.is_bundled, r.plugin_id))

    def manifests_map(self) -> dict[str, PluginManifest]:
        with self._lock:
            return {pid: rec.manifest for pid, rec in self._records.items()}

    def __contains__(self, plugin_id: str) -> bool:
        with self._lock:
            return plugin_id in self._records

    def __len__(self) -> int:
        with self._lock:
            return len(self._records)
