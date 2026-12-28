"""Bundled Picture Capture plugin implementing the public ``HandMprisPlugin`` SDK."""

from __future__ import annotations

import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Mapping

from hand_mpris_sdk import (
    ActionFeedback,
    ActionSpec,
    Capability,
    ConfigValidationResult,
    HandMprisPlugin,
    HealthStatus,
    InteractionModeSpec,
    ModeFrameResult,
    PluginContext,
    PluginHealth,
    PluginMetadata,
    UIContributionSpec,
    VisionFrame,
)

from .capture import (
    PictureCaptureController,
    PictureConfig,
    PictureSnapshot,
    build_picture_folder,
    build_picture_path,
    save_picture,
)
from .overlay import render_picture_overlay

PLUGIN_ID = "io.handmpris.picture-capture"
MODE_ID = PLUGIN_ID
PREVIEW_PATH_ACTION_ID = f"{PLUGIN_ID}.preview_path"
CANCEL_COUNTDOWN_ACTION_ID = f"{PLUGIN_ID}.cancel_countdown"


class _PictureInteractionMode:
    """Exclusive interaction mode handler for hands-free webcam photo capture."""

    def __init__(self, plugin: "PictureCapturePlugin") -> None:
        self._plugin = plugin
        self._spec = InteractionModeSpec(
            mode_id=MODE_ID,
            display_name="Picture Capture",
            description="Hands-free countdown photo timer triggered by Open → Closed hand.",
            plugin_id=PLUGIN_ID,
            exclusive=True,
            icon="▣",
        )

    @property
    def mode_spec(self) -> InteractionModeSpec:
        return self._spec

    def on_enter(self) -> None:
        self._plugin.reset_controller()

    def on_vision_frame(self, frame: VisionFrame) -> ModeFrameResult:
        return self._plugin.process_mode_frame(frame)

    def on_exit(self) -> None:
        self._plugin.reset_controller()

    def reset(self) -> None:
        self._plugin.reset_controller()


class PictureCapturePlugin(HandMprisPlugin):
    """First-party bundled Picture Capture plugin built strictly on ``hand_mpris_sdk``."""

    def __init__(self, output_base_dir: Path | None = None) -> None:
        self._metadata = PluginMetadata(
            id=PLUGIN_ID,
            name="Picture Capture",
            version="2.0.0",
            api_version="1.0",
            description=(
                "Hands-free webcam photo countdown triggered by an Open to Closed "
                "hand gesture, saved by date into your Pictures folder."
            ),
            author="Hand-MPRIS",
            platforms=("linux", "windows"),
            capabilities=(
                Capability.VISION_LANDMARKS_READ,
                Capability.CAMERA_FRAMES_READ,
                Capability.FILESYSTEM_PICTURES_WRITE,
            ),
            dependencies=(),
            bundled=True,
            license="MIT",
        )
        self._lock = threading.Lock()
        self._ctx: PluginContext | None = None
        self._output_base_dir = output_base_dir
        self._pic_config = PictureConfig().clamp()
        self._controller: PictureCaptureController | None = None
        self._active = False
        self._photos_saved = 0
        self._last_saved_path: str = ""

    @property
    def metadata(self) -> PluginMetadata:
        return self._metadata

    @property
    def controller(self) -> PictureCaptureController | None:
        with self._lock:
            return self._controller

    def validate_config(self, config: Mapping[str, Any]) -> ConfigValidationResult:
        if not isinstance(config, Mapping):
            return ConfigValidationResult.fail("Picture Capture config must be a mapping")
        errors: list[str] = []

        raw_cd = config.get("countdown_sec", config.get("picture_countdown_sec", 3))
        if isinstance(raw_cd, bool) or not isinstance(raw_cd, (int, float)):
            errors.append("'countdown_sec' must be a number between 1 and 15")
            cd_val = 3
        else:
            cd_val = int(round(raw_cd))
            if not (1 <= cd_val <= 15):
                errors.append("'countdown_sec' must be between 1 and 15")

        raw_fmt = config.get("date_format", config.get("picture_date_format", "dd-MM-yy"))
        if not isinstance(raw_fmt, str) or not raw_fmt.strip():
            errors.append("'date_format' must be a non-empty string")
            fmt_val = "dd-MM-yy"
        else:
            fmt_val = raw_fmt.strip()

        raw_resp = config.get("pose_responsiveness", 0.65)
        if isinstance(raw_resp, bool) or not isinstance(raw_resp, (int, float)):
            errors.append("'pose_responsiveness' must be a float in [0.1, 1.0]")
            resp_val = 0.65
        else:
            resp_val = max(0.1, min(1.0, float(raw_resp)))

        raw_win = config.get("open_close_window_sec", 1.00)
        if isinstance(raw_win, bool) or not isinstance(raw_win, (int, float)):
            errors.append("'open_close_window_sec' must be a float in [0.4, 2.5]")
            win_val = 1.0
        else:
            win_val = max(0.4, min(2.5, float(raw_win)))

        if errors:
            return ConfigValidationResult.fail(*errors)

        normalized: dict[str, Any] = {
            "countdown_sec": cd_val,
            "date_format": fmt_val,
            "pose_responsiveness": resp_val,
            "open_close_window_sec": win_val,
        }
        if "output_base_dir" in config and config["output_base_dir"]:
            normalized["output_base_dir"] = str(config["output_base_dir"])
        return ConfigValidationResult.ok(normalized)

    def _apply_config_locked(self, config: Mapping[str, Any]) -> None:
        self._pic_config = PictureConfig(
            picture_countdown_sec=int(
                config.get("countdown_sec", config.get("picture_countdown_sec", 3))
            ),
            picture_date_format=str(
                config.get("date_format", config.get("picture_date_format", "dd-MM-yy"))
            ),
            pose_responsiveness=float(config.get("pose_responsiveness", 0.65)),
            open_close_window_sec=float(config.get("open_close_window_sec", 1.00)),
        ).clamp()
        if config.get("output_base_dir"):
            self._output_base_dir = Path(str(config["output_base_dir"]))
        if self._controller is not None:
            self._controller.update_config(self._pic_config)

    def on_config_updated(self, config: Mapping[str, Any]) -> None:
        with self._lock:
            self._apply_config_locked(config)

    def initialize(self, context: PluginContext) -> None:
        with self._lock:
            self._ctx = context
            self._apply_config_locked(context.config)

    def activate(self) -> None:
        with self._lock:
            if self._ctx is None:
                raise RuntimeError("PictureCapturePlugin must be initialized before activate()")
            if self._active:
                return
            ctx = self._ctx

        ctx.require_capability(Capability.VISION_LANDMARKS_READ)
        ctx.require_capability(Capability.CAMERA_FRAMES_READ)
        ctx.require_capability(Capability.FILESYSTEM_PICTURES_WRITE)

        with self._lock:
            self._controller = PictureCaptureController(self._pic_config)
            self._active = True

        ctx.acquire_resource("shutter_timer", self.reset_controller)
        ctx.register_interaction_mode(_PictureInteractionMode(self))
        ctx.register_action(
            ActionSpec(
                action_id=PREVIEW_PATH_ACTION_ID,
                display_name="Preview Picture Output Path",
                description="Return the formatted path where the next captured photo will be saved.",
                plugin_id=PLUGIN_ID,
            ),
            self.preview_output_path,
        )
        ctx.register_action(
            ActionSpec(
                action_id=CANCEL_COUNTDOWN_ACTION_ID,
                display_name="Cancel Photo Countdown",
                description="Cancel any active photo countdown timer.",
                plugin_id=PLUGIN_ID,
            ),
            self.reset_controller,
        )
        ctx.register_ui_contribution(
            UIContributionSpec(
                contribution_id=f"{PLUGIN_ID}.sidebar_tab",
                plugin_id=PLUGIN_ID,
                slot="sidebar_tab",
                title="Picture",
                icon="▣",
                order=30,
            )
        )
        ctx.register_ui_contribution(
            UIContributionSpec(
                contribution_id=f"{PLUGIN_ID}.overlay_renderer",
                plugin_id=PLUGIN_ID,
                slot="overlay_renderer",
                title="Picture Countdown Overlay",
                order=30,
                factory=lambda overlay_ctx: render_picture_overlay(overlay_ctx),
            )
        )

    def deactivate(self) -> None:
        with self._lock:
            if not self._active and self._controller is None:
                return
            self._active = False
            if self._controller is not None:
                self._controller.reset()
                self._controller = None

    def shutdown(self) -> None:
        self.deactivate()
        with self._lock:
            self._ctx = None

    def reset_controller(self) -> None:
        with self._lock:
            if self._controller is not None:
                self._controller.reset()

    def preview_output_path(self) -> str:
        with self._lock:
            fmt = self._pic_config.picture_date_format
            base = self._output_base_dir
        return str(build_picture_path(dt=datetime.now(), date_format=fmt, base_dir=base))

    def output_folder(self) -> Path:
        with self._lock:
            fmt = self._pic_config.picture_date_format
            base = self._output_base_dir
        return build_picture_folder(dt=datetime.now(), date_format=fmt, base_dir=base)

    def process_mode_frame(self, frame: VisionFrame) -> ModeFrameResult:
        with self._lock:
            ctrl = self._controller
            ctx = self._ctx
            fmt = self._pic_config.picture_date_format
            base = self._output_base_dir

        if ctrl is None:
            return ModeFrameResult(pose_label="Idle", state="Active")

        snap: PictureSnapshot = ctrl.update(frame)
        actions: list[ActionFeedback] = []

        if snap.trigger_capture:
            if ctx is not None:
                ctx.require_capability(Capability.CAMERA_FRAMES_READ)
                ctx.require_capability(Capability.FILESYSTEM_PICTURES_WRITE)
            if frame.raw_frame is None:
                fb = ActionFeedback(
                    ok=False,
                    action="picture_capture",
                    target="Camera",
                    detail="Save failed: raw camera frame unavailable",
                )
            else:
                try:
                    saved = save_picture(
                        frame.raw_frame,
                        date_format=fmt,
                        base_dir=base,
                    )
                    with self._lock:
                        self._photos_saved += 1
                        self._last_saved_path = str(saved)
                    fb = ActionFeedback(
                        ok=True,
                        action="picture_capture",
                        target="Camera",
                        detail=f"Saved {saved.name}",
                    )
                except Exception as exc:
                    fb = ActionFeedback(
                        ok=False,
                        action="picture_capture",
                        target="Camera",
                        detail=f"Save failed: {exc}",
                    )
            actions.append(fb)
            if ctx is not None:
                ctx.emit_action_feedback(fb)

        state = "Countdown" if snap.counting_down else "Active"
        pose_label = (
            f"Timer {snap.remaining_sec:.1f}s" if snap.counting_down else snap.pose.value
        )
        return ModeFrameResult(
            pose_label=pose_label,
            state=state,
            countdown_sec=snap.remaining_sec,
            snapshot=snap,
            actions=tuple(actions),
        )

    def health(self) -> PluginHealth:
        with self._lock:
            status = HealthStatus.HEALTHY if self._active else HealthStatus.STOPPED
            return PluginHealth(
                status=status,
                message="Ready" if self._active else "Stopped",
                details={
                    "photos_saved": self._photos_saved,
                    "last_saved_path": self._last_saved_path,
                    "counting_down": bool(self._controller and self._controller.is_counting_down),
                },
            )
