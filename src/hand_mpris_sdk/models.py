"""Immutable data contracts shared between Hand-MPRIS core and plugins."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType
from typing import Any, Callable, Mapping

from hand_mpris_sdk.capabilities import Capability

CORE_MEDIA_MODE_ID = "core.media"


def _freeze_mapping(data: Mapping[str, Any] | None) -> Mapping[str, Any]:
    if not data:
        return MappingProxyType({})
    return MappingProxyType(dict(data))


class PluginState(str, Enum):
    """Explicit lifecycle state of a discovered plugin."""

    INSTALLED = "installed"
    ENABLED = "enabled"
    ACTIVE = "active"
    DISABLED = "disabled"
    FAILED = "failed"
    INCOMPATIBLE = "incompatible"


class HealthStatus(str, Enum):
    """Operational health status reported by a plugin."""

    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    STOPPED = "stopped"


@dataclass(frozen=True)
class PluginHealth:
    """Point-in-time health report returned by a plugin."""

    status: HealthStatus = HealthStatus.HEALTHY
    message: str = ""
    details: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))
    checked_at: float = field(default_factory=time.time)

    def __post_init__(self) -> None:
        object.__setattr__(self, "details", _freeze_mapping(self.details))


@dataclass(frozen=True)
class PluginMetadata:
    """Immutable metadata describing a plugin's identity and declared contract."""

    id: str
    name: str
    version: str
    api_version: str
    description: str
    author: str
    platforms: tuple[str, ...] = ("linux", "windows")
    capabilities: tuple[Capability, ...] = ()
    dependencies: tuple[str, ...] = ()
    bundled: bool = False
    homepage: str = ""
    license: str = ""


@dataclass(frozen=True)
class ConfigValidationResult:
    """Outcome of validating plugin-specific configuration data."""

    valid: bool
    errors: tuple[str, ...] = ()
    normalized: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        object.__setattr__(self, "errors", tuple(str(e) for e in self.errors))
        object.__setattr__(self, "normalized", _freeze_mapping(self.normalized))

    @classmethod
    def ok(cls, normalized: Mapping[str, Any] | None = None) -> "ConfigValidationResult":
        return cls(valid=True, errors=(), normalized=normalized or {})

    @classmethod
    def fail(cls, *errors: str) -> "ConfigValidationResult":
        return cls(valid=False, errors=tuple(errors), normalized={})


@dataclass(frozen=True)
class HandLandmarkData:
    """Immutable 21-point normalized hand landmarks for a single detected hand."""

    landmarks: tuple[tuple[float, float, float], ...]
    handedness: str = ""  # "Left", "Right", or ""
    confidence: float = 0.0


@dataclass(frozen=True)
class VisionFrame:
    """Immutable hand-tracking frame emitted by the core shared vision pipeline.

    ``raw_frame`` is ``None`` by default to avoid unnecessary image copies and
    enforce least privilege. It is populated only for subscribers that declare
    and hold ``Capability.CAMERA_FRAMES_READ`` and explicitly request raw frames.
    """

    timestamp: float
    hands: tuple[HandLandmarkData, ...] = ()
    pose_hint: str = ""
    mirrored: bool = True
    frame_width: int = 0
    frame_height: int = 0
    raw_frame: Any = None

    @property
    def primary_hand(self) -> HandLandmarkData | None:
        return self.hands[0] if self.hands else None

    @property
    def hand_count(self) -> int:
        return len(self.hands)


@dataclass(frozen=True)
class InteractionModeSpec:
    """Descriptor for an interaction mode registered by core or a plugin."""

    mode_id: str
    display_name: str
    description: str
    plugin_id: str
    exclusive: bool = True
    icon: str = ""


@dataclass(frozen=True)
class ActionSpec:
    """Descriptor for a callable action registered by a plugin."""

    action_id: str
    display_name: str
    description: str
    plugin_id: str


@dataclass(frozen=True)
class UIContributionSpec:
    """Declarative UI contribution registered by an active plugin.

    ``slot`` identifies the host UI extension point, such as:
    ``"sidebar_tab"``, ``"settings_section"``, ``"dashboard_card"``, or
    ``"overlay_renderer"``. ``factory`` is invoked strictly on the Qt main
    thread when the UI host materializes the contribution.
    """

    contribution_id: str
    plugin_id: str
    slot: str
    title: str
    icon: str = ""
    order: int = 100
    factory: Callable[[Any], Any] | None = None


@dataclass(frozen=True)
class MediaCommandResult:
    """Result of executing a playback or volume command through core media control."""

    ok: bool
    action: str
    target: str = ""
    detail: str = ""
    volume_level: float | None = None


@dataclass(frozen=True)
class ActionFeedback:
    """Discrete feedback emitted by a plugin action or interaction mode for UI/logging."""

    ok: bool
    action: str
    target: str = ""
    detail: str = ""
    volume_level: float | None = None
    volume_backend: str = ""


@dataclass(frozen=True)
class ModeFrameResult:
    """Standardized per-frame output returned by an active ``InteractionModeHandler``."""

    pose_label: str = ""
    state: str = "Active"
    countdown_sec: float = 0.0
    snapshot: Any = None
    actions: tuple[ActionFeedback, ...] = ()
    status_extra: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        object.__setattr__(self, "status_extra", _freeze_mapping(self.status_extra))


@dataclass(frozen=True)
class OverlayRenderContext:
    """Arguments passed to a plugin's ``overlay_renderer`` UI contribution."""

    canvas: Any  # Mutable BGR numpy ndarray copy for drawing
    vision_frame: VisionFrame
    snapshot: Any
    last_action_text: str = ""
    skeleton_bgr: tuple[int, int, int] = (232, 185, 206)
    joint_bgr: tuple[int, int, int] = (205, 115, 155)
    trail_bgr: tuple[int, int, int] = (238, 165, 200)
    badge_bgr: tuple[int, int, int] = (65, 40, 88)
    extra: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        object.__setattr__(self, "extra", _freeze_mapping(self.extra))
