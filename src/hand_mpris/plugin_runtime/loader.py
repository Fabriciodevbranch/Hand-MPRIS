"""Lazy plugin entrypoint loader (imports code strictly on demand, never during discovery)."""

from __future__ import annotations

import importlib
import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Type

from hand_mpris.plugin_runtime.manifest import PluginManifest
from hand_mpris_sdk.contracts import HandMprisPlugin


class PluginLoadError(RuntimeError):
    """Raised when a plugin entrypoint cannot be imported or does not implement HandMprisPlugin."""


def _resolve_local_module_path(source_dir: Path, module_name: str) -> Path | None:
    """Locate a Python module or package inside ``source_dir`` safely without path escape."""
    parts = module_name.split(".")
    if any(part in ("", ".", "..") for part in parts):
        return None

    resolved_root = source_dir.resolve()
    candidates = [
        source_dir.joinpath(*parts).with_suffix(".py"),
        source_dir.joinpath(*parts, "__init__.py"),
    ]
    # Also support entrypoints prefixed with a logical package name (e.g.
    # 'wave_counter.plugin:WaveCounterPlugin') even when installed into a
    # plugin-ID-named directory like 'com.example.wave-counter/plugin.py'.
    if len(parts) >= 2:
        sub = parts[1:]
        candidates.extend(
            [
                source_dir.joinpath(*sub).with_suffix(".py"),
                source_dir.joinpath(*sub, "__init__.py"),
            ]
        )

    for cand in candidates:
        if cand.is_file():
            try:
                cand.resolve().relative_to(resolved_root)
            except ValueError:
                raise PluginLoadError(
                    f"Entrypoint module path escapes plugin directory: {cand}"
                )
            return cand.resolve()
    return None


def _load_module_from_file(
    plugin_id: str,
    module_name: str,
    file_path: Path,
    source_dir: Path,
) -> ModuleType:
    """Load a local plugin module under an isolated synthetic package namespace.

    Ensures parent package entries exist in ``sys.modules`` with ``__path__``
    pointing inside ``source_dir`` so multi-file plugins can use clean relative
    imports (e.g. ``from .capture import ...``) without polluting ``sys.path``.
    """
    safe_ns = plugin_id.replace(".", "_").replace("-", "_")
    root_pkg = f"hand_mpris_ext_{safe_ns}"
    if root_pkg not in sys.modules:
        pkg_mod = ModuleType(root_pkg)
        pkg_mod.__path__ = [str(source_dir.resolve())]
        pkg_mod.__package__ = root_pkg
        sys.modules[root_pkg] = pkg_mod

    parts = module_name.split(".")
    # Ensure synthetic parent package exists so relative imports resolve both
    # in source checkouts and in plugin-ID-named installed directories.
    if len(parts) >= 2:
        sub_pkg = f"{root_pkg}.{parts[0]}"
        sub_dir = source_dir / parts[0]
        pkg_path = str(sub_dir.resolve()) if sub_dir.is_dir() else str(source_dir.resolve())
        sp = ModuleType(sub_pkg)
        sp.__path__ = [pkg_path]
        sp.__package__ = sub_pkg
        sys.modules[sub_pkg] = sp

    full_mod_name = f"{root_pkg}.{module_name}"
    spec = importlib.util.spec_from_file_location(full_mod_name, str(file_path))
    if spec is None or spec.loader is None:
        raise PluginLoadError(f"Could not create module spec for {file_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[full_mod_name] = module
    try:
        spec.loader.exec_module(module)
    except Exception as exc:
        sys.modules.pop(full_mod_name, None)
        raise PluginLoadError(f"Failed executing plugin module {file_path}: {exc}") from exc
    return module


def load_plugin_class(manifest: PluginManifest) -> Type[HandMprisPlugin]:
    """Import and return the ``HandMprisPlugin`` subclass declared in ``manifest.entrypoint``."""
    module_name, sep, class_name = manifest.entrypoint.partition(":")
    if not sep or not module_name or not class_name:
        raise PluginLoadError(f"Malformed entrypoint: {manifest.entrypoint!r}")

    module: ModuleType | None = None
    # 1. If the manifest came from a plugin directory, try local file loading first
    #    so third-party plugins in user directories do not need to be pip-installed globally.
    if manifest.source_dir is not None:
        local_path = _resolve_local_module_path(manifest.source_dir, module_name)
        if local_path is not None:
            module = _load_module_from_file(
                manifest.id, module_name, local_path, manifest.source_dir
            )

    # 2. Fallback to standard Python import (for installed packages / bundled subpackages)
    if module is None:
        try:
            module = importlib.import_module(module_name)
        except Exception as exc:
            raise PluginLoadError(
                f"Failed to import plugin entrypoint '{manifest.entrypoint}': {exc}"
            ) from exc

    cls = getattr(module, class_name, None)
    if cls is None:
        raise PluginLoadError(
            f"Entrypoint class '{class_name}' not found in module '{module_name}'"
        )
    if not isinstance(cls, type) or not issubclass(cls, HandMprisPlugin):
        raise PluginLoadError(
            f"Entrypoint '{manifest.entrypoint}' must subclass HandMprisPlugin"
        )
    return cls
