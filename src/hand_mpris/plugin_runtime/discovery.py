"""Static plugin discovery from bundled and external directories.

Discovery reads ONLY ``plugin.json`` manifests and NEVER imports executable
plugin Python code. Path traversal, escaping symlinks, and duplicate plugin IDs
are rejected cleanly.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from hand_mpris.plugin_runtime.manifest import (
    MANIFEST_FILENAME,
    ManifestValidationError,
    PluginManifest,
    load_manifest_file,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DiscoveryIssue:
    """Non-fatal issue recorded when a plugin directory fails static validation."""

    path: Path
    reason: str


@dataclass(frozen=True)
class DiscoveryResult:
    """Output of scanning one or more plugin search directories."""

    manifests: tuple[PluginManifest, ...]
    issues: tuple[DiscoveryIssue, ...]


def _is_within_root(candidate: Path, root: Path) -> bool:
    """Return True if ``candidate.resolve()`` stays strictly inside ``root.resolve()``."""
    try:
        candidate.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def discover_plugins_in_dir(
    root_dir: Path,
    *,
    allow_bundled: bool = False,
) -> DiscoveryResult:
    """Scan immediate child directories of ``root_dir`` for ``plugin.json`` manifests."""
    manifests: list[PluginManifest] = []
    issues: list[DiscoveryIssue] = []

    if not root_dir.exists() or not root_dir.is_dir():
        return DiscoveryResult(manifests=(), issues=())

    resolved_root = root_dir.resolve()
    seen_ids: set[str] = set()

    for entry in sorted(root_dir.iterdir(), key=lambda p: p.name):
        if entry.name.startswith(".") or entry.name == "__pycache__":
            continue
        if not entry.is_dir():
            continue

        # Block symlinks escaping the plugin search root (path traversal defense)
        if not _is_within_root(entry, resolved_root):
            issues.append(
                DiscoveryIssue(
                    path=entry,
                    reason="Plugin directory escapes search root (symlink/path traversal blocked)",
                )
            )
            continue

        manifest_file = entry / MANIFEST_FILENAME
        if not manifest_file.exists():
            continue
        if not _is_within_root(manifest_file, resolved_root):
            issues.append(
                DiscoveryIssue(
                    path=manifest_file,
                    reason="Manifest symlink escapes plugin search root",
                )
            )
            continue

        try:
            manifest = load_manifest_file(manifest_file, allow_bundled=allow_bundled)
        except ManifestValidationError as exc:
            issues.append(DiscoveryIssue(path=manifest_file, reason=str(exc)))
            continue

        if manifest.id in seen_ids:
            issues.append(
                DiscoveryIssue(
                    path=manifest_file,
                    reason=f"Duplicate plugin id '{manifest.id}' in {root_dir}",
                )
            )
            continue

        seen_ids.add(manifest.id)
        manifests.append(manifest)

    return DiscoveryResult(manifests=tuple(manifests), issues=tuple(issues))


def discover_plugins(
    *,
    bundled_dirs: Sequence[Path] = (),
    external_dirs: Sequence[Path] = (),
) -> DiscoveryResult:
    """Discover bundled and external plugins while preventing plugin ID collisions.

    Bundled directories are scanned first so an external plugin can never shadow
    or hijack a bundled first-party plugin identifier.
    """
    manifests: list[PluginManifest] = []
    issues: list[DiscoveryIssue] = []
    seen_ids: dict[str, Path] = {}

    for bdir in bundled_dirs:
        res = discover_plugins_in_dir(bdir, allow_bundled=True)
        issues.extend(res.issues)
        for m in res.manifests:
            if m.id in seen_ids:
                issues.append(
                    DiscoveryIssue(
                        path=m.source_dir or bdir,
                        reason=f"Plugin id collision '{m.id}' (already registered at {seen_ids[m.id]})",
                    )
                )
                continue
            seen_ids[m.id] = m.source_dir or bdir
            manifests.append(m)

    for edir in external_dirs:
        res = discover_plugins_in_dir(edir, allow_bundled=False)
        issues.extend(res.issues)
        for m in res.manifests:
            if m.id in seen_ids:
                issues.append(
                    DiscoveryIssue(
                        path=m.source_dir or edir,
                        reason=f"Plugin id collision '{m.id}' (already registered at {seen_ids[m.id]})",
                    )
                )
                continue
            seen_ids[m.id] = m.source_dir or edir
            manifests.append(m)

    return DiscoveryResult(manifests=tuple(manifests), issues=tuple(issues))
