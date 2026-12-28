"""Plugin dependency specification parser, version checker, and cycle-safe resolver."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Mapping, Sequence

from hand_mpris.plugin_runtime.manifest import (
    ManifestValidationError,
    PluginManifest,
    SemVer,
    parse_semver,
)

_DEP_SPEC_RE = re.compile(
    r"^(?P<id>[a-z0-9]+(?:\.[a-z0-9][a-z0-9_-]*)+)\s*(?P<constraints>.*)$"
)
_CLAUSE_RE = re.compile(r"^(==|!=|>=|<=|>|<)\s*([^\s,]+)$")


class DependencyResolutionError(ValueError):
    """Raised when plugin dependencies are missing, incompatible, or cyclic."""


@dataclass(frozen=True)
class VersionClause:
    operator: str
    version: SemVer

    def matches(self, candidate: SemVer) -> bool:
        if self.operator == "==":
            return candidate == self.version
        if self.operator == "!=":
            return candidate != self.version
        if self.operator == ">=":
            return candidate >= self.version
        if self.operator == "<=":
            return candidate <= self.version
        if self.operator == ">":
            return candidate > self.version
        if self.operator == "<":
            return candidate < self.version
        return False


@dataclass(frozen=True)
class DependencySpec:
    plugin_id: str
    clauses: tuple[VersionClause, ...] = ()

    def matches_version(self, version_str: str) -> bool:
        candidate = parse_semver(version_str)
        return all(clause.matches(candidate) for clause in self.clauses)


def parse_dependency_spec(raw: str) -> DependencySpec:
    """Parse ``plugin.id`` or ``plugin.id>=1.0.0,<2.0.0`` into a ``DependencySpec``."""
    text = str(raw or "").strip()
    match = _DEP_SPEC_RE.match(text)
    if not match:
        raise DependencyResolutionError(f"Invalid dependency specification: {raw!r}")

    plugin_id = match.group("id")
    raw_constraints = match.group("constraints").strip()
    clauses: list[VersionClause] = []
    if raw_constraints:
        for part in raw_constraints.split(","):
            piece = part.strip()
            if not piece:
                continue
            cm = _CLAUSE_RE.match(piece)
            if not cm:
                raise DependencyResolutionError(
                    f"Invalid version constraint {piece!r} in dependency {raw!r}"
                )
            try:
                ver = parse_semver(cm.group(2))
            except ManifestValidationError as exc:
                raise DependencyResolutionError(str(exc)) from exc
            clauses.append(VersionClause(operator=cm.group(1), version=ver))

    return DependencySpec(plugin_id=plugin_id, clauses=tuple(clauses))


def validate_plugin_dependencies(
    plugin_id: str,
    manifests: Mapping[str, PluginManifest],
    *,
    available_ids: set[str] | None = None,
) -> list[str]:
    """Validate direct and transitive dependencies for ``plugin_id``.

    Returns an ordered list of dependency plugin IDs (dependencies before dependents),
    excluding ``plugin_id`` itself. Raises ``DependencyResolutionError`` on missing
    dependencies, version mismatches, or circular dependencies.
    """
    if plugin_id not in manifests:
        raise DependencyResolutionError(f"Unknown plugin: {plugin_id!r}")

    allowed = available_ids if available_ids is not None else set(manifests.keys())
    order: list[str] = []
    visiting: list[str] = []
    visited: set[str] = set()

    def _visit(current_id: str) -> None:
        if current_id in visited:
            return
        if current_id in visiting:
            cycle_start = visiting.index(current_id)
            cycle = " -> ".join(visiting[cycle_start:] + [current_id])
            raise DependencyResolutionError(f"Circular plugin dependency detected: {cycle}")

        visiting.append(current_id)
        manifest = manifests[current_id]
        for raw_dep in manifest.dependencies:
            spec = parse_dependency_spec(raw_dep)
            if spec.plugin_id == current_id:
                raise DependencyResolutionError(
                    f"Plugin '{current_id}' cannot depend on itself"
                )
            if spec.plugin_id not in manifests or spec.plugin_id not in allowed:
                raise DependencyResolutionError(
                    f"Plugin '{current_id}' requires missing dependency '{spec.plugin_id}'"
                )
            dep_manifest = manifests[spec.plugin_id]
            if not spec.matches_version(dep_manifest.version):
                raise DependencyResolutionError(
                    f"Plugin '{current_id}' requires '{raw_dep}', "
                    f"but found version '{dep_manifest.version}'"
                )
            _visit(spec.plugin_id)
        visiting.pop()
        visited.add(current_id)
        if current_id != plugin_id:
            order.append(current_id)

    _visit(plugin_id)
    return order


def resolve_load_order(
    manifests: Mapping[str, PluginManifest],
    target_ids: Sequence[str] | None = None,
) -> list[str]:
    """Return a topologically sorted activation order for ``target_ids`` (or all manifests)."""
    targets = list(target_ids) if target_ids is not None else sorted(manifests.keys())
    result: list[str] = []
    seen: set[str] = set()
    for pid in targets:
        deps = validate_plugin_dependencies(pid, manifests)
        for dep in deps:
            if dep not in seen:
                seen.add(dep)
                result.append(dep)
        if pid not in seen:
            seen.add(pid)
            result.append(pid)
    return result
