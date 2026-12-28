"""Tests for dependency resolution and capability-based boundary enforcement."""

from __future__ import annotations

import pytest

from hand_mpris.plugin_runtime.context import ScopedPluginContext
from hand_mpris.plugin_runtime.dependencies import (
    DependencyResolutionError,
    parse_dependency_spec,
    resolve_load_order,
    validate_plugin_dependencies,
)
from hand_mpris.plugin_runtime.events import EventBus
from hand_mpris.plugin_runtime.manifest import PluginManifest, parse_manifest_dict
from hand_mpris.plugin_runtime.modes import InteractionModeManager
from hand_mpris.plugin_runtime.permissions import PermissionPolicy
from hand_mpris.plugin_runtime.vision_hub import VisionPipelineHub
from hand_mpris_sdk.capabilities import Capability, CapabilityDeniedError
from hand_mpris_sdk.events import Subscription
from hand_mpris_sdk.models import VisionFrame


def _make_manifest(pid: str, version: str = "1.0.0", deps: list[str] | None = None) -> PluginManifest:
    return parse_manifest_dict(
        {
            "id": pid,
            "name": pid,
            "version": version,
            "api_version": "1.0",
            "description": "Test",
            "author": "Test",
            "entrypoint": "mod.sub:Cls",
            "platforms": ["linux", "windows"],
            "capabilities": [],
            "dependencies": deps or [],
            "bundled": False,
        }
    )


def test_dependency_version_constraints_and_topological_order() -> None:
    spec = parse_dependency_spec("io.example.base>=1.0.0,<2.0.0")
    assert spec.matches_version("1.0.0")
    assert spec.matches_version("1.9.5")
    assert not spec.matches_version("0.9.9")
    assert not spec.matches_version("2.0.0")

    manifests = {
        "io.example.app": _make_manifest("io.example.app", "1.0.0", ["io.example.mid>=1.0.0"]),
        "io.example.mid": _make_manifest("io.example.mid", "1.2.0", ["io.example.base>=1.0.0,<2.0.0"]),
        "io.example.base": _make_manifest("io.example.base", "1.5.0"),
    }
    order = resolve_load_order(manifests)
    assert order.index("io.example.base") < order.index("io.example.mid")
    assert order.index("io.example.mid") < order.index("io.example.app")


def test_dependency_missing_mismatch_and_cycles_rejected() -> None:
    missing = {
        "io.example.a": _make_manifest("io.example.a", "1.0.0", ["io.example.ghost>=1.0.0"]),
    }
    with pytest.raises(DependencyResolutionError, match="missing dependency"):
        validate_plugin_dependencies("io.example.a", missing)

    mismatch = {
        "io.example.a": _make_manifest("io.example.a", "1.0.0", ["io.example.b>=2.0.0"]),
        "io.example.b": _make_manifest("io.example.b", "1.4.0"),
    }
    with pytest.raises(DependencyResolutionError, match="requires"):
        validate_plugin_dependencies("io.example.a", mismatch)

    cycle = {
        "io.example.a": _make_manifest("io.example.a", "1.0.0", ["io.example.b"]),
        "io.example.b": _make_manifest("io.example.b", "1.0.0", ["io.example.a"]),
    }
    with pytest.raises(DependencyResolutionError, match="Circular"):
        validate_plugin_dependencies("io.example.a", cycle)


def test_capability_boundaries_and_raw_frame_gating() -> None:
    perms = PermissionPolicy()
    bus = EventBus()
    hub = VisionPipelineHub()
    modes = InteractionModeManager(event_bus=bus)

    pid = "io.example.limited"
    perms.register_plugin(
        pid,
        declared=[Capability.VISION_LANDMARKS_READ, Capability.MEDIA_PLAYBACK_CONTROL],
        granted=[Capability.VISION_LANDMARKS_READ],
    )

    # Cannot escalate to undeclared capability
    with pytest.raises(CapabilityDeniedError):
        perms.set_grants(pid, [Capability.CAMERA_FRAMES_READ])

    class _FakeMedia:
        def __init__(self) -> None:
            self.played = False
            self.vol_calls = 0

        def play(self, _pref=""):
            self.played = True
            return type("R", (), {"ok": True, "action": "play", "player_name": "Mock", "detail": "OK"})()

        def adjust_volume(self, _delta, _pref="", _fb=True):
            self.vol_calls += 1
            return type("R", (), {"ok": True, "action": "vol", "player_name": "Mock", "detail": "OK"})()

    fake_media = _FakeMedia()
    ctx = ScopedPluginContext(
        plugin_id=pid,
        permissions=perms,
        event_bus=bus,
        vision_hub=hub,
        mode_manager=modes,
        config={},
        register_action_cb=lambda _s, _h: Subscription(lambda: None),
        register_ui_cb=lambda _s: Subscription(lambda: None),
        media_controller=fake_media,
    )

    # Raw camera frames denied without CAMERA_FRAMES_READ
    with pytest.raises(CapabilityDeniedError):
        ctx.subscribe_vision(lambda _f: None, include_raw_frame=True)

    # Media controller denied until playback capability is granted
    with pytest.raises(CapabilityDeniedError):
        ctx.get_media_controller()

    # Browser tabs denied without BROWSER_TABS_CONTROL
    with pytest.raises(CapabilityDeniedError):
        ctx.get_browser_tab_service()

    # Landmark subscription succeeds and NEVER receives raw_frame pixels
    received: list[VisionFrame] = []
    ctx.subscribe_vision(received.append, include_raw_frame=False)
    hub.publish_frame(VisionFrame(timestamp=1.0), raw_frame=b"secret-pixels")
    assert len(received) == 1
    assert received[0].raw_frame is None

    # Grant playback (but NOT volume): play() works, adjust_volume() denied
    perms.set_grants(pid, [Capability.VISION_LANDMARKS_READ, Capability.MEDIA_PLAYBACK_CONTROL])
    media_proxy = ctx.get_media_controller()
    assert media_proxy.play().ok is True
    assert fake_media.played is True
    with pytest.raises(CapabilityDeniedError):
        media_proxy.adjust_volume(5)
    assert fake_media.vol_calls == 0

    # Revoking context removes all subscriptions cleanly
    ctx.revoke_all(mark_revoked=True)
    assert hub.subscriber_count == 0
