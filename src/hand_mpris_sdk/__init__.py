"""Public Plugin SDK for Hand-MPRIS v2.0.

This package intentionally has zero third-party runtime dependencies so both
bundled first-party plugins and external third-party plugins can depend on
stable, strongly typed contracts without importing OpenCV, MediaPipe, or Qt.
"""

from __future__ import annotations

from hand_mpris_sdk.capabilities import (
    CAPABILITY_DESCRIPTIONS,
    Capability,
    CapabilityDeniedError,
    parse_capability,
)
from hand_mpris_sdk.contracts import (
    ActionHandler,
    BrowserTabService,
    HandMprisPlugin,
    InteractionModeHandler,
    MediaControlService,
    PluginContext,
    VisionSubscriber,
)
from hand_mpris_sdk.events import (
    TOPIC_ACTION_EXECUTED,
    TOPIC_CONFIG_UPDATED,
    TOPIC_MEDIA_STATUS_UPDATED,
    TOPIC_MODE_CHANGED,
    TOPIC_PLUGIN_STATE_CHANGED,
    TOPIC_SERVICE_STATE_CHANGED,
    EventHandler,
    PluginEvent,
    Subscription,
)
from hand_mpris_sdk.geometry import (
    HAND_CONNECTIONS,
    BasicHandPose,
    classify_basic_hand_pose,
    compute_palm_metrics,
    dist2d,
)
from hand_mpris_sdk.models import (
    CORE_MEDIA_MODE_ID,
    ActionFeedback,
    ActionSpec,
    ConfigValidationResult,
    HandLandmarkData,
    HealthStatus,
    InteractionModeSpec,
    MediaCommandResult,
    ModeFrameResult,
    OverlayRenderContext,
    PluginHealth,
    PluginMetadata,
    PluginState,
    UIContributionSpec,
    VisionFrame,
)

__version__ = "1.0.0"
SDK_API_VERSION = "1.0"

__all__ = [
    "__version__",
    "ActionFeedback",
    "ActionHandler",
    "ActionSpec",
    "BasicHandPose",
    "BrowserTabService",
    "CAPABILITY_DESCRIPTIONS",
    "CORE_MEDIA_MODE_ID",
    "Capability",
    "CapabilityDeniedError",
    "ConfigValidationResult",
    "EventHandler",
    "HAND_CONNECTIONS",
    "HandLandmarkData",
    "HandMprisPlugin",
    "HealthStatus",
    "InteractionModeHandler",
    "InteractionModeSpec",
    "MediaCommandResult",
    "MediaControlService",
    "ModeFrameResult",
    "OverlayRenderContext",
    "PluginContext",
    "PluginEvent",
    "PluginHealth",
    "PluginMetadata",
    "PluginState",
    "SDK_API_VERSION",
    "Subscription",
    "TOPIC_ACTION_EXECUTED",
    "TOPIC_CONFIG_UPDATED",
    "TOPIC_MEDIA_STATUS_UPDATED",
    "TOPIC_MODE_CHANGED",
    "TOPIC_PLUGIN_STATE_CHANGED",
    "TOPIC_SERVICE_STATE_CHANGED",
    "UIContributionSpec",
    "VisionFrame",
    "VisionSubscriber",
    "classify_basic_hand_pose",
    "compute_palm_metrics",
    "dist2d",
    "parse_capability",
]
