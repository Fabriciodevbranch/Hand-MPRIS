"""Background gesture-tracking service controller with shared vision pipeline & plugin host."""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable

import numpy as np

from hand_mpris.camera import CameraCapture
from hand_mpris.config import AppConfig
from hand_mpris.gestures import (
    GestureEvent,
    GestureRecognizer,
    GestureSnapshot,
    GestureType,
    HandPose,
)
from hand_mpris.mpris import ActionResult, MprisController
from hand_mpris.platform_info import trim_process_memory
from hand_mpris.plugin_runtime.config_migration import (
    BUNDLED_AIR_MOUSE_ID,
    BUNDLED_PICTURE_CAPTURE_ID,
    BUNDLED_VOICE_ASSISTANT_ID,
)
from hand_mpris.plugin_runtime.installer import default_external_plugins_dir
from hand_mpris.plugin_runtime.manager import PluginManager
from hand_mpris.plugin_runtime.vision_hub import build_vision_frame
from hand_mpris.plugins.bundled import BUNDLED_PLUGINS_DIR
from hand_mpris.tab_manager import ManagedTabManager
from hand_mpris.tracker import HandFrame, HandTracker
from hand_mpris_sdk.capabilities import Capability
from hand_mpris_sdk.events import (
    TOPIC_ACTION_EXECUTED,
    TOPIC_SERVICE_STATE_CHANGED,
    PluginEvent,
)
from hand_mpris_sdk.models import (
    CORE_MEDIA_MODE_ID,
    ModeFrameResult,
    PluginState,
    VisionFrame,
)

logger = logging.getLogger(__name__)

AnySnapshot = Any

_LEGACY_MODE_TO_ID: dict[str, str] = {
    "mpris": CORE_MEDIA_MODE_ID,
    "mouse": BUNDLED_AIR_MOUSE_ID,
    "picture": BUNDLED_PICTURE_CAPTURE_ID,
}
_ID_TO_LEGACY_MODE: dict[str, str] = {v: k for k, v in _LEGACY_MODE_TO_ID.items()}


@dataclass(frozen=True)
class ServiceStatus:
    running: bool
    state: str  # "Stopped", "Starting", "Active", "Listening", "Countdown", "Error"
    camera_path: str = ""
    fps: float = 0.0
    hand_pose: HandPose = HandPose.NONE
    listening: bool = False
    error: str = ""
    app_mode: str = "mpris"
    pose_label: str = ""
    countdown_sec: float = 0.0
    mouse_backend: str = ""
    hand_confidence: float = 0.0
    handedness: str = ""
    camera_format: str = ""


class _CoreMediaAdapter:
    """Routes plugin MediaControlService calls through GestureService's core media + Spotify fallback."""

    def __init__(self, service: "GestureService") -> None:
        self._service = service

    def play(self, _preferred_player: str = "") -> ActionResult:
        return self._service.trigger_media_action("play")

    def pause(self, _preferred_player: str = "") -> ActionResult:
        return self._service.trigger_media_action("pause")

    def next_track(self, _preferred_player: str = "") -> ActionResult:
        return self._service.trigger_media_action("next")

    def previous_track(self, _preferred_player: str = "") -> ActionResult:
        return self._service.trigger_media_action("previous")

    def adjust_volume(
        self,
        delta_percent: int,
        _preferred_player: str = "",
        _fallback_system: bool = True,
    ) -> ActionResult:
        return self._service.trigger_volume_action(delta_percent)


class _VoiceCompatProxy:
    """Lightweight facade keeping legacy ``service._voice`` hooks working over the plugin & core bridge."""

    def __init__(self, service: "GestureService") -> None:
        self._service = service

    @property
    def tab_manager(self) -> ManagedTabManager:
        return self._service.tab_manager

    @property
    def _tab_manager(self) -> ManagedTabManager:
        return self._service._tab_manager

    @_tab_manager.setter
    def _tab_manager(self, value: ManagedTabManager) -> None:
        self._service._tab_manager = value

    @property
    def is_extension_connected(self) -> bool:
        return self._service.tab_manager.is_extension_connected

    @property
    def is_recording(self) -> bool:
        inst = self._service._get_active_plugin_instance(BUNDLED_VOICE_ASSISTANT_ID)
        return bool(getattr(inst, "is_recording", False)) if inst is not None else False

    @property
    def whisper_status(self) -> str:
        inst = self._service._get_active_plugin_instance(BUNDLED_VOICE_ASSISTANT_ID)
        return str(getattr(inst, "whisper_status", "Disabled")) if inst is not None else "Disabled"

    def start_bridge(self) -> bool:
        return self._service.tab_manager.start_bridge()

    def stop_bridge(self) -> None:
        self._service.tab_manager.stop()

    def preload_whisper(self, model_size: str = "base") -> None:
        inst = self._service._get_active_plugin_instance(BUNDLED_VOICE_ASSISTANT_ID)
        if inst is not None and hasattr(inst, "preload_whisper"):
            inst.preload_whisper(model_size)

    def unload_whisper(self) -> None:
        inst = self._service._get_active_plugin_instance(BUNDLED_VOICE_ASSISTANT_ID)
        if inst is not None and hasattr(inst, "unload_whisper"):
            inst.unload_whisper()

    def cancel(self) -> None:
        inst = self._service._get_active_plugin_instance(BUNDLED_VOICE_ASSISTANT_ID)
        if inst is not None and hasattr(inst, "cancel_listening"):
            inst.cancel_listening()


class GestureService:
    """Manages webcam capture, MediaPipe tracking, core media gestures, and the plugin runtime."""

    def __init__(
        self,
        config: AppConfig,
        mpris: MprisController,
        on_status: Callable[[ServiceStatus], None] | None = None,
        on_frame: Callable[[np.ndarray, HandFrame, AnySnapshot], None] | None = None,
        on_action: Callable[[GestureEvent | None, ActionResult], None] | None = None,
        plugin_manager: PluginManager | None = None,
        tab_manager: ManagedTabManager | None = None,
    ) -> None:
        self._config = config.clamp()
        self._mpris = mpris
        self._on_status = on_status
        self._on_frame = on_frame
        self._on_action = on_action

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._run_event = threading.Event()
        self._session_done = threading.Event()
        self._session_done.set()
        self._shutdown_event = threading.Event()
        self._reopen_camera_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._active: bool = False
        self._tracker_lock = threading.Lock()
        self._tracker: HandTracker | None = None

        # Core owns the localhost browser bridge directly so Spotify Web Connect
        # fallback keeps working even when Voice Assistant plugin is disabled.
        self._tab_manager = tab_manager or ManagedTabManager()
        self._recognizer = GestureRecognizer(self._config)
        self._preview_enabled = self._config.show_preview

        # Plugin runtime host: owns bundled + optional external plugins cleanly
        self._owns_plugin_manager = plugin_manager is None
        if plugin_manager is None:
            self._plugin_manager = PluginManager(
                bundled_dirs=[BUNDLED_PLUGINS_DIR],
                external_dirs=[default_external_plugins_dir()],
                media_controller=_CoreMediaAdapter(self),
                tab_manager=self._tab_manager,
            )
            self._plugin_manager.discover()
        else:
            self._plugin_manager = plugin_manager

        self._plugin_action_sub = self._plugin_manager.event_bus.subscribe(
            TOPIC_ACTION_EXECUTED,
            self._on_plugin_action_event,
            owner_id="core.service",
        )

        # Backward-compatible facade for legacy callers/tests
        self._voice = _VoiceCompatProxy(self)

        # Sync initial bundled plugin enablement strictly from config (lazy: disabled plugins stay unloaded)
        self._sync_bundled_plugins_from_config(self._config, service_running=False)

    @property
    def plugin_manager(self) -> PluginManager:
        return self._plugin_manager

    @property
    def tab_manager(self) -> ManagedTabManager:
        return self._tab_manager

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._active

    @property
    def is_listening(self) -> bool:
        return self._voice.is_recording

    @property
    def is_extension_connected(self) -> bool:
        return self._tab_manager.is_extension_connected

    @property
    def extension_version(self) -> str:
        return self._tab_manager.extension_version

    @property
    def has_spotify_web_tab(self) -> bool:
        return self._tab_manager.has_spotify_web_tab

    @property
    def mouse_backend_label(self) -> str:
        inst = self._get_active_plugin_instance(BUNDLED_AIR_MOUSE_ID)
        if inst is not None and hasattr(inst, "backend_label"):
            return str(inst.backend_label)
        return "Inactive"

    def ensure_bridge_started(self) -> bool:
        """Ensure the core localhost browser extension bridge is running."""
        return self._voice.start_bridge()

    @property
    def whisper_status(self) -> str:
        return self._voice.whisper_status

    def set_preview_enabled(self, enabled: bool) -> None:
        with self._lock:
            self._preview_enabled = bool(enabled)

    def _get_active_plugin_instance(self, plugin_id: str) -> Any | None:
        rec = self._plugin_manager.get_plugin(plugin_id)
        if rec is not None and rec.state == PluginState.ACTIVE:
            return rec.instance
        return None

    def _build_bundled_plugin_configs(self, cfg: AppConfig) -> dict[str, dict[str, Any]]:
        return {
            BUNDLED_PICTURE_CAPTURE_ID: {
                "countdown_sec": cfg.picture_countdown_sec,
                "date_format": cfg.picture_date_format,
                "pose_responsiveness": cfg.pose_responsiveness,
                "open_close_window_sec": cfg.open_close_window_sec,
            },
            BUNDLED_AIR_MOUSE_ID: {
                "primary_hand": cfg.mouse_primary_hand,
                "tracking_mode": cfg.mouse_tracking_mode,
                "sensitivity": cfg.mouse_sensitivity,
                "smoothing": cfg.mouse_smoothing,
                "pinch_sensitivity": cfg.mouse_pinch_sensitivity,
                "active_margin": cfg.mouse_active_margin,
                "drag_enabled": cfg.mouse_drag_enabled,
                "frame_width": cfg.frame_width,
                "frame_height": cfg.frame_height,
            },
            BUNDLED_VOICE_ASSISTANT_ID: {
                "browser": cfg.voice_browser,
                "language": cfg.voice_language,
                "auto_language": cfg.voice_auto_language,
                "whisper_model": cfg.voice_whisper_model,
                "default_music_service": cfg.voice_default_music_service,
                "search_engine": cfg.voice_search_engine,
                "site_shortcuts": dict(cfg.voice_site_shortcuts),
                "volume_step_percent": cfg.volume_step_percent,
                "circular_volume": cfg.experimental_circular_volume,
                "pose_debounce_frames": cfg.pose_debounce_frames,
            },
        }

    def _sync_bundled_plugins_from_config(
        self,
        cfg: AppConfig,
        *,
        service_running: bool,
    ) -> None:
        """Align bundled plugin states & exclusive interaction mode with AppConfig."""
        pm = self._plugin_manager
        plugin_cfgs = self._build_bundled_plugin_configs(cfg)

        for pid, pcfg in plugin_cfgs.items():
            if pm.get_plugin(pid) is not None:
                try:
                    pm.update_plugin_config(pid, pcfg)
                except Exception as exc:
                    logger.warning("Failed updating config for plugin '%s': %s", pid, exc)

        # 1. Exclusive interaction mode plugin activation / deactivation
        target_mode = _LEGACY_MODE_TO_ID.get(cfg.app_mode, cfg.app_mode)
        if target_mode == BUNDLED_AIR_MOUSE_ID and pm.get_plugin(BUNDLED_AIR_MOUSE_ID) is not None:
            pm.activate(BUNDLED_AIR_MOUSE_ID)
            if pm.mode_manager.has_mode(BUNDLED_AIR_MOUSE_ID):
                pm.mode_manager.switch_mode(BUNDLED_AIR_MOUSE_ID)
            if pm.get_plugin(BUNDLED_PICTURE_CAPTURE_ID) is not None:
                pic_rec = pm.get_plugin(BUNDLED_PICTURE_CAPTURE_ID)
                if pic_rec is not None and pic_rec.state == PluginState.ACTIVE:
                    pm.disable(BUNDLED_PICTURE_CAPTURE_ID)
        elif (
            target_mode == BUNDLED_PICTURE_CAPTURE_ID
            and pm.get_plugin(BUNDLED_PICTURE_CAPTURE_ID) is not None
        ):
            pm.activate(BUNDLED_PICTURE_CAPTURE_ID)
            if pm.mode_manager.has_mode(BUNDLED_PICTURE_CAPTURE_ID):
                pm.mode_manager.switch_mode(BUNDLED_PICTURE_CAPTURE_ID)
            if pm.get_plugin(BUNDLED_AIR_MOUSE_ID) is not None:
                mouse_rec = pm.get_plugin(BUNDLED_AIR_MOUSE_ID)
                if mouse_rec is not None and mouse_rec.state == PluginState.ACTIVE:
                    pm.disable(BUNDLED_AIR_MOUSE_ID)
        elif target_mode != CORE_MEDIA_MODE_ID and pm.mode_manager.has_mode(target_mode):
            pm.mode_manager.switch_mode(target_mode)
        else:
            if pm.mode_manager.active_mode_id != CORE_MEDIA_MODE_ID:
                pm.mode_manager.switch_mode(CORE_MEDIA_MODE_ID)
            for optional_mode_pid in (BUNDLED_AIR_MOUSE_ID, BUNDLED_PICTURE_CAPTURE_ID):
                rec = pm.get_plugin(optional_mode_pid)
                if rec is not None and rec.state == PluginState.ACTIVE:
                    pm.disable(optional_mode_pid)

        # 2. Voice Assistant background plugin activation / deactivation
        voice_rec = pm.get_plugin(BUNDLED_VOICE_ASSISTANT_ID)
        if voice_rec is not None:
            if cfg.app_mode == "mpris" and cfg.experimental_voice_search:
                if voice_rec.state != PluginState.ACTIVE:
                    pm.activate(BUNDLED_VOICE_ASSISTANT_ID)
            else:
                if voice_rec.state == PluginState.ACTIVE:
                    pm.disable(BUNDLED_VOICE_ASSISTANT_ID)

        # 3. Whisper preload/unload policy (only load while service is actively running)
        if cfg.app_mode == "mpris" and cfg.experimental_voice_search:
            self._voice.start_bridge()
            if service_running and cfg.voice_auto_language:
                self._voice.preload_whisper(cfg.voice_whisper_model)
            else:
                self._voice.unload_whisper()
        else:
            if self._voice.is_recording:
                self._voice.cancel()
            self._voice.unload_whisper()

    def _on_plugin_action_event(self, event: PluginEvent) -> None:
        payload = event.payload
        res = ActionResult(
            ok=bool(payload.get("ok", True)),
            action=str(payload.get("action", "plugin_action")),
            player_name=str(payload.get("target", "")),
            detail=str(payload.get("detail", "")),
            volume_backend=str(payload.get("volume_backend", "")),
            volume_level=payload.get("volume_level"),
        )
        self._emit_action(None, res)

    def update_config(self, config: AppConfig) -> None:
        """Apply updated settings live; hot-switch camera, mode, or plugin state seamlessly."""
        new_cfg = config.clamp()
        with self._lock:
            cam_changed = (
                new_cfg.camera_device != self._config.camera_device
                or new_cfg.mirror_video != self._config.mirror_video
                or new_cfg.frame_width != self._config.frame_width
                or new_cfg.frame_height != self._config.frame_height
                or new_cfg.camera_format != self._config.camera_format
            )
            mode_changed = new_cfg.app_mode != self._config.app_mode
            self._config = new_cfg
            self._preview_enabled = new_cfg.show_preview

            # Core GestureRecognizer only handles core media gestures when Voice plugin is active
            core_rec_cfg = self._core_recognizer_config(new_cfg)
            self._recognizer.update_config(core_rec_cfg)
            if mode_changed:
                self._recognizer.reset()

            service_running = self._active and not self._stop_event.is_set()
            if cam_changed and service_running:
                self._reopen_camera_event.set()

        self._sync_bundled_plugins_from_config(new_cfg, service_running=service_running)

    def _core_recognizer_config(self, cfg: AppConfig) -> AppConfig:
        """Return config view for core GestureRecognizer with voice triggers delegated to plugin."""
        if self._plugin_manager.get_plugin(BUNDLED_VOICE_ASSISTANT_ID) is not None:
            # Voice Assistant plugin handles 1-finger/2-finger gestures via VisionPipelineHub
            copy = AppConfig(**cfg.__dict__)
            copy.experimental_voice_search = False
            return copy.clamp()
        return cfg

    def start(self) -> None:
        with self._lock:
            if self._active:
                return
            self._active = True
            cfg = self._config
            self._stop_event.clear()
            self._shutdown_event.clear()
            self._session_done.clear()
            self._reopen_camera_event.clear()
            self._recognizer.update_config(self._core_recognizer_config(cfg))
            self._recognizer.reset()
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(
                    target=self._worker_loop,
                    name="hand-mpris-vision",
                    daemon=True,
                )
                self._thread.start()
            self._run_event.set()

        self._voice.start_bridge()
        self._plugin_manager.mode_manager.reset_active_mode()
        self._plugin_manager.event_bus.publish(
            TOPIC_SERVICE_STATE_CHANGED, {"running": True}, source="core.service"
        )
        if (
            cfg.app_mode == "mpris"
            and cfg.experimental_voice_search
            and cfg.voice_auto_language
        ):
            self._voice.preload_whisper(cfg.voice_whisper_model)

    def stop(self) -> None:
        with self._lock:
            was_active = self._active
            mode = self._config.app_mode
            self._active = False
            self._stop_event.set()
            self._run_event.clear()

        self._voice.cancel()
        self._voice.unload_whisper()
        self._plugin_manager.event_bus.publish(
            TOPIC_SERVICE_STATE_CHANGED, {"running": False}, source="core.service"
        )
        if was_active:
            self._session_done.wait(timeout=3.0)

        # Ensure active plugin mode releases held hardware/input states on service stop
        active_mode = self._plugin_manager.mode_manager.active_mode_id
        if active_mode != CORE_MEDIA_MODE_ID:
            handler = self._plugin_manager.mode_manager.active_handler
            try:
                handler.on_exit()
            except Exception:
                logger.exception("Error releasing active mode '%s' on stop", active_mode)

        trim_process_memory()
        self._emit_status(ServiceStatus(running=False, state="Stopped", app_mode=mode))

    def shutdown(self) -> None:
        """Stop tracking and shut down the persistent worker, tracker, bridge & all plugins."""
        self.stop()
        with self._lock:
            self._shutdown_event.set()
            self._run_event.set()
            thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=3.0)
        with self._lock:
            self._thread = None
        with self._tracker_lock:
            tracker = self._tracker
            self._tracker = None
        if tracker is not None:
            tracker.close()

        self._plugin_action_sub.unsubscribe()
        if self._owns_plugin_manager or hasattr(self._plugin_manager, "shutdown_all"):
            try:
                self._plugin_manager.shutdown_all()
            except Exception as exc:
                logger.warning("PluginManager shutdown error: %s", exc)
        self._voice.stop_bridge()
        self._voice.unload_whisper()
        trim_process_memory()

    def set_enabled(self, enabled: bool) -> None:
        if enabled:
            self.start()
        else:
            self.stop()

    def _emit_status(self, status: ServiceStatus) -> None:
        if self._on_status is not None:
            try:
                self._on_status(status)
            except Exception as exc:
                logger.debug("on_status callback failed: %s", exc)

    def _emit_action(self, event: GestureEvent | None, result: ActionResult) -> None:
        if self._on_action is not None:
            try:
                self._on_action(event, result)
            except Exception as exc:
                logger.debug("on_action callback failed: %s", exc)

    def trigger_media_action(self, action: str) -> ActionResult:
        """Manually trigger play/pause/next/previous using MPRIS + core Spotify Web fallback."""
        with self._lock:
            cfg = self._config
        result = self._dispatch_playback_action(action, cfg)
        self._emit_action(None, result)
        return result

    def trigger_volume_action(self, delta_percent: int) -> ActionResult:
        """Trigger core media/system volume adjustment."""
        with self._lock:
            cfg = self._config
        result = self._mpris.adjust_volume(
            int(delta_percent),
            cfg.preferred_player,
            cfg.fallback_system_volume,
        )
        self._emit_action(None, result)
        return result

    def _dispatch_playback_action(self, action: str, cfg: AppConfig) -> ActionResult:
        """Dispatch Play/Pause/Next/Previous to MPRIS2/GSMTC, falling back to core Spotify Web bridge."""
        if action == "play":
            result = self._mpris.play(cfg.preferred_player)
        elif action == "pause":
            result = self._mpris.pause(cfg.preferred_player)
        elif action == "next":
            result = self._mpris.next_track(cfg.preferred_player)
        elif action == "previous":
            result = self._mpris.previous_track(cfg.preferred_player)
        else:
            return ActionResult(False, action, "", f"Unknown playback action: {action}")

        if result.ok:
            return result

        # Core Spotify Web Connect fallback — works even when Voice Assistant plugin is disabled!
        no_mpris_player = not result.player_name
        allows_spotify = (
            not cfg.preferred_player
            or "spotify" in cfg.preferred_player.lower()
            or "chrom" in cfg.preferred_player.lower()
            or "firefox" in cfg.preferred_player.lower()
        )
        if no_mpris_player and allows_spotify and self._tab_manager.is_extension_connected:
            ext_res = self._tab_manager.send_media_command(action)
            if ext_res.ok:
                return ActionResult(True, action, "Spotify Web", ext_res.detail)

        return result

    def _dispatch_event(self, event: GestureEvent, cfg: AppConfig) -> None:
        try:
            if event.gesture == GestureType.PLAY:
                result = self._dispatch_playback_action("play", cfg)
            elif event.gesture == GestureType.PAUSE:
                result = self._dispatch_playback_action("pause", cfg)
            elif event.gesture == GestureType.NEXT:
                result = self._dispatch_playback_action("next", cfg)
            elif event.gesture == GestureType.PREVIOUS:
                result = self._dispatch_playback_action("previous", cfg)
            elif event.gesture == GestureType.VOLUME_UP:
                result = self._mpris.adjust_volume(
                    +cfg.volume_step_percent,
                    cfg.preferred_player,
                    cfg.fallback_system_volume,
                )
            elif event.gesture == GestureType.VOLUME_DOWN:
                result = self._mpris.adjust_volume(
                    -cfg.volume_step_percent,
                    cfg.preferred_player,
                    cfg.fallback_system_volume,
                )
            else:
                return
        except Exception as exc:
            result = ActionResult(False, event.gesture.value, "", f"Error: {exc}")

        logger.info("Gesture %s -> %s", event.gesture.value, result.detail)
        self._emit_action(event, result)

    def _open_camera_from_config(self) -> CameraCapture:
        with self._lock:
            cfg = self._config
        cam = CameraCapture(
            device=cfg.camera_device,
            width=cfg.frame_width,
            height=cfg.frame_height,
            fps=cfg.target_fps,
            mirror=cfg.mirror_video,
            pixel_format=cfg.camera_format,
        )
        cam.open()
        return cam

    def _get_or_create_tracker(self) -> HandTracker:
        """Return a persistent HandTracker instance so LiteRT/XNNPACK isn't leaked on restarts."""
        with self._tracker_lock:
            if self._tracker is None:
                self._tracker = HandTracker()
            return self._tracker

    def _build_frame_for_mode(
        self,
        hand_frame: HandFrame,
        bgr_frame: np.ndarray,
        cfg: AppConfig,
        *,
        plugin_id: str,
    ) -> VisionFrame:
        base = build_vision_frame(hand_frame, mirrored=cfg.mirror_video, raw_frame=bgr_frame)
        if self._plugin_manager.permissions.has_capability(
            plugin_id, Capability.CAMERA_FRAMES_READ
        ):
            return VisionFrame(
                timestamp=base.timestamp,
                hands=base.hands,
                pose_hint=base.pose_hint,
                mirrored=base.mirrored,
                frame_width=base.frame_width,
                frame_height=base.frame_height,
                raw_frame=bgr_frame,
            )
        return base

    def _publish_plugin_vision_frame(
        self,
        hand_frame: HandFrame,
        bgr_frame: np.ndarray,
        cfg: AppConfig,
        vframe: VisionFrame | None = None,
    ) -> None:
        """Feed background plugin vision subscribers without copying pixels unless authorized."""
        vision_hub = self._plugin_manager.vision_hub
        if vision_hub.subscriber_count <= 0:
            return
        frame_to_send = vframe or build_vision_frame(
            hand_frame,
            mirrored=cfg.mirror_video,
            raw_frame=bgr_frame,
        )
        vision_hub.publish_frame(frame_to_send, raw_frame=bgr_frame)

    def _worker_loop(self) -> None:
        """Persistent daemon worker reusing one OS thread & glibc arena across start/stop cycles."""
        while not self._shutdown_event.is_set():
            self._run_event.wait()
            if self._shutdown_event.is_set():
                break
            try:
                self._run_worker()
            finally:
                with self._lock:
                    self._active = False
                    self._run_event.clear()
                self._session_done.set()

    def _run_worker(self) -> None:
        with self._lock:
            init_mode = self._config.app_mode
        self._emit_status(ServiceStatus(running=True, state="Starting", app_mode=init_mode))
        camera: CameraCapture | None = None

        try:
            tracker = self._get_or_create_tracker()
            camera = self._open_camera_from_config()
            active_cam = camera.active_device_path
            active_fmt = camera.active_pixel_format
            self._emit_status(
                ServiceStatus(
                    running=True,
                    state="Active",
                    camera_path=active_cam,
                    app_mode=init_mode,
                    camera_format=active_fmt,
                )
            )

            fps_counter = 0
            fps_window_start = time.monotonic()
            measured_fps = 0.0
            last_status_emit = 0.0

            while not self._stop_event.is_set():
                if self._reopen_camera_event.is_set():
                    self._reopen_camera_event.clear()
                    with self._lock:
                        cur_mode = self._config.app_mode
                    self._emit_status(
                        ServiceStatus(running=True, state="Starting", app_mode=cur_mode)
                    )
                    if camera is not None:
                        camera.release()
                    self._recognizer.reset()
                    self._plugin_manager.mode_manager.reset_active_mode()
                    camera = self._open_camera_from_config()
                    active_cam = camera.active_device_path
                    active_fmt = camera.active_pixel_format
                    self._emit_status(
                        ServiceStatus(
                            running=True,
                            state="Active",
                            camera_path=active_cam,
                            app_mode=cur_mode,
                            camera_format=active_fmt,
                        )
                    )

                loop_start = time.monotonic()
                frame = camera.read()
                if frame is None:
                    time.sleep(0.03)
                    continue

                with self._lock:
                    cfg = self._config
                    preview = self._preview_enabled

                hand_frame = tracker.process(
                    frame, timestamp=loop_start, mirrored=cfg.mirror_video
                )

                mode_mgr = self._plugin_manager.mode_manager
                active_mode_id = mode_mgr.active_mode_id
                snapshot: AnySnapshot = None
                mode_result: ModeFrameResult | None = None

                if active_mode_id == CORE_MEDIA_MODE_ID:
                    # Feed passive background plugins (e.g., Voice Assistant, Telemetry) first
                    # so active voice capture can suppress conflicting core Open->Close Pause.
                    self._publish_plugin_vision_frame(hand_frame, frame, cfg)

                    if self._plugin_manager.is_core_gesture_suppressed:
                        with self._lock:
                            self._recognizer.reset()
                        snapshot = GestureSnapshot(
                            pose=HandPose.ONE_FINGER if self._voice.is_recording else HandPose.NONE,
                            raw_pose=HandPose.NONE,
                            palm_center=None,
                            palm_size=0.0,
                            trail=(),
                            events=(),
                        )
                    else:
                        with self._lock:
                            g_snap = self._recognizer.update(hand_frame)
                        snapshot = g_snap
                        for event in g_snap.events:
                            self._dispatch_event(event, cfg)
                else:
                    # Dynamic exclusive interaction mode (Air-Mouse, Picture Capture, or 3rd-party!)
                    handler = mode_mgr.active_handler
                    vframe = self._build_frame_for_mode(
                        hand_frame,
                        frame,
                        cfg,
                        plugin_id=handler.mode_spec.plugin_id,
                    )
                    raw_out = mode_mgr.dispatch_vision_frame(vframe)
                    if isinstance(raw_out, ModeFrameResult):
                        mode_result = raw_out
                        snapshot = raw_out.snapshot
                    else:
                        snapshot = raw_out
                    self._publish_plugin_vision_frame(hand_frame, frame, cfg, vframe=vframe)

                fps_counter += 1
                elapsed = loop_start - fps_window_start
                if elapsed >= 1.0:
                    measured_fps = fps_counter / elapsed
                    fps_counter = 0
                    fps_window_start = loop_start

                if preview and self._on_frame is not None and snapshot is not None:
                    try:
                        self._on_frame(frame, hand_frame, snapshot)
                    except Exception as exc:
                        logger.debug("on_frame callback failed: %s", exc)

                if (loop_start - last_status_emit) >= 0.16:
                    last_status_emit = loop_start
                    legacy_mode = _ID_TO_LEGACY_MODE.get(active_mode_id, active_mode_id)
                    if mode_result is not None:
                        raw_pose = getattr(snapshot, "pose", HandPose.NONE)
                        try:
                            hp = HandPose(raw_pose.value) if hasattr(raw_pose, "value") else HandPose.NONE
                        except ValueError:
                            hp = HandPose.NONE
                        self._emit_status(
                            ServiceStatus(
                                running=True,
                                state=mode_result.state,
                                camera_path=active_cam,
                                fps=measured_fps,
                                hand_pose=hp,
                                app_mode=legacy_mode,
                                pose_label=mode_result.pose_label,
                                countdown_sec=mode_result.countdown_sec,
                                mouse_backend=str(mode_result.status_extra.get("mouse_backend", "")),
                                hand_confidence=hand_frame.confidence,
                                handedness=hand_frame.handedness,
                                camera_format=active_fmt,
                            )
                        )
                    elif isinstance(snapshot, GestureSnapshot):
                        is_listening = self._voice.is_recording
                        self._emit_status(
                            ServiceStatus(
                                running=True,
                                state="Listening" if is_listening else "Active",
                                camera_path=active_cam,
                                fps=measured_fps,
                                hand_pose=snapshot.pose,
                                listening=is_listening,
                                app_mode="mpris",
                                pose_label=snapshot.pose.value,
                                hand_confidence=hand_frame.confidence,
                                handedness=hand_frame.handedness,
                                camera_format=active_fmt,
                            )
                        )

                frame_budget = 1.0 / max(10, cfg.target_fps)
                remaining = frame_budget - (time.monotonic() - loop_start)
                if remaining > 0.002:
                    time.sleep(remaining)

        except Exception as exc:
            logger.exception("GestureService worker failed")
            with self._lock:
                err_mode = self._config.app_mode
            self._emit_status(
                ServiceStatus(running=False, state="Error", error=str(exc), app_mode=err_mode)
            )
        finally:
            self._voice.cancel()
            self._voice.unload_whisper()
            active_mode = self._plugin_manager.mode_manager.active_mode_id
            if active_mode != CORE_MEDIA_MODE_ID:
                try:
                    self._plugin_manager.mode_manager.active_handler.on_exit()
                except Exception:
                    pass
            if camera is not None:
                camera.release()
                camera = None
            trim_process_memory()
            if self._stop_event.is_set():
                with self._lock:
                    end_mode = self._config.app_mode
                self._emit_status(
                    ServiceStatus(running=False, state="Stopped", app_mode=end_mode)
                )
