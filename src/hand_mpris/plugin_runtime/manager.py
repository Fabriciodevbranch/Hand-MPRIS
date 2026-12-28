"""Central PluginManager orchestrating discovery, lifecycle, fault isolation, and cleanup."""

from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

from hand_mpris.platform_info import get_os_family, trim_process_memory
from hand_mpris.plugin_runtime.context import ScopedPluginContext
from hand_mpris.plugin_runtime.dependencies import (
    DependencyResolutionError,
    resolve_load_order,
    validate_plugin_dependencies,
)
from hand_mpris.plugin_runtime.discovery import DiscoveryIssue, discover_plugins
from hand_mpris.plugin_runtime.events import EventBus
from hand_mpris.plugin_runtime.installer import (
    InstalledPackageRecord,
    PluginInstallError,
    default_external_plugins_dir,
    install_local_package,
    remove_local_plugin_dir,
)
from hand_mpris.plugin_runtime.loader import PluginLoadError, load_plugin_class
from hand_mpris.plugin_runtime.manifest import PluginManifest
from hand_mpris.plugin_runtime.modes import InteractionModeManager
from hand_mpris.plugin_runtime.permissions import PermissionPolicy
from hand_mpris.plugin_runtime.registry import PluginRecord, PluginRegistry
from hand_mpris.plugin_runtime.vision_hub import VisionPipelineHub
from hand_mpris_sdk import SDK_API_VERSION
from hand_mpris_sdk.capabilities import Capability
from hand_mpris_sdk.contracts import ActionHandler
from hand_mpris_sdk.events import TOPIC_PLUGIN_STATE_CHANGED, Subscription
from hand_mpris_sdk.models import (
    ActionSpec,
    HealthStatus,
    PluginHealth,
    PluginState,
    UIContributionSpec,
)

logger = logging.getLogger(__name__)


class PluginManager:
    """Lifecycle manager for bundled first-party and external third-party plugins.

    Guarantees:
      - Discovery is purely static (never imports plugin Python code).
      - Clear separation between INSTALLED, ENABLED, ACTIVE, DISABLED, FAILED,
        and INCOMPATIBLE states.
      - Idempotent lifecycle methods (enable/activate/deactivate/disable/shutdown).
      - Plugin failures are isolated, cleaned up deterministically, and never
        terminate core functionality.
    """

    def __init__(
        self,
        *,
        bundled_dirs: Sequence[Path] = (),
        external_dirs: Sequence[Path] = (),
        host_api_version: str = SDK_API_VERSION,
        current_platform: str | None = None,
        event_bus: EventBus | None = None,
        vision_hub: VisionPipelineHub | None = None,
        mode_manager: InteractionModeManager | None = None,
        permissions: PermissionPolicy | None = None,
        media_controller: Any = None,
        tab_manager: Any = None,
    ) -> None:
        self._lock = threading.RLock()
        self._bundled_dirs = tuple(bundled_dirs)
        self._external_dirs = tuple(external_dirs)
        self._host_api_version = host_api_version
        self._platform = (current_platform or get_os_family()).strip().lower()

        self.event_bus = event_bus or EventBus()
        self.permissions = permissions or PermissionPolicy()
        self.vision_hub = vision_hub or VisionPipelineHub(
            on_subscriber_fault=self._on_vision_subscriber_fault
        )
        self.mode_manager = mode_manager or InteractionModeManager(event_bus=self.event_bus)
        self.registry = PluginRegistry()

        self._media_controller = media_controller
        self._tab_manager = tab_manager
        self._contexts: dict[str, ScopedPluginContext] = {}
        self._actions: dict[str, tuple[ActionSpec, ActionHandler]] = {}
        self._ui_contributions: dict[str, UIContributionSpec] = {}
        self._discovery_issues: list[DiscoveryIssue] = []
        self._core_suppression_holders: dict[str, str] = {}
        self._installed_packages: dict[str, InstalledPackageRecord] = {}

    @property
    def is_core_gesture_suppressed(self) -> bool:
        with self._lock:
            return bool(self._core_suppression_holders)

    def _set_core_suppression(self, plugin_id: str, suppressed: bool, reason: str = "") -> None:
        with self._lock:
            if suppressed:
                self._core_suppression_holders[plugin_id] = reason or "plugin"
            else:
                self._core_suppression_holders.pop(plugin_id, None)

    @property
    def discovery_issues(self) -> tuple[DiscoveryIssue, ...]:
        with self._lock:
            return tuple(self._discovery_issues)

    def _emit_state_change(
        self, plugin_id: str, old_state: PluginState, new_state: PluginState, error: str = ""
    ) -> None:
        if old_state == new_state and not error:
            return
        self.event_bus.publish(
            TOPIC_PLUGIN_STATE_CHANGED,
            {
                "plugin_id": plugin_id,
                "previous_state": old_state.value,
                "state": new_state.value,
                "error": error,
            },
            source="core.plugin_manager",
        )

    def _register_action(self, spec: ActionSpec, handler: ActionHandler) -> Subscription:
        with self._lock:
            if spec.action_id in self._actions:
                raise ValueError(f"Action '{spec.action_id}' is already registered")
            self._actions[spec.action_id] = (spec, handler)

        def _remove() -> None:
            with self._lock:
                self._actions.pop(spec.action_id, None)

        return Subscription(_remove, label=f"action:{spec.plugin_id}:{spec.action_id}")

    def _register_ui_contribution(self, spec: UIContributionSpec) -> Subscription:
        with self._lock:
            if spec.contribution_id in self._ui_contributions:
                raise ValueError(
                    f"UI contribution '{spec.contribution_id}' is already registered"
                )
            self._ui_contributions[spec.contribution_id] = spec

        def _remove() -> None:
            with self._lock:
                self._ui_contributions.pop(spec.contribution_id, None)

        return Subscription(_remove, label=f"ui:{spec.plugin_id}:{spec.contribution_id}")

    def register_manifest(
        self,
        manifest: PluginManifest,
        *,
        config: Mapping[str, Any] | None = None,
        granted_capabilities: Iterable[Capability] | None = None,
        auto_grant_declared: bool | None = None,
    ) -> PluginRecord:
        """Register a pre-parsed ``PluginManifest`` into the registry without importing code."""
        compat = manifest.check_compatibility(
            host_api_version=self._host_api_version,
            current_platform=self._platform,
        )
        auto_grant = manifest.bundled if auto_grant_declared is None else auto_grant_declared
        effective_grants = self.permissions.register_plugin(
            manifest.id,
            manifest.capabilities,
            granted=granted_capabilities,
            auto_grant_declared=auto_grant,
        )
        state = PluginState.INSTALLED if compat.compatible else PluginState.INCOMPATIBLE
        err = "; ".join(compat.reasons) if not compat.compatible else ""
        record = PluginRecord(
            manifest=manifest,
            state=state,
            enabled=False,
            source="bundled" if manifest.bundled else "external",
            compatibility=compat,
            granted_capabilities=effective_grants,
            config=dict(config or {}),
            error=err,
            last_health=PluginHealth(
                status=HealthStatus.STOPPED if compat.compatible else HealthStatus.UNHEALTHY,
                message=err or "Installed",
            ),
        )
        with self._lock:
            self.registry.register(record)
        return record

    def discover(
        self,
        *,
        plugin_configs: Mapping[str, Mapping[str, Any]] | None = None,
        plugin_grants: Mapping[str, Iterable[Capability]] | None = None,
    ) -> list[PluginRecord]:
        """Statically scan bundled & external plugin directories without importing plugin code."""
        result = discover_plugins(
            bundled_dirs=self._bundled_dirs,
            external_dirs=self._external_dirs,
        )
        configs_map = plugin_configs or {}
        grants_map = plugin_grants or {}
        discovered: list[PluginRecord] = []

        with self._lock:
            self._discovery_issues = list(result.issues)
            for manifest in result.manifests:
                if manifest.id in self.registry:
                    discovered.append(self.registry.require(manifest.id))
                    continue
                rec = self.register_manifest(
                    manifest,
                    config=configs_map.get(manifest.id),
                    granted_capabilities=grants_map.get(manifest.id),
                )
                discovered.append(rec)
        return discovered

    def grant_capabilities(
        self, plugin_id: str, capabilities: Iterable[Capability]
    ) -> frozenset[Capability]:
        """Grant a subset (or all) of a plugin's declared capabilities."""
        with self._lock:
            rec = self.registry.require(plugin_id)
            updated = self.permissions.set_grants(plugin_id, capabilities)
            rec.granted_capabilities = updated
            return updated

    def enable(self, plugin_id: str) -> PluginRecord:
        """Validate compatibility, dependencies, and config, transitioning to ``ENABLED``.

        Note: Enabling a plugin does NOT activate gesture processing until
        ``activate(plugin_id)`` is called.
        """
        with self._lock:
            rec = self.registry.require(plugin_id)
            if rec.state == PluginState.INCOMPATIBLE:
                raise RuntimeError(
                    f"Cannot enable incompatible plugin '{plugin_id}': {rec.error}"
                )
            if rec.state in (PluginState.ENABLED, PluginState.ACTIVE):
                return rec
            if rec.state == PluginState.FAILED:
                raise RuntimeError(
                    f"Plugin '{plugin_id}' is in FAILED state; call recover() or disable() first"
                )

            # Validate dependency graph before enabling
            manifests = self.registry.manifests_map()
            compatible_ids = {
                r.plugin_id
                for r in self.registry.list_all()
                if r.state != PluginState.INCOMPATIBLE
            }
            try:
                dep_order = validate_plugin_dependencies(
                    plugin_id, manifests, available_ids=compatible_ids
                )
            except DependencyResolutionError as exc:
                rec.error = str(exc)
                raise

            # Ensure all dependencies are enabled first
            for dep_id in dep_order:
                dep_rec = self.registry.require(dep_id)
                if not dep_rec.enabled:
                    self.enable(dep_id)

            old_state = rec.state
            rec.enabled = True
            rec.error = ""
            rec.state = PluginState.ENABLED
            rec.last_health = PluginHealth(status=HealthStatus.STOPPED, message="Enabled (idle)")

        self._emit_state_change(plugin_id, old_state, PluginState.ENABLED)
        return rec

    def activate(self, plugin_id: str) -> PluginRecord:
        """Lazily load, validate config, initialize, and activate an enabled plugin.

        On any failure during load/initialize/activate, all acquired handles are
        deterministically revoked, the plugin is marked ``FAILED`` with the error
        message, and the core application remains unaffected.
        """
        with self._lock:
            rec = self.registry.require(plugin_id)
            if rec.state == PluginState.ACTIVE:
                return rec
            if rec.state == PluginState.INCOMPATIBLE:
                raise RuntimeError(
                    f"Cannot activate incompatible plugin '{plugin_id}': {rec.error}"
                )
            if not rec.enabled:
                self.enable(plugin_id)

            # Activate dependencies first
            manifests = self.registry.manifests_map()
            dep_order = validate_plugin_dependencies(plugin_id, manifests)
            for dep_id in dep_order:
                dep_rec = self.registry.require(dep_id)
                if dep_rec.state != PluginState.ACTIVE:
                    dep_activated = self.activate(dep_id)
                    if dep_activated.state != PluginState.ACTIVE:
                        return self._mark_failed_locked(
                            rec,
                            f"Dependency '{dep_id}' failed to activate: {dep_activated.error}",
                        )

            old_state = rec.state
            try:
                if rec.instance is None:
                    plugin_cls = load_plugin_class(rec.manifest)
                    rec.instance = plugin_cls()

                validation = rec.instance.validate_config(rec.config)
                if not validation.valid:
                    raise ValueError(
                        "Invalid plugin configuration: " + "; ".join(validation.errors)
                    )
                if validation.normalized:
                    rec.config = dict(validation.normalized)

                ctx = self._contexts.get(plugin_id)
                if ctx is None:
                    ctx = ScopedPluginContext(
                        plugin_id=plugin_id,
                        permissions=self.permissions,
                        event_bus=self.event_bus,
                        vision_hub=self.vision_hub,
                        mode_manager=self.mode_manager,
                        config=rec.config,
                        register_action_cb=self._register_action,
                        register_ui_cb=self._register_ui_contribution,
                        media_controller=self._media_controller,
                        tab_manager=self._tab_manager,
                        set_core_suppression_cb=self._set_core_suppression,
                    )
                    self._contexts[plugin_id] = ctx
                else:
                    ctx.update_config_view(rec.config)

                if not rec.initialized:
                    rec.instance.initialize(ctx)
                    rec.initialized = True

                rec.instance.activate()
                rec.state = PluginState.ACTIVE
                rec.error = ""
                rec.last_health = self._safe_health(rec)
            except Exception as exc:
                logger.exception("Plugin '%s' activation failed", plugin_id)
                return self._mark_failed_locked(rec, str(exc))

        self._emit_state_change(plugin_id, old_state, PluginState.ACTIVE)
        return rec

    def deactivate(self, plugin_id: str) -> PluginRecord:
        """Idempotently deactivate an active plugin and deterministically revoke all handles."""
        with self._lock:
            rec = self.registry.require(plugin_id)
            if rec.state != PluginState.ACTIVE:
                return rec
            old_state = rec.state

            # Deactivate any active dependents first
            for other in self.registry.list_all():
                if other.plugin_id == plugin_id or other.state != PluginState.ACTIVE:
                    continue
                if any(
                    d.split(">=")[0].split("<=")[0].split("==")[0].split("!=")[0].split(">")[0].split("<")[0].strip()
                    == plugin_id
                    for d in other.manifest.dependencies
                ):
                    self.deactivate(other.plugin_id)

            if rec.instance is not None:
                try:
                    rec.instance.deactivate()
                except Exception:
                    logger.exception("Plugin '%s' raised during deactivate()", plugin_id)

            ctx = self._contexts.get(plugin_id)
            if ctx is not None:
                ctx.revoke_all(mark_revoked=False)

            rec.state = PluginState.ENABLED if rec.enabled else PluginState.DISABLED
            rec.last_health = PluginHealth(status=HealthStatus.STOPPED, message="Deactivated")

        self._emit_state_change(plugin_id, old_state, rec.state)
        return rec

    def disable(self, plugin_id: str) -> PluginRecord:
        """Deactivate, shut down, revoke all handles, and drop instance references."""
        with self._lock:
            rec = self.registry.require(plugin_id)
            if rec.state == PluginState.INCOMPATIBLE:
                return rec
            old_state = rec.state

            if rec.state == PluginState.ACTIVE:
                self.deactivate(plugin_id)

            ctx = self._contexts.pop(plugin_id, None)
            if ctx is not None:
                ctx.revoke_all(mark_revoked=True)

            if rec.instance is not None:
                try:
                    rec.instance.shutdown()
                except Exception:
                    logger.exception("Plugin '%s' raised during shutdown()", plugin_id)
                rec.instance = None
                rec.initialized = False

            rec.enabled = False
            rec.error = ""
            rec.state = PluginState.DISABLED
            rec.last_health = PluginHealth(status=HealthStatus.STOPPED, message="Disabled")

        trim_process_memory()
        self._emit_state_change(plugin_id, old_state, PluginState.DISABLED)
        return rec

    def recover(self, plugin_id: str, *, reactivate: bool = True) -> PluginRecord:
        """Clear a ``FAILED`` plugin state and optionally retry activation."""
        with self._lock:
            rec = self.registry.require(plugin_id)
            if rec.state != PluginState.FAILED:
                return rec
            old_state = rec.state
            self._cleanup_failed_instance_locked(rec)
            rec.error = ""
            rec.state = PluginState.ENABLED if rec.enabled else PluginState.DISABLED
            rec.last_health = PluginHealth(status=HealthStatus.STOPPED, message="Recovered")

        self._emit_state_change(plugin_id, old_state, rec.state)
        if reactivate and rec.enabled:
            return self.activate(plugin_id)
        return rec

    def update_plugin_config(
        self, plugin_id: str, new_config: Mapping[str, Any]
    ) -> PluginRecord:
        """Validate and apply updated configuration for a plugin."""
        with self._lock:
            rec = self.registry.require(plugin_id)
            normalized = dict(new_config)
            if rec.instance is not None:
                res = rec.instance.validate_config(normalized)
                if not res.valid:
                    raise ValueError(
                        "Invalid plugin configuration: " + "; ".join(res.errors)
                    )
                if res.normalized:
                    normalized = dict(res.normalized)
            rec.config = normalized
            ctx = self._contexts.get(plugin_id)
            if ctx is not None:
                ctx.update_config_view(rec.config)
            if rec.state == PluginState.ACTIVE and rec.instance is not None:
                rec.instance.on_config_updated(ctx.config if ctx is not None else rec.config)
            return rec

    def shutdown_all(self) -> None:
        """Deactivate and shut down all plugins cleanly in reverse dependency order."""
        with self._lock:
            records = self.registry.list_all()
            manifests = {r.plugin_id: r.manifest for r in records if r.state != PluginState.INCOMPATIBLE}
            try:
                order = list(reversed(resolve_load_order(manifests)))
            except DependencyResolutionError:
                order = [r.plugin_id for r in records]

            for pid in order:
                rec = self.registry.get(pid)
                if rec is None:
                    continue
                if rec.state == PluginState.ACTIVE:
                    self.deactivate(pid)
                ctx = self._contexts.pop(pid, None)
                if ctx is not None:
                    ctx.revoke_all(mark_revoked=True)
                if rec.instance is not None:
                    try:
                        rec.instance.shutdown()
                    except Exception:
                        logger.exception("Plugin '%s' raised during shutdown_all()", pid)
                    rec.instance = None
                    rec.initialized = False
        trim_process_memory()

    def invoke_action(self, action_id: str, *args: Any, **kwargs: Any) -> Any:
        """Invoke a registered plugin action by its unique ``action_id``."""
        with self._lock:
            entry = self._actions.get(action_id)
        if entry is None:
            raise KeyError(f"Action '{action_id}' is not registered")
        _spec, handler = entry
        return handler(*args, **kwargs)

    def list_actions(self) -> list[ActionSpec]:
        with self._lock:
            return [spec for spec, _ in self._actions.values()]

    def get_ui_contributions(self, slot: str | None = None) -> list[UIContributionSpec]:
        """Return active UI contributions (optionally filtered by ``slot``), sorted by order."""
        with self._lock:
            items = list(self._ui_contributions.values())
        if slot is not None:
            items = [item for item in items if item.slot == slot]
        return sorted(items, key=lambda item: (item.order, item.title))

    def list_plugins(self) -> list[PluginRecord]:
        return self.registry.list_all()

    def get_plugin(self, plugin_id: str) -> PluginRecord | None:
        return self.registry.get(plugin_id)

    @property
    def primary_external_dir(self) -> Path:
        if self._external_dirs:
            return self._external_dirs[0]
        return default_external_plugins_dir()

    def get_installed_package(self, plugin_id: str) -> InstalledPackageRecord | None:
        with self._lock:
            return self._installed_packages.get(plugin_id)

    def install_plugin_package(
        self,
        source_path: Path,
        *,
        replace: bool = False,
        grant_declared_capabilities: bool = False,
    ) -> PluginRecord:
        """Install or update a local third-party plugin ``.zip`` or folder safely."""
        with self._lock:
            bundled_ids = {r.plugin_id for r in self.registry.list_all() if r.is_bundled}
            existing_ids = {r.plugin_id for r in self.registry.list_all() if not r.is_bundled}
            ext_dir = self.primary_external_dir

        manifest, pkg_rec = install_local_package(
            source_path,
            ext_dir,
            reserved_ids=bundled_ids,
            existing_ids=existing_ids,
            replace=replace,
        )

        with self._lock:
            old_rec = self.registry.get(manifest.id)
            was_active = False
            preserved_config: dict[str, Any] = {}
            preserved_grants: frozenset[Capability] = frozenset()
            if old_rec is not None:
                if old_rec.is_bundled:
                    raise PermissionError(
                        f"Cannot replace bundled first-party plugin '{manifest.id}'"
                    )
                was_active = old_rec.state == PluginState.ACTIVE
                preserved_config = dict(old_rec.config)
                preserved_grants = old_rec.granted_capabilities
                self.disable(manifest.id)
                self.registry.unregister(manifest.id)
                self.permissions.unregister_plugin(manifest.id)

            grants: Iterable[Capability] | None = None
            if grant_declared_capabilities:
                grants = manifest.capabilities
            elif preserved_grants:
                grants = preserved_grants & frozenset(manifest.capabilities)

            new_rec = self.register_manifest(
                manifest,
                config=preserved_config,
                granted_capabilities=grants,
                auto_grant_declared=grant_declared_capabilities,
            )
            self._installed_packages[manifest.id] = pkg_rec
            if ext_dir not in self._external_dirs:
                self._external_dirs = (*self._external_dirs, ext_dir)

        self._emit_state_change(manifest.id, PluginState.DISABLED, new_rec.state)
        if was_active and new_rec.compatibility.compatible:
            return self.activate(manifest.id)
        return new_rec

    def update_plugin_package(
        self,
        source_path: Path,
        *,
        grant_declared_capabilities: bool = False,
    ) -> PluginRecord:
        """Update an existing local third-party plugin package in place."""
        return self.install_plugin_package(
            source_path,
            replace=True,
            grant_declared_capabilities=grant_declared_capabilities,
        )

    def remove_plugin(self, plugin_id: str) -> None:
        """Disable, unregister, and remove a third-party external plugin from disk."""
        with self._lock:
            rec = self.registry.require(plugin_id)
            if rec.is_bundled:
                raise PermissionError(
                    f"Bundled first-party plugin '{plugin_id}' cannot be uninstalled"
                )
            old_state = rec.state
            source_dir = rec.manifest.source_dir
            ext_dir = self.primary_external_dir

            if rec.state in (PluginState.ACTIVE, PluginState.ENABLED, PluginState.FAILED):
                self.disable(plugin_id)
            self.registry.unregister(plugin_id)
            self.permissions.unregister_plugin(plugin_id)
            self._installed_packages.pop(plugin_id, None)

            if source_dir is not None and source_dir.exists():
                for candidate_root in (ext_dir, *self._external_dirs):
                    try:
                        source_dir.resolve().relative_to(candidate_root.resolve())
                        remove_local_plugin_dir(source_dir, candidate_root)
                        break
                    except ValueError:
                        continue

        self._emit_state_change(plugin_id, old_state, PluginState.DISABLED)

    def health_report(self) -> dict[str, PluginHealth]:
        report: dict[str, PluginHealth] = {}
        for rec in self.registry.list_all():
            if rec.state == PluginState.ACTIVE and rec.instance is not None:
                rec.last_health = self._safe_health(rec)
            report[rec.plugin_id] = rec.last_health
        return report

    def _safe_health(self, rec: PluginRecord) -> PluginHealth:
        if rec.instance is None:
            return PluginHealth(status=HealthStatus.STOPPED, message="Not loaded")
        try:
            return rec.instance.health()
        except Exception as exc:
            return PluginHealth(
                status=HealthStatus.UNHEALTHY,
                message=f"health() raised: {exc}",
            )

    def _cleanup_failed_instance_locked(self, rec: PluginRecord) -> None:
        ctx = self._contexts.pop(rec.plugin_id, None)
        if ctx is not None:
            ctx.revoke_all(mark_revoked=True)
        if rec.instance is not None:
            try:
                rec.instance.deactivate()
            except Exception:
                pass
            try:
                rec.instance.shutdown()
            except Exception:
                pass
            rec.instance = None
            rec.initialized = False

    def _mark_failed_locked(self, rec: PluginRecord, error_msg: str) -> PluginRecord:
        old_state = rec.state
        self._cleanup_failed_instance_locked(rec)
        rec.state = PluginState.FAILED
        rec.error = error_msg
        rec.last_health = PluginHealth(status=HealthStatus.UNHEALTHY, message=error_msg)
        self._emit_state_change(rec.plugin_id, old_state, PluginState.FAILED, error=error_msg)
        return rec

    def _on_vision_subscriber_fault(self, plugin_id: str, exc: Exception) -> None:
        with self._lock:
            rec = self.registry.get(plugin_id)
            if rec is None or rec.state != PluginState.ACTIVE:
                return
            self._mark_failed_locked(rec, f"Vision processing failed repeatedly: {exc}")
