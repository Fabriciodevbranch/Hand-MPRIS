"""Internal plugin runtime for Hand-MPRIS v2.0."""

from __future__ import annotations

from hand_mpris.plugin_runtime.config_migration import (
    BUNDLED_AIR_MOUSE_ID,
    BUNDLED_PICTURE_CAPTURE_ID,
    BUNDLED_VOICE_ASSISTANT_ID,
    CONFIG_SCHEMA_VERSION,
    VersionedConfig,
    atomic_write_json,
    load_versioned_config,
    migrate_v1_dict_to_v2,
    save_versioned_config,
)
from hand_mpris.plugin_runtime.context import (
    CapabilityGatedBrowserService,
    CapabilityGatedMediaService,
    ScopedPluginContext,
)
from hand_mpris.plugin_runtime.dependencies import (
    DependencyResolutionError,
    DependencySpec,
    parse_dependency_spec,
    resolve_load_order,
    validate_plugin_dependencies,
)
from hand_mpris.plugin_runtime.discovery import (
    DiscoveryIssue,
    DiscoveryResult,
    discover_plugins,
    discover_plugins_in_dir,
)
from hand_mpris.plugin_runtime.events import EventBus
from hand_mpris.plugin_runtime.installer import (
    InstalledPackageRecord,
    PluginInstallError,
    default_external_plugins_dir,
    install_local_package,
    remove_local_plugin_dir,
)
from hand_mpris.plugin_runtime.loader import PluginLoadError, load_plugin_class
from hand_mpris.plugin_runtime.manager import PluginManager
from hand_mpris.plugin_runtime.manifest import (
    MANIFEST_FILENAME,
    MANIFEST_SCHEMA_VERSION,
    CompatibilityResult,
    ManifestValidationError,
    PluginManifest,
    SemVer,
    load_manifest_file,
    parse_api_version,
    parse_manifest_dict,
    parse_semver,
)
from hand_mpris.plugin_runtime.modes import InteractionModeManager
from hand_mpris.plugin_runtime.permissions import PermissionPolicy
from hand_mpris.plugin_runtime.registry import PluginRecord, PluginRegistry
from hand_mpris.plugin_runtime.vision_hub import VisionPipelineHub, build_vision_frame

__all__ = [
    "BUNDLED_AIR_MOUSE_ID",
    "BUNDLED_PICTURE_CAPTURE_ID",
    "BUNDLED_VOICE_ASSISTANT_ID",
    "CONFIG_SCHEMA_VERSION",
    "CapabilityGatedBrowserService",
    "CapabilityGatedMediaService",
    "CompatibilityResult",
    "DependencyResolutionError",
    "DependencySpec",
    "DiscoveryIssue",
    "DiscoveryResult",
    "EventBus",
    "InstalledPackageRecord",
    "InteractionModeManager",
    "MANIFEST_FILENAME",
    "MANIFEST_SCHEMA_VERSION",
    "ManifestValidationError",
    "PermissionPolicy",
    "PluginInstallError",
    "PluginLoadError",
    "PluginManager",
    "PluginManifest",
    "PluginRecord",
    "PluginRegistry",
    "ScopedPluginContext",
    "SemVer",
    "VersionedConfig",
    "VisionPipelineHub",
    "atomic_write_json",
    "build_vision_frame",
    "default_external_plugins_dir",
    "discover_plugins",
    "discover_plugins_in_dir",
    "install_local_package",
    "load_manifest_file",
    "load_plugin_class",
    "load_versioned_config",
    "migrate_v1_dict_to_v2",
    "parse_api_version",
    "parse_dependency_spec",
    "parse_manifest_dict",
    "parse_semver",
    "remove_local_plugin_dir",
    "resolve_load_order",
    "save_versioned_config",
    "validate_plugin_dependencies",
]
