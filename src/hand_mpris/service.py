"""Background gesture-tracking service controller with hot camera & mode switching."""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from typing import Callable, Union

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
from hand_mpris.mouse_controller import MouseInputController
from hand_mpris.mouse_gestures import MouseGestureTracker, MouseSnapshot
from hand_mpris.mpris import ActionResult, MprisController
from hand_mpris.picture_mode import (
    PictureCaptureController,
    PictureSnapshot,
    save_picture,
)
from hand_mpris.platform_info import trim_process_memory
from hand_mpris.tracker import HandFrame, HandTracker
from hand_mpris.voice_search import VoiceSearchController, VoiceSearchResult

logger = logging.getLogger(__name__)

AnySnapshot = Union[GestureSnapshot, MouseSnapshot, PictureSnapshot]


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


class GestureService:
    """Manages webcam capture, MediaPipe tracking, and MPRIS / Mouse / Picture dispatch."""

    def __init__(
        self,
        config: AppConfig,
        mpris: MprisController,
        on_status: Callable[[ServiceStatus], None] | None = None,
        on_frame: Callable[[np.ndarray, HandFrame, AnySnapshot], None] | None = None,
        on_action: Callable[[GestureEvent | None, ActionResult], None] | None = None,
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

        self._recognizer = GestureRecognizer(self._config)
        self._mouse_tracker = MouseGestureTracker(self._config)
        self._mouse_input = MouseInputController()
        self._picture = PictureCaptureController(self._config)

        self._voice = VoiceSearchController()
        self._preview_enabled = self._config.show_preview

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._active

    @property
    def is_listening(self) -> bool:
        return self._voice.is_recording

    @property
    def is_extension_connected(self) -> bool:
        return self._voice.is_extension_connected

    @property
    def extension_version(self) -> str:
        return self._voice.tab_manager.extension_version

    @property
    def has_spotify_web_tab(self) -> bool:
        return self._voice.tab_manager.has_spotify_web_tab

    @property
    def mouse_backend_label(self) -> str:
        return self._mouse_input.backend_label

    def ensure_bridge_started(self) -> bool:
        """Ensure the localhost browser extension bridge is running."""
        return self._voice.start_bridge()

    @property
    def whisper_status(self) -> str:
        return self._voice.whisper_status

    def set_preview_enabled(self, enabled: bool) -> None:
        with self._lock:
            self._preview_enabled = bool(enabled)

    def update_config(self, config: AppConfig) -> None:
        """Apply updated settings live; hot-switch camera or mode seamlessly."""
        new_cfg = config.clamp()
        close_mouse = False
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

            self._recognizer.update_config(new_cfg)
            self._mouse_tracker.update_config(new_cfg)
            self._picture.update_config(new_cfg)

            if mode_changed:
                self._recognizer.reset()
                self._mouse_tracker.reset()
                self._picture.reset()
                if new_cfg.app_mode != "mpris" and self._voice.is_recording:
                    self._voice.cancel()
                if new_cfg.app_mode != "mouse":
                    close_mouse = True

            service_running = self._active and not self._stop_event.is_set()
            if new_cfg.app_mode == "mpris" and new_cfg.experimental_voice_search:
                self._voice.start_bridge()
                if service_running and new_cfg.voice_auto_language:
                    self._voice.preload_whisper(new_cfg.voice_whisper_model)
                else:
                    self._voice.unload_whisper()
            else:
                if self._voice.is_recording:
                    self._voice.cancel()
                self._voice.unload_whisper()

            if cam_changed and service_running:
                self._reopen_camera_event.set()

        if close_mouse:
            self._mouse_input.close()

    def start(self) -> None:
        with self._lock:
            if self._active:
                return
            self._active = True
            self._voice.start_bridge()
            if (
                self._config.app_mode == "mpris"
                and self._config.experimental_voice_search
                and self._config.voice_auto_language
            ):
                self._voice.preload_whisper(self._config.voice_whisper_model)
            self._stop_event.clear()
            self._shutdown_event.clear()
            self._session_done.clear()
            self._reopen_camera_event.clear()
            self._recognizer.reset()
            self._mouse_tracker.reset()
            self._picture.reset()
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(
                    target=self._worker_loop,
                    name="hand-mpris-vision",
                    daemon=True,
                )
                self._thread.start()
            self._run_event.set()

    def stop(self) -> None:
        with self._lock:
            was_active = self._active
            mode = self._config.app_mode
            self._active = False
            self._stop_event.set()
            self._run_event.clear()
        self._voice.cancel()
        self._voice.unload_whisper()
        if was_active:
            self._session_done.wait(timeout=3.0)
        self._mouse_input.close()
        trim_process_memory()
        self._emit_status(ServiceStatus(running=False, state="Stopped", app_mode=mode))

    def shutdown(self) -> None:
        """Stop tracking and shut down the persistent worker, tracker, bridge, mouse & Whisper."""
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
        self._mouse_input.close()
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
        """Manually trigger play/pause/next/previous using MPRIS + Spotify Web fallback."""
        with self._lock:
            cfg = self._config
        result = self._dispatch_playback_action(action, cfg)
        self._emit_action(None, result)
        return result

    def _dispatch_playback_action(self, action: str, cfg: AppConfig) -> ActionResult:
        """Dispatch Play/Pause/Next/Previous to MPRIS2, falling back to Spotify Web extension."""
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

        # Fallback: when Spotify Connect streams to another device, browsers unregister
        # their D-Bus MPRIS2 player; control the open.spotify.com tab via our extension!
        no_mpris_player = not result.player_name
        allows_spotify = (
            not cfg.preferred_player
            or "spotify" in cfg.preferred_player.lower()
            or "chrom" in cfg.preferred_player.lower()
            or "firefox" in cfg.preferred_player.lower()
        )
        if no_mpris_player and allows_spotify and self._voice.is_extension_connected:
            ext_res = self._voice.tab_manager.send_media_command(action)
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
            elif event.gesture == GestureType.VOICE_START:
                ok, msg = self._voice.start_listening()
                result = ActionResult(
                    ok,
                    "voice_start",
                    "Microphone",
                    "Listening… speak & close finger" if ok else msg,
                )
            elif event.gesture == GestureType.VOICE_STOP:
                result = ActionResult(
                    True,
                    "voice_stop",
                    "Voice Assistant",
                    "Processing speech…",
                )

                def _on_voice_progress(msg: str) -> None:
                    self._emit_action(
                        event,
                        ActionResult(True, "voice_search", "Voice Assistant", msg),
                    )

                def _on_voice_done(vres: VoiceSearchResult) -> None:
                    logger.info("Voice search result: %s", vres.detail)
                    self._emit_action(
                        event,
                        ActionResult(
                            vres.ok,
                            "voice_search",
                            vres.browser_used or "Voice Assistant",
                            vres.detail,
                        ),
                    )

                def _dispatch_voice_mpris(action: str) -> ActionResult:
                    if action in ("play", "pause", "next", "previous"):
                        return self._dispatch_playback_action(action, cfg)
                    if action == "volume_up":
                        return self._mpris.adjust_volume(
                            +cfg.volume_step_percent,
                            cfg.preferred_player,
                            cfg.fallback_system_volume,
                        )
                    if action == "volume_down":
                        return self._mpris.adjust_volume(
                            -cfg.volume_step_percent,
                            cfg.preferred_player,
                            cfg.fallback_system_volume,
                        )
                    return ActionResult(False, action, "", f"Unknown media action: {action}")

                self._voice.stop_and_search_async(
                    browser_cmd=cfg.voice_browser,
                    language=cfg.voice_language,
                    auto_language=cfg.voice_auto_language,
                    whisper_model=cfg.voice_whisper_model,
                    default_music_service=cfg.voice_default_music_service,
                    search_engine=cfg.voice_search_engine,
                    custom_site_shortcuts=cfg.voice_site_shortcuts,
                    on_media_command=_dispatch_voice_mpris,
                    on_status=_on_voice_progress,
                    on_complete=_on_voice_done,
                )
            elif event.gesture == GestureType.VOICE_CLOSE_TAB:
                def _close_worker() -> None:
                    tab_res = self._voice.close_last_tab()
                    logger.info("Close app tab -> %s (%s)", tab_res.status, tab_res.detail)
                    self._emit_action(
                        event,
                        ActionResult(
                            tab_res.ok,
                            "voice_close_tab",
                            "Browser",
                            tab_res.detail,
                        ),
                    )

                threading.Thread(
                    target=_close_worker,
                    name="hand-mpris-close-tab",
                    daemon=True,
                ).start()
                return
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
                # Handle live camera source switch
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
                    self._mouse_tracker.reset()
                    self._picture.reset()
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

                mode = cfg.app_mode
                snapshot: AnySnapshot

                if mode == "mouse":
                    self._mouse_input.ensure_open(cfg.mouse_tracking_mode)
                    with self._lock:
                        m_snap = self._mouse_tracker.update(hand_frame)
                    snapshot = m_snap
                    for mev in m_snap.events:
                        emitted, desc = self._mouse_input.dispatch(mev)
                        if emitted and desc:
                            self._emit_action(
                                None,
                                ActionResult(True, mev.event_type.value, "Mouse", desc),
                            )
                elif mode == "picture":
                    if self._mouse_input.is_ready:
                        self._mouse_input.close()
                    with self._lock:
                        p_snap = self._picture.update(hand_frame)
                    snapshot = p_snap
                    if p_snap.trigger_capture:
                        try:
                            saved = save_picture(
                                frame,
                                date_format=cfg.picture_date_format,
                            )
                            logger.info("Saved picture to %s", saved)
                            self._emit_action(
                                None,
                                ActionResult(
                                    True,
                                    "picture_capture",
                                    "Camera",
                                    f"Saved {saved.name}",
                                ),
                            )
                        except Exception as exc:
                            logger.exception("Failed to save captured picture")
                            self._emit_action(
                                None,
                                ActionResult(
                                    False,
                                    "picture_capture",
                                    "Camera",
                                    f"Save failed: {exc}",
                                ),
                            )
                else:
                    if self._mouse_input.is_ready:
                        self._mouse_input.close()
                    with self._lock:
                        g_snap = self._recognizer.update(hand_frame)
                    snapshot = g_snap
                    for event in g_snap.events:
                        self._dispatch_event(event, cfg)

                fps_counter += 1
                elapsed = loop_start - fps_window_start
                if elapsed >= 1.0:
                    measured_fps = fps_counter / elapsed
                    fps_counter = 0
                    fps_window_start = loop_start

                if preview and self._on_frame is not None:
                    try:
                        self._on_frame(frame, hand_frame, snapshot)
                    except Exception as exc:
                        logger.debug("on_frame callback failed: %s", exc)

                if (loop_start - last_status_emit) >= 0.16:
                    last_status_emit = loop_start
                    if mode == "mouse" and isinstance(snapshot, MouseSnapshot):
                        self._emit_status(
                            ServiceStatus(
                                running=True,
                                state="Active",
                                camera_path=active_cam,
                                fps=measured_fps,
                                app_mode="mouse",
                                pose_label=snapshot.pose_label,
                                mouse_backend=self._mouse_input.backend_label,
                                hand_confidence=hand_frame.confidence,
                                handedness=hand_frame.handedness,
                                camera_format=active_fmt,
                            )
                        )
                    elif mode == "picture" and isinstance(snapshot, PictureSnapshot):
                        st = "Countdown" if snapshot.counting_down else "Active"
                        self._emit_status(
                            ServiceStatus(
                                running=True,
                                state=st,
                                camera_path=active_cam,
                                fps=measured_fps,
                                hand_pose=snapshot.pose,
                                app_mode="picture",
                                pose_label=(
                                    f"Timer {snapshot.remaining_sec:.1f}s"
                                    if snapshot.counting_down
                                    else snapshot.pose.value
                                ),
                                countdown_sec=snapshot.remaining_sec,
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

                # Pace frame rate softly to keep CPU usage gentle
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
            self._mouse_input.close()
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
