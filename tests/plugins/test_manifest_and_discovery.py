"""Tests for static plugin manifest validation, compatibility checks, and safe discovery."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hand_mpris.plugin_runtime.discovery import discover_plugins, discover_plugins_in_dir
from hand_mpris.plugin_runtime.manifest import (
    ManifestValidationError,
    load_manifest_file,
    parse_manifest_dict,
)
from hand_mpris_sdk.capabilities import Capability


def _valid_manifest(**overrides) -> dict:
    base = {
        "schema_version": 1,
        "id": "io.example.demo-plugin",
        "name": "Demo Plugin",
        "version": "1.2.3",
        "api_version": "1.0",
        "description": "A test plugin.",
        "author": "Tester",
        "entrypoint": "demo_plugin.plugin:DemoPlugin",
        "platforms": ["linux", "windows"],
        "capabilities": ["vision.landmarks.read"],
        "dependencies": [],
        "bundled": False,
    }
    base.update(overrides)
    return base


def test_parse_valid_manifest_and_compatibility() -> None:
    manifest = parse_manifest_dict(_valid_manifest())
    assert manifest.id == "io.example.demo-plugin"
    assert manifest.capabilities == (Capability.VISION_LANDMARKS_READ,)
    assert manifest.platforms == ("linux", "windows")

    assert manifest.check_compatibility(host_api_version="1.0", current_platform="linux").compatible
    assert manifest.check_compatibility(host_api_version="1.2", current_platform="windows").compatible

    # Incompatible platform
    mac_compat = manifest.check_compatibility(host_api_version="1.0", current_platform="macos")
    assert not mac_compat.compatible
    assert any("platform" in r.lower() for r in mac_compat.reasons)

    # Newer minor API version required by plugin
    newer_minor = parse_manifest_dict(_valid_manifest(api_version="1.5"))
    res_minor = newer_minor.check_compatibility(host_api_version="1.0", current_platform="linux")
    assert not res_minor.compatible

    # Different major API version
    v2_api = parse_manifest_dict(_valid_manifest(api_version="2.0"))
    res_major = v2_api.check_compatibility(host_api_version="1.0", current_platform="linux")
    assert not res_major.compatible


@pytest.mark.parametrize(
    "overrides",
    [
        {"id": "BadUpperCase"},
        {"id": "singleword"},
        {"id": "../traversal"},
        {"version": "1.0"},
        {"api_version": "1.0.0"},
        {"entrypoint": "bad_entrypoint_no_colon"},
        {"entrypoint": "../evil:Plugin"},
        {"platforms": []},
        {"platforms": ["freebsd"]},
        {"capabilities": ["not.a.real.capability"]},
        {"bundled": "yes"},
        {"schema_version": 99},
    ],
)
def test_invalid_manifests_are_rejected(overrides: dict) -> None:
    with pytest.raises(ManifestValidationError):
        parse_manifest_dict(_valid_manifest(**overrides))


def test_external_plugin_cannot_claim_bundled() -> None:
    with pytest.raises(ManifestValidationError):
        parse_manifest_dict(_valid_manifest(bundled=True), allow_bundled=False)


def test_static_discovery_never_imports_plugin_code(tmp_path: Path) -> None:
    plugin_dir = tmp_path / "poisoned_plugin"
    plugin_dir.mkdir()
    (plugin_dir / "plugin.json").write_text(
        json.dumps(_valid_manifest(id="io.example.poisoned", entrypoint="poisoned_plugin.plugin:Poison")),
        encoding="utf-8",
    )
    # If discovery accidentally executes this file, it would raise immediately
    (plugin_dir / "plugin.py").write_text(
        "raise AssertionError('Plugin code MUST NOT be imported during discovery!')\n",
        encoding="utf-8",
    )

    res = discover_plugins_in_dir(tmp_path, allow_bundled=False)
    assert len(res.issues) == 0
    assert len(res.manifests) == 1
    assert res.manifests[0].id == "io.example.poisoned"
    assert len(res.manifests[0].manifest_sha256) == 64


def test_discovery_blocks_symlink_escape_and_id_collisions(tmp_path: Path) -> None:
    bundled_root = tmp_path / "bundled"
    external_root = tmp_path / "external"
    outside = tmp_path / "outside_plugin"
    bundled_root.mkdir()
    external_root.mkdir()
    outside.mkdir()

    # Bundled plugin with ID io.handmpris.core-test
    b_dir = bundled_root / "first_party"
    b_dir.mkdir()
    (b_dir / "plugin.json").write_text(
        json.dumps(_valid_manifest(id="io.handmpris.core-test", bundled=True)),
        encoding="utf-8",
    )

    # External plugin attempting to collide with bundled ID
    e_dup = external_root / "spoof"
    e_dup.mkdir()
    (e_dup / "plugin.json").write_text(
        json.dumps(_valid_manifest(id="io.handmpris.core-test", bundled=False)),
        encoding="utf-8",
    )

    # Outside plugin linked via symlink escaping external_root
    (outside / "plugin.json").write_text(
        json.dumps(_valid_manifest(id="io.example.escaped", bundled=False)),
        encoding="utf-8",
    )
    symlink_dir = external_root / "escaped_link"
    symlink_dir.symlink_to(outside, target_is_directory=True)

    res = discover_plugins(bundled_dirs=[bundled_root], external_dirs=[external_root])
    ids = [m.id for m in res.manifests]
    assert ids == ["io.handmpris.core-test"]
    assert res.manifests[0].bundled is True
    assert len(res.issues) == 2
    assert any("collision" in i.reason.lower() for i in res.issues)
    assert any("escape" in i.reason.lower() or "traversal" in i.reason.lower() for i in res.issues)


def test_load_manifest_file_handles_corrupt_json(tmp_path: Path) -> None:
    bad = tmp_path / "plugin.json"
    bad.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(ManifestValidationError):
        load_manifest_file(bad)
