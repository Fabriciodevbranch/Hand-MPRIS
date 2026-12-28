"""Safe local third-party plugin package installer, updater, and remover.

Security controls enforced:
  - Accepts only local ``.zip`` archives or local directories (never downloads
    remote packages or runs ``pip install`` / install-time scripts).
  - Blocks path traversal (``..``), absolute paths, drive-letter paths, and
    symlinks escaping the extraction root.
  - Enforces archive entry count and uncompressed byte caps (zip-bomb defense).
  - Parses and validates ``plugin.json`` statically before moving into place
    (never imports executable plugin code during installation).
  - Rejects external packages attempting to set ``"bundled": true`` or shadow
    bundled/existing plugin IDs unless explicitly updating.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import stat
import tempfile
import time
import zipfile
from dataclasses import dataclass
from pathlib import Path

from hand_mpris.plugin_runtime.manifest import (
    MANIFEST_FILENAME,
    ManifestValidationError,
    PluginManifest,
    load_manifest_file,
)
from hand_mpris.resources import user_data_dir

MAX_ARCHIVE_FILES = 500
MAX_ARCHIVE_UNCOMPRESSED_BYTES = 50 * 1024 * 1024  # 50 MiB
_SAFE_DIR_RE = re.compile(r"[^a-zA-Z0-9._-]+")


class PluginInstallError(RuntimeError):
    """Raised when installing, updating, or removing a local plugin package fails."""


@dataclass(frozen=True)
class InstalledPackageRecord:
    """Metadata recorded for an installed third-party local plugin."""

    plugin_id: str
    version: str
    install_dir: Path
    package_sha256: str
    installed_at: float
    source_name: str
    publisher: str = ""
    signature: str = ""

    def to_dict(self) -> dict[str, object]:
        return {
            "plugin_id": self.plugin_id,
            "version": self.version,
            "install_dir": str(self.install_dir),
            "package_sha256": self.package_sha256,
            "installed_at": self.installed_at,
            "source_name": self.source_name,
            "publisher": self.publisher,
            "signature": self.signature,
        }


def default_external_plugins_dir() -> Path:
    """Return the per-user directory where local third-party plugins are installed."""
    return user_data_dir() / "plugins"


def _compute_file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _compute_dir_sha256(root: Path) -> str:
    h = hashlib.sha256()
    resolved = root.resolve()
    for p in sorted(resolved.rglob("*")):
        if p.is_file():
            rel = p.relative_to(resolved).as_posix()
            h.update(rel.encode("utf-8"))
            h.update(b"\x00")
            with p.open("rb") as fh:
                while True:
                    chunk = fh.read(65536)
                    if not chunk:
                        break
                    h.update(chunk)
    return h.hexdigest()


def _validate_archive_member_path(member_name: str) -> Path:
    """Reject absolute paths, Windows drive prefixes, null bytes, and '..' traversal."""
    if not member_name or "\x00" in member_name:
        raise PluginInstallError(f"Unsafe archive entry path: {member_name!r}")
    normalized = member_name.replace("\\", "/")
    if normalized.startswith("/") or re.match(r"^[A-Za-z]:", normalized):
        raise PluginInstallError(f"Absolute path blocked in plugin archive: {member_name!r}")
    parts = [p for p in normalized.split("/") if p not in ("", ".")]
    if any(p == ".." for p in parts):
        raise PluginInstallError(f"Path traversal blocked in plugin archive: {member_name!r}")
    if not parts:
        raise PluginInstallError(f"Invalid empty path in plugin archive: {member_name!r}")
    return Path(*parts)


def _is_zip_symlink(info: zipfile.ZipInfo) -> bool:
    mode = (info.external_attr >> 16) & 0o170000
    return stat.S_ISLNK(mode)


def _safe_extract_zip(archive_path: Path, dest_dir: Path) -> None:
    """Safely extract a plugin ``.zip`` archive with traversal, symlink, and size checks."""
    dest_resolved = dest_dir.resolve()
    try:
        zf = zipfile.ZipFile(archive_path, "r")
    except (zipfile.BadZipFile, OSError) as exc:
        raise PluginInstallError(f"Invalid plugin zip archive '{archive_path.name}': {exc}") from exc

    with zf:
        infos = zf.infolist()
        if len(infos) > MAX_ARCHIVE_FILES:
            raise PluginInstallError(
                f"Plugin archive exceeds maximum file count ({len(infos)} > {MAX_ARCHIVE_FILES})"
            )

        total_bytes = 0
        for info in infos:
            if _is_zip_symlink(info):
                raise PluginInstallError(
                    f"Symbolic link entry blocked in plugin archive: {info.filename!r}"
                )
            if info.is_dir():
                if info.filename.strip("/"):
                    rel = _validate_archive_member_path(info.filename)
                    target_dir = (dest_resolved / rel).resolve()
                    try:
                        target_dir.relative_to(dest_resolved)
                    except ValueError as exc:
                        raise PluginInstallError(
                            f"Archive directory escapes target root: {info.filename!r}"
                        ) from exc
                    target_dir.mkdir(parents=True, exist_ok=True)
                continue

            total_bytes += max(0, int(info.file_size))
            if total_bytes > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
                raise PluginInstallError(
                    "Plugin archive exceeds maximum uncompressed size limit (50 MiB)"
                )

            rel = _validate_archive_member_path(info.filename)
            target_file = (dest_resolved / rel).resolve()
            try:
                target_file.relative_to(dest_resolved)
            except ValueError as exc:
                raise PluginInstallError(
                    f"Archive entry escapes target root: {info.filename!r}"
                ) from exc

            target_file.parent.mkdir(parents=True, exist_ok=True)
            bytes_written = 0
            with zf.open(info, "r") as src, target_file.open("wb") as out:
                while True:
                    chunk = src.read(65536)
                    if not chunk:
                        break
                    bytes_written += len(chunk)
                    if bytes_written > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
                        raise PluginInstallError(
                            "Plugin archive entry exceeded maximum uncompressed size limit"
                        )
                    out.write(chunk)


def _safe_copy_dir(src_dir: Path, dest_dir: Path) -> None:
    """Copy a local plugin directory while rejecting symlinks escaping ``src_dir``."""
    src_resolved = src_dir.resolve()
    file_count = 0
    total_bytes = 0
    for root, dirs, files in os.walk(src_resolved, followlinks=False):
        root_path = Path(root)
        dirs[:] = [d for d in dirs if d != "__pycache__" and not d.startswith(".")]
        for name in dirs:
            cand = root_path / name
            if cand.is_symlink():
                raise PluginInstallError(f"Symbolic link blocked in plugin directory: {cand}")
        for name in files:
            if name.startswith(".") or name.endswith(".pyc"):
                continue
            cand = root_path / name
            if cand.is_symlink():
                raise PluginInstallError(f"Symbolic link blocked in plugin directory: {cand}")
            file_count += 1
            if file_count > MAX_ARCHIVE_FILES:
                raise PluginInstallError(
                    f"Plugin directory exceeds maximum file count ({MAX_ARCHIVE_FILES})"
                )
            total_bytes += cand.stat().st_size
            if total_bytes > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
                raise PluginInstallError("Plugin directory exceeds maximum size limit (50 MiB)")
            rel = cand.relative_to(src_resolved)
            target = dest_dir / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(cand, target)


def _locate_staged_plugin_root(staging_dir: Path) -> Path:
    """Locate ``plugin.json`` at staging root or inside a single top-level wrapper folder."""
    if (staging_dir / MANIFEST_FILENAME).is_file():
        return staging_dir
    children = [
        p
        for p in staging_dir.iterdir()
        if p.is_dir() and not p.name.startswith(".") and p.name != "__MACOSX"
    ]
    if len(children) == 1 and (children[0] / MANIFEST_FILENAME).is_file():
        return children[0]
    raise PluginInstallError(
        f"Valid '{MANIFEST_FILENAME}' not found at archive root or single top-level folder"
    )


def _safe_install_dirname(plugin_id: str) -> str:
    clean = _SAFE_DIR_RE.sub("_", plugin_id.strip()).strip("._")
    if not clean:
        raise PluginInstallError(f"Cannot derive safe directory name for plugin id {plugin_id!r}")
    return clean


def install_local_package(
    source_path: Path,
    external_dir: Path,
    *,
    reserved_ids: set[str] | None = None,
    existing_ids: set[str] | None = None,
    replace: bool = False,
) -> tuple[PluginManifest, InstalledPackageRecord]:
    """Install (or update when ``replace=True``) a local third-party plugin ``.zip`` or directory."""
    src = Path(source_path).expanduser()
    if not src.exists():
        raise PluginInstallError(f"Plugin package not found: {src}")

    external_dir.mkdir(parents=True, exist_ok=True)
    ext_resolved = external_dir.resolve()
    staging_parent = Path(tempfile.mkdtemp(prefix=".plugin-stage-", dir=str(ext_resolved)))

    try:
        staging_content = staging_parent / "content"
        staging_content.mkdir()

        if src.is_file():
            if src.suffix.lower() != ".zip":
                raise PluginInstallError(
                    f"Unsupported plugin package format '{src.suffix}' (expected .zip or folder)"
                )
            pkg_sha256 = _compute_file_sha256(src)
            _safe_extract_zip(src, staging_content)
        elif src.is_dir():
            _safe_copy_dir(src, staging_content)
            pkg_sha256 = _compute_dir_sha256(staging_content)
        else:
            raise PluginInstallError(f"Unsupported plugin source path: {src}")

        plugin_root = _locate_staged_plugin_root(staging_content)
        try:
            manifest = load_manifest_file(
                plugin_root / MANIFEST_FILENAME, allow_bundled=False
            )
        except ManifestValidationError as exc:
            raise PluginInstallError(f"Invalid plugin manifest: {exc}") from exc

        if reserved_ids and manifest.id in reserved_ids:
            raise PluginInstallError(
                f"Plugin id '{manifest.id}' is reserved by a bundled first-party plugin"
            )
        if existing_ids and manifest.id in existing_ids and not replace:
            raise PluginInstallError(
                f"Plugin '{manifest.id}' is already installed (use update to replace it)"
            )

        target_name = _safe_install_dirname(manifest.id)
        target_dir = (ext_resolved / target_name).resolve()
        try:
            target_dir.relative_to(ext_resolved)
        except ValueError as exc:
            raise PluginInstallError("Computed install directory escapes external plugins root") from exc

        backup_dir: Path | None = None
        if target_dir.exists():
            if not replace:
                raise PluginInstallError(
                    f"Target plugin directory already exists for '{manifest.id}'"
                )
            backup_dir = staging_parent / "backup_prev"
            shutil.move(str(target_dir), str(backup_dir))

        try:
            shutil.move(str(plugin_root), str(target_dir))
        except Exception as exc:
            if backup_dir is not None and backup_dir.exists() and not target_dir.exists():
                shutil.move(str(backup_dir), str(target_dir))
            raise PluginInstallError(f"Failed moving plugin into place: {exc}") from exc

        final_manifest = load_manifest_file(
            target_dir / MANIFEST_FILENAME, allow_bundled=False
        )
        record = InstalledPackageRecord(
            plugin_id=final_manifest.id,
            version=final_manifest.version,
            install_dir=target_dir,
            package_sha256=pkg_sha256,
            installed_at=time.time(),
            source_name=src.name,
            publisher=final_manifest.publisher,
            signature=final_manifest.signature,
        )
        return final_manifest, record
    finally:
        shutil.rmtree(staging_parent, ignore_errors=True)


def remove_local_plugin_dir(install_dir: Path, external_dir: Path) -> None:
    """Safely delete an installed third-party plugin directory inside ``external_dir``."""
    ext_resolved = external_dir.resolve()
    target_resolved = install_dir.resolve()
    if target_resolved == ext_resolved:
        raise PluginInstallError("Refusing to delete external plugins root directory")
    try:
        target_resolved.relative_to(ext_resolved)
    except ValueError as exc:
        raise PluginInstallError(
            f"Refusing to remove directory outside external plugins root: {install_dir}"
        ) from exc
    if target_resolved.exists():
        shutil.rmtree(target_resolved)
