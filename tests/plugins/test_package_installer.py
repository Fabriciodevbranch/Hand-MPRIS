"""Tests for Phase 5 local third-party plugin installer, updater, remover, and security checks."""

from __future__ import annotations

import json
import stat
import zipfile
from pathlib import Path

import pytest

from hand_mpris.plugin_runtime.installer import (
    PluginInstallError,
    install_local_package,
)
from hand_mpris.plugin_runtime.manager import PluginManager
from hand_mpris.plugins.bundled import BUNDLED_PLUGINS_DIR
from hand_mpris_sdk.models import PluginState


def _make_zip(
    zip_path: Path,
    *,
    plugin_id: str = "com.example.pkg",
    version: str = "1.0.0",
    bundled: bool = False,
    extra_entries: list[tuple[str, bytes]] | None = None,
    add_symlink: bool = False,
) -> Path:
    manifest = {
        "schema_version": 1,
        "id": plugin_id,
        "name": "Example Pkg",
        "version": version,
        "api_version": "1.0",
        "description": "Local package test",
        "author": "Tester",
        "entrypoint": "pkg.plugin:PkgPlugin",
        "platforms": ["linux", "windows"],
        "capabilities": ["vision.landmarks.read"],
        "dependencies": [],
        "bundled": bundled,
    }
    code = (
        "from hand_mpris_sdk import Capability, HandMprisPlugin, PluginMetadata\n"
        "class PkgPlugin(HandMprisPlugin):\n"
        f"    VERSION = {version!r}\n"
        "    @property\n"
        "    def metadata(self):\n"
        f"        return PluginMetadata(id={plugin_id!r}, name='Example Pkg', version={version!r}, "
        "api_version='1.0', description='Test', author='Tester', capabilities=(Capability.VISION_LANDMARKS_READ,))\n"
        "    def initialize(self, context): self._ctx = context\n"
        "    def activate(self): pass\n"
        "    def deactivate(self): pass\n"
        "    def shutdown(self): pass\n"
    )
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("pkg/plugin.json", json.dumps(manifest))
        zf.writestr("pkg/plugin.py", code)
        for name, data in extra_entries or []:
            zf.writestr(name, data)
        if add_symlink:
            zi = zipfile.ZipInfo("pkg/evil_link")
            zi.create_system = 3  # Unix
            zi.external_attr = (stat.S_IFLNK | 0o777) << 16
            zf.writestr(zi, "/etc/passwd")
    return zip_path


def test_install_update_and_remove_local_zip_package(tmp_path: Path) -> None:
    ext_dir = tmp_path / "ext_plugins"
    z1 = _make_zip(tmp_path / "pkg-1.0.0.zip", version="1.0.0")
    z2 = _make_zip(tmp_path / "pkg-1.1.0.zip", version="1.1.0")

    pm = PluginManager(
        bundled_dirs=[BUNDLED_PLUGINS_DIR],
        external_dirs=[ext_dir],
        current_platform="linux",
    )
    pm.discover()

    # 1. Install v1.0.0
    rec = pm.install_plugin_package(z1, grant_declared_capabilities=True)
    assert rec.plugin_id == "com.example.pkg"
    assert rec.manifest.version == "1.0.0"
    assert rec.state == PluginState.INSTALLED
    pkg_meta = pm.get_installed_package("com.example.pkg")
    assert pkg_meta is not None and len(pkg_meta.package_sha256) == 64

    # Duplicate install without replace=True fails
    with pytest.raises(PluginInstallError, match="already installed"):
        pm.install_plugin_package(z1, replace=False)

    # Activate v1.0.0 then update in place to v1.1.0 -> stays active on new version!
    pm.activate("com.example.pkg")
    updated = pm.update_plugin_package(z2, grant_declared_capabilities=True)
    assert updated.manifest.version == "1.1.0"
    assert updated.state == PluginState.ACTIVE
    assert updated.instance is not None
    assert updated.instance.VERSION == "1.1.0"

    # Bundled plugin cannot be removed
    with pytest.raises(PermissionError, match="Bundled"):
        pm.remove_plugin("io.handmpris.air-mouse")

    # Remove third-party plugin cleans registry and deletes directory
    install_dir = updated.manifest.source_dir
    assert install_dir is not None and install_dir.exists()
    pm.remove_plugin("com.example.pkg")
    assert pm.get_plugin("com.example.pkg") is None
    assert not install_dir.exists()
    pm.shutdown_all()


@pytest.mark.parametrize(
    "case_kwargs,err_match",
    [
        ({"extra_entries": [("../escape.txt", b"boom")]}, "traversal"),
        ({"extra_entries": [("/etc/evil.txt", b"boom")]}, "Absolute path"),
        ({"add_symlink": True}, "Symbolic link"),
        ({"bundled": True}, "bundled"),
        ({"plugin_id": "io.handmpris.air-mouse"}, "reserved"),
    ],
)
def test_installer_rejects_malicious_or_invalid_archives(
    tmp_path: Path, case_kwargs: dict, err_match: str
) -> None:
    ext_dir = tmp_path / "ext"
    zpath = _make_zip(tmp_path / "bad.zip", **case_kwargs)
    with pytest.raises(PluginInstallError, match=err_match):
        install_local_package(
            zpath,
            ext_dir,
            reserved_ids={"io.handmpris.air-mouse"},
        )
    # Staging directory cleaned up with no leftover files installed
    if ext_dir.exists():
        assert list(ext_dir.iterdir()) == []


def test_installer_rejects_corrupt_or_non_zip_files(tmp_path: Path) -> None:
    ext_dir = tmp_path / "ext"
    corrupt = tmp_path / "corrupt.zip"
    corrupt.write_bytes(b"not a zip file")
    with pytest.raises(PluginInstallError, match="Invalid plugin zip"):
        install_local_package(corrupt, ext_dir)

    wrong_ext = tmp_path / "plugin.tar.gz"
    wrong_ext.write_bytes(b"123")
    with pytest.raises(PluginInstallError, match="Unsupported plugin package format"):
        install_local_package(wrong_ext, ext_dir)
