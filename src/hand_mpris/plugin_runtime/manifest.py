"""Versioned plugin manifest schema, static parser, and compatibility validator.

Manifest files (``plugin.json``) are parsed purely as JSON so discovering plugin
metadata never imports or executes plugin Python code.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from hand_mpris.platform_info import get_os_family
from hand_mpris_sdk import SDK_API_VERSION
from hand_mpris_sdk.capabilities import Capability, parse_capability
from hand_mpris_sdk.models import PluginMetadata

MANIFEST_FILENAME = "plugin.json"
MANIFEST_SCHEMA_VERSION = 1

_PLUGIN_ID_RE = re.compile(r"^[a-z0-9]+(?:\.[a-z0-9][a-z0-9_-]*)+$")
_SEMVER_RE = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$"
)
_API_VERSION_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)$")
_ENTRYPOINT_RE = re.compile(
    r"^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*:[A-Za-z_][A-Za-z0-9_]*$"
)
_VALID_PLATFORMS = frozenset({"linux", "windows", "macos"})


class ManifestValidationError(ValueError):
    """Raised when a plugin manifest is malformed or violates schema constraints."""


@dataclass(frozen=True)
class SemVer:
    """Comparable Semantic Version (major.minor.patch)."""

    major: int
    minor: int
    patch: int
    prerelease: str = ""

    def as_tuple(self) -> tuple[int, int, int, int, str]:
        # Final releases sort after pre-releases of the same major.minor.patch
        return (self.major, self.minor, self.patch, 0 if self.prerelease else 1, self.prerelease)

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, SemVer):
            return NotImplemented
        return self.as_tuple() < other.as_tuple()

    def __le__(self, other: object) -> bool:
        if not isinstance(other, SemVer):
            return NotImplemented
        return self.as_tuple() <= other.as_tuple()

    def __gt__(self, other: object) -> bool:
        if not isinstance(other, SemVer):
            return NotImplemented
        return self.as_tuple() > other.as_tuple()

    def __ge__(self, other: object) -> bool:
        if not isinstance(other, SemVer):
            return NotImplemented
        return self.as_tuple() >= other.as_tuple()


def parse_semver(raw: str) -> SemVer:
    """Parse a semantic version string (e.g. ``1.0.0`` or ``2.1.0-beta.1``)."""
    text = str(raw or "").strip()
    match = _SEMVER_RE.match(text)
    if not match:
        raise ManifestValidationError(f"Invalid semantic version: {raw!r}")
    prerelease = ""
    if "-" in text:
        prerelease = text.split("-", 1)[1].split("+", 1)[0]
    return SemVer(
        major=int(match.group(1)),
        minor=int(match.group(2)),
        patch=int(match.group(3)),
        prerelease=prerelease,
    )


def parse_api_version(raw: str) -> tuple[int, int]:
    """Parse a ``major.minor`` SDK API version string."""
    text = str(raw or "").strip()
    match = _API_VERSION_RE.match(text)
    if not match:
        raise ManifestValidationError(f"Invalid api_version (expected 'major.minor'): {raw!r}")
    return int(match.group(1)), int(match.group(2))


@dataclass(frozen=True)
class CompatibilityResult:
    """Result of validating a manifest against the current host runtime."""

    compatible: bool
    reasons: tuple[str, ...] = ()


@dataclass(frozen=True)
class PluginManifest:
    """Validated static plugin manifest parsed from ``plugin.json``."""

    id: str
    name: str
    version: str
    api_version: str
    description: str
    author: str
    entrypoint: str
    platforms: tuple[str, ...] = ("linux", "windows")
    capabilities: tuple[Capability, ...] = ()
    dependencies: tuple[str, ...] = ()
    bundled: bool = False
    schema_version: int = MANIFEST_SCHEMA_VERSION
    homepage: str = ""
    license: str = ""
    publisher: str = ""
    signature: str = ""
    manifest_sha256: str = ""
    source_dir: Path | None = None
    extra: Mapping[str, Any] = field(default_factory=dict)

    def to_metadata(self) -> PluginMetadata:
        return PluginMetadata(
            id=self.id,
            name=self.name,
            version=self.version,
            api_version=self.api_version,
            description=self.description,
            author=self.author,
            platforms=self.platforms,
            capabilities=self.capabilities,
            dependencies=self.dependencies,
            bundled=self.bundled,
            homepage=self.homepage,
            license=self.license,
        )

    def check_compatibility(
        self,
        *,
        host_api_version: str = SDK_API_VERSION,
        current_platform: str | None = None,
    ) -> CompatibilityResult:
        """Check SDK API version and OS platform compatibility without loading code."""
        reasons: list[str] = []
        host_major, host_minor = parse_api_version(host_api_version)
        req_major, req_minor = parse_api_version(self.api_version)

        if req_major != host_major:
            reasons.append(
                f"Incompatible API major version: plugin requires {self.api_version}, "
                f"host provides {host_api_version}"
            )
        elif req_minor > host_minor:
            reasons.append(
                f"Plugin requires newer API minor version {self.api_version} "
                f"(host provides {host_api_version})"
            )

        platform_name = (current_platform or get_os_family()).strip().lower()
        if platform_name not in self.platforms:
            reasons.append(
                f"Unsupported platform '{platform_name}' (plugin supports: {', '.join(self.platforms)})"
            )

        return CompatibilityResult(compatible=not reasons, reasons=tuple(reasons))


def parse_manifest_dict(
    raw: Mapping[str, Any],
    *,
    source_dir: Path | None = None,
    manifest_sha256: str = "",
    allow_bundled: bool = True,
) -> PluginManifest:
    """Validate a raw JSON mapping and construct an immutable ``PluginManifest``."""
    if not isinstance(raw, Mapping):
        raise ManifestValidationError("Manifest root must be a JSON object")

    schema_ver = raw.get("schema_version", MANIFEST_SCHEMA_VERSION)
    if not isinstance(schema_ver, int) or isinstance(schema_ver, bool) or schema_ver != MANIFEST_SCHEMA_VERSION:
        raise ManifestValidationError(
            f"Unsupported manifest schema_version: {schema_ver!r} (expected {MANIFEST_SCHEMA_VERSION})"
        )

    def _req_str(key: str) -> str:
        val = raw.get(key)
        if not isinstance(val, str) or not val.strip():
            raise ManifestValidationError(f"Manifest field '{key}' must be a non-empty string")
        return val.strip()

    plugin_id = _req_str("id")
    if not _PLUGIN_ID_RE.match(plugin_id):
        raise ManifestValidationError(
            f"Invalid plugin id {plugin_id!r}: must be lowercase reverse-DNS (e.g. 'io.handmpris.air-mouse')"
        )

    name = _req_str("name")
    version = _req_str("version")
    parse_semver(version)

    api_version = _req_str("api_version")
    parse_api_version(api_version)

    description = _req_str("description")
    author = _req_str("author")

    entrypoint = _req_str("entrypoint")
    if not _ENTRYPOINT_RE.match(entrypoint):
        raise ManifestValidationError(
            f"Invalid entrypoint {entrypoint!r}: expected 'module.path:ClassName'"
        )

    raw_platforms = raw.get("platforms")
    if not isinstance(raw_platforms, Sequence) or isinstance(raw_platforms, (str, bytes)) or not raw_platforms:
        raise ManifestValidationError("Manifest field 'platforms' must be a non-empty list")
    platforms_list: list[str] = []
    for plat in raw_platforms:
        if not isinstance(plat, str):
            raise ManifestValidationError(f"Invalid platform entry: {plat!r}")
        norm = plat.strip().lower()
        if norm not in _VALID_PLATFORMS:
            raise ManifestValidationError(
                f"Unknown platform {plat!r} (allowed: {sorted(_VALID_PLATFORMS)})"
            )
        if norm not in platforms_list:
            platforms_list.append(norm)

    raw_caps = raw.get("capabilities", [])
    if not isinstance(raw_caps, Sequence) or isinstance(raw_caps, (str, bytes)):
        raise ManifestValidationError("Manifest field 'capabilities' must be a list")
    caps_list: list[Capability] = []
    for cap_item in raw_caps:
        if not isinstance(cap_item, str):
            raise ManifestValidationError(f"Invalid capability entry: {cap_item!r}")
        try:
            cap = parse_capability(cap_item)
        except ValueError as exc:
            raise ManifestValidationError(str(exc)) from exc
        if cap not in caps_list:
            caps_list.append(cap)

    raw_deps = raw.get("dependencies", [])
    if not isinstance(raw_deps, Sequence) or isinstance(raw_deps, (str, bytes)):
        raise ManifestValidationError("Manifest field 'dependencies' must be a list")
    deps_list: list[str] = []
    for dep in raw_deps:
        if not isinstance(dep, str) or not dep.strip():
            raise ManifestValidationError(f"Invalid dependency entry: {dep!r}")
        deps_list.append(dep.strip())

    bundled = raw.get("bundled", False)
    if not isinstance(bundled, bool):
        raise ManifestValidationError("Manifest field 'bundled' must be a boolean")
    if bundled and not allow_bundled:
        raise ManifestValidationError(
            f"External plugin '{plugin_id}' cannot declare 'bundled': true"
        )

    homepage = str(raw.get("homepage", "") or "").strip()
    license_str = str(raw.get("license", "") or "").strip()
    publisher = str(raw.get("publisher", "") or "").strip()
    signature = str(raw.get("signature", "") or "").strip()

    known_keys = {
        "schema_version",
        "id",
        "name",
        "version",
        "api_version",
        "description",
        "author",
        "entrypoint",
        "platforms",
        "capabilities",
        "dependencies",
        "bundled",
        "homepage",
        "license",
        "publisher",
        "signature",
    }
    extra = {k: v for k, v in raw.items() if k not in known_keys}

    return PluginManifest(
        id=plugin_id,
        name=name,
        version=version,
        api_version=api_version,
        description=description,
        author=author,
        entrypoint=entrypoint,
        platforms=tuple(platforms_list),
        capabilities=tuple(caps_list),
        dependencies=tuple(deps_list),
        bundled=bundled,
        schema_version=schema_ver,
        homepage=homepage,
        license=license_str,
        publisher=publisher,
        signature=signature,
        manifest_sha256=manifest_sha256,
        source_dir=source_dir,
        extra=extra,
    )


def load_manifest_file(
    manifest_path: Path,
    *,
    allow_bundled: bool = True,
) -> PluginManifest:
    """Read and validate a ``plugin.json`` file statically without importing code."""
    if not manifest_path.is_file():
        raise ManifestValidationError(f"Manifest file not found: {manifest_path}")
    try:
        raw_bytes = manifest_path.read_bytes()
    except OSError as exc:
        raise ManifestValidationError(f"Could not read manifest {manifest_path}: {exc}") from exc

    digest = hashlib.sha256(raw_bytes).hexdigest()
    try:
        parsed = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ManifestValidationError(f"Invalid JSON in {manifest_path}: {exc}") from exc

    return parse_manifest_dict(
        parsed,
        source_dir=manifest_path.parent.resolve(),
        manifest_sha256=digest,
        allow_bundled=allow_bundled,
    )
