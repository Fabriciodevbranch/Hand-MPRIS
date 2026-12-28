"""Capability permission policy and boundary enforcement for Hand-MPRIS plugins.

Note on security boundaries:
This module enforces least-privilege capability checks at the public
``PluginContext`` API boundary. It prevents undeclared/ungranted host API
usage by well-behaved plugins, but Python API gating alone is NOT an OS-level
sandbox against malicious arbitrary Python code executing in-process.
"""

from __future__ import annotations

import threading
from typing import Iterable

from hand_mpris_sdk.capabilities import Capability, CapabilityDeniedError


class PermissionPolicy:
    """Tracks declared and granted capabilities per plugin and enforces boundary checks."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._declared: dict[str, frozenset[Capability]] = {}
        self._granted: dict[str, frozenset[Capability]] = {}

    def register_plugin(
        self,
        plugin_id: str,
        declared: Iterable[Capability],
        *,
        granted: Iterable[Capability] | None = None,
        auto_grant_declared: bool = False,
    ) -> frozenset[Capability]:
        """Register a plugin's declared capabilities and compute its effective grant set.

        Effective grants are always intersected with ``declared`` so a plugin can
        never receive capabilities it did not declare in its manifest (preventing
        capability escalation).
        """
        declared_set = frozenset(declared)
        if granted is not None:
            effective = frozenset(granted) & declared_set
        elif auto_grant_declared:
            effective = declared_set
        else:
            effective = frozenset()

        with self._lock:
            self._declared[plugin_id] = declared_set
            self._granted[plugin_id] = effective
        return effective

    def set_grants(
        self, plugin_id: str, grants: Iterable[Capability]
    ) -> frozenset[Capability]:
        """Update granted capabilities for a registered plugin (capped to declared set)."""
        with self._lock:
            declared = self._declared.get(plugin_id, frozenset())
            requested = frozenset(grants)
            undeclared = requested - declared
            if undeclared:
                names = ", ".join(sorted(c.value for c in undeclared))
                raise CapabilityDeniedError(
                    plugin_id,
                    next(iter(undeclared)),
                    f"Cannot grant undeclared capabilities: {names}",
                )
            self._granted[plugin_id] = requested
            return requested

    def revoke_all(self, plugin_id: str) -> None:
        """Revoke all capability grants for a plugin."""
        with self._lock:
            if plugin_id in self._granted:
                self._granted[plugin_id] = frozenset()

    def unregister_plugin(self, plugin_id: str) -> None:
        with self._lock:
            self._declared.pop(plugin_id, None)
            self._granted.pop(plugin_id, None)

    def get_declared(self, plugin_id: str) -> frozenset[Capability]:
        with self._lock:
            return self._declared.get(plugin_id, frozenset())

    def get_granted(self, plugin_id: str) -> frozenset[Capability]:
        with self._lock:
            return self._granted.get(plugin_id, frozenset())

    def has_capability(self, plugin_id: str, capability: Capability) -> bool:
        with self._lock:
            return capability in self._granted.get(plugin_id, frozenset())

    def require(self, plugin_id: str, capability: Capability, detail: str = "") -> None:
        """Raise ``CapabilityDeniedError`` if ``plugin_id`` does not hold ``capability``."""
        if not self.has_capability(plugin_id, capability):
            raise CapabilityDeniedError(plugin_id, capability, detail)
