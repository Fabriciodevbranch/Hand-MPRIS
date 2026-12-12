"""Background gesture-tracking service controller with hot camera switching."""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from typing import Callable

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
from hand_mpris.tracker import HandFrame, HandTracker
from hand_mpris.voice_search import VoiceSearchController, VoiceSearchResult

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ServiceStatus:
    running: bool
    state: str  # "Stopped", "Starting", "Active", "Listening", "Error"
    camera_path: str = ""
    fps: float = 0.0
    hand_pose: HandPose = HandPose.NONE
    listening: bool = False
    error: str = ""


class GestureService:
    """Manages webcam capture, MediaPipe tracking, gesture recognition, and MPRIS dispatch."""

    def __init__(
        self,
        config: AppConfig,
        mpris: MprisController,
        on_status: Callable[[ServiceStatus], None] | None = None,
        on_frame: Callable[[np.ndarray, HandFrame, GestureSnapshot], None] | None = None,
        on_action: Callable[[GestureEvent, ActionResult], None] | None = None,
    ) -> None:
        self._config = config.clamp()
        self._mpris = mpris
        self._on_status = on_status
        self._on_frame = on_frame
        self._on_action = on_action

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._reopen_camera_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._recognizer = GestureRecognizer(self._config)
        self._voice = VoiceSearchController()
        self._preview_enabled = self._config.show_preview

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._thread is not None and self._thread.is_alive()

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
        """Apply updated settings live; hot-switch camera if video source changed."""
        new_cfg = config.clamp()
        with self._lock:
            cam_changed = (
                new_cfg.camera_device != self._config.camera_device
                or new_cfg.mirror_video != self._config.mirror_video
                or new_cfg.frame_width != self._config.frame_width
                or new_cfg.frame_height != self._config.frame_height
            )
            self._config = new_cfg
            self._preview_enabled = new_cfg.show_preview
            self._recognizer.update_config(new_cfg)
            if new_cfg.experimental_voice_search:
                self._voice.start_bridge()
                if new_cfg.voice_auto_language:
                    self._voice.preload_whisper(new_cfg.voice_whisper_model)
                else:
                    self._voice.unload_whisper()
            else:
                if self._voice.is_recording:
                    self._voice.cancel()
                self._voice.unload_whisper()
            if cam_changed and self._thread is not None and self._thread.is_alive():
                self._reopen_camera_event.set()

    def start(self) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            # Always keep the lightweight localhost bridge up while active so
            # Spotify Web Connect fallback works even if Experimental Voice is off.
            self._voice.start_bridge()
            if self._config.experimental_voice_search and self._config.voice_auto_language:
                self._voice.preload_whisper(self._config.voice_whisper_model)
            self._stop_event.clear()
            self._reopen_camera_event.clear()
            self._recognizer.reset()
            self._thread = threading.Thread(
                target=self._run_worker,
                name="hand-mpris-vision",
                daemon=True,
            )
            self._thread.start()

    def stop(self) -> None:
        with self._lock:
            thread = self._thread
            self._stop_event.set()
        self._voice.cancel()
        if thread is not None and thread.is_alive():
            thread.join(timeout=3.0)
        with self._lock:
            self._thread = None
        self._emit_status(ServiceStatus(running=False, state="Stopped"))

    def shutdown(self) -> None:
        """Stop tracking and shut down the experimental browser tab bridge & Whisper model."""
        self.stop()
        self._voice.stop_bridge()
        self._voice.unload_whisper()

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
                    "YouTube",
                    "Processing speech…",
                )

                def _on_voice_progress(msg: str) -> None:
                    if self._on_action is not None:
                        try:
                            self._on_action(
                                event,
                                ActionResult(True, "voice_search", "YouTube", msg),
                            )
                        except Exception:
                            pass

                def _on_voice_done(vres: VoiceSearchResult) -> None:
                    logger.info("Voice search result: %s", vres.detail)
                    if self._on_action is not None:
                        try:
                            self._on_action(
                                event,
                                ActionResult(
                                    vres.ok,
                                    "voice_search",
                                    vres.browser_used or "YouTube",
                                    vres.detail,
                                ),
                            )
                        except Exception:
                            pass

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
                    logger.info("Close YouTube tab -> %s (%s)", tab_res.status, tab_res.detail)
                    if self._on_action is not None:
                        try:
                            self._on_action(
                                event,
                                ActionResult(
                                    tab_res.ok,
                                    "voice_close_tab",
                                    "YouTube",
                                    tab_res.detail,
                                ),
                            )
                        except Exception:
                            pass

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
        if self._on_action is not None:
            try:
                self._on_action(event, result)
            except Exception as exc:
                logger.debug("on_action callback failed: %s", exc)

    def _open_camera_from_config(self) -> CameraCapture:
        with self._lock:
            cfg = self._config
        cam = CameraCapture(
            device=cfg.camera_device,
            width=cfg.frame_width,
            height=cfg.frame_height,
            fps=cfg.target_fps,
            mirror=cfg.mirror_video,
        )
        cam.open()
        return cam

    def _run_worker(self) -> None:
        self._emit_status(ServiceStatus(running=True, state="Starting"))
        tracker: HandTracker | None = None
        camera: CameraCapture | None = None

        try:
            tracker = HandTracker()
            camera = self._open_camera_from_config()
            active_cam = camera.active_device_path
            self._emit_status(
                ServiceStatus(running=True, state="Active", camera_path=active_cam)
            )

            fps_counter = 0
            fps_window_start = time.monotonic()
            measured_fps = 0.0
            last_status_emit = 0.0

            while not self._stop_event.is_set():
                # Handle live camera source switch
                if self._reopen_camera_event.is_set():
                    self._reopen_camera_event.clear()
                    self._emit_status(ServiceStatus(running=True, state="Starting"))
                    if camera is not None:
                        camera.release()
                    self._recognizer.reset()
                    camera = self._open_camera_from_config()
                    active_cam = camera.active_device_path
                    self._emit_status(
                        ServiceStatus(running=True, state="Active", camera_path=active_cam)
                    )

                loop_start = time.monotonic()
                frame = camera.read()
                if frame is None:
                    time.sleep(0.03)
                    continue

                hand_frame = tracker.process(frame, timestamp=loop_start)
                with self._lock:
                    cfg = self._config
                    preview = self._preview_enabled
                    snapshot = self._recognizer.update(hand_frame)

                for event in snapshot.events:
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

                if (loop_start - last_status_emit) >= 0.20:
                    last_status_emit = loop_start
                    is_listening = self._voice.is_recording
                    self._emit_status(
                        ServiceStatus(
                            running=True,
                            state="Listening" if is_listening else "Active",
                            camera_path=active_cam,
                            fps=measured_fps,
                            hand_pose=snapshot.pose,
                            listening=is_listening,
                        )
                    )

                # Pace frame rate softly to keep CPU usage gentle
                frame_budget = 1.0 / max(10, cfg.target_fps)
                remaining = frame_budget - (time.monotonic() - loop_start)
                if remaining > 0.002:
                    time.sleep(remaining)

        except Exception as exc:
            logger.exception("GestureService worker failed")
            self._emit_status(
                ServiceStatus(running=False, state="Error", error=str(exc))
            )
        finally:
            self._voice.cancel()
            if camera is not None:
                camera.release()
            if tracker is not None:
                tracker.close()
            if self._stop_event.is_set():
                self._emit_status(ServiceStatus(running=False, state="Stopped"))
