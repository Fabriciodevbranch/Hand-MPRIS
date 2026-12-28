"""Bundled Voice Assistant plugin implementing the public ``HandMprisPlugin`` SDK.

Key architectural guarantees:
  - Uses ``context.get_media_controller()`` for all voice playback/volume commands
    (never duplicates MPRIS/GSMTC media control logic).
  - Uses ``context.get_browser_tab_service()`` for opening URLs and closing FILO
    app tabs (while the core localhost bridge stays in core for Spotify Web Connect).
  - Lazy-loads ``MicrophoneRecorder`` and ``WhisperAutoSTT`` only when activated,
    and deterministically cancels mic + unloads Whisper on deactivate/disable/stop.
"""

from __future__ import annotations

import threading
from typing import Any, Callable, Mapping

from hand_mpris_sdk import (
    ActionFeedback,
    ActionSpec,
    CORE_MEDIA_MODE_ID,
    Capability,
    ConfigValidationResult,
    HandMprisPlugin,
    HealthStatus,
    PluginContext,
    PluginEvent,
    PluginHealth,
    PluginMetadata,
    TOPIC_MODE_CHANGED,
    TOPIC_SERVICE_STATE_CHANGED,
    UIContributionSpec,
    VisionFrame,
)

from .audio import (
    MicrophoneRecorder,
    VoiceSearchResult,
    YouTubeMatch,
    search_youtube_best_match,
    transcribe_pcm,
)
from .gesture_trigger import VoiceGestureTrigger, VoiceTriggerEvent
from .intents import VoiceIntent, parse_voice_command
from .resolvers import resolve_voice_command
from .whisper import LANGUAGE_LABELS, WhisperAutoSTT

PLUGIN_ID = "io.handmpris.voice-assistant"
CLOSE_TAB_ACTION_ID = f"{PLUGIN_ID}.close_last_tab"
CANCEL_ACTION_ID = f"{PLUGIN_ID}.cancel"
STATUS_ACTION_ID = f"{PLUGIN_ID}.status"


class VoiceAssistantPlugin(HandMprisPlugin):
    """First-party bundled Voice Assistant plugin built strictly on ``hand_mpris_sdk``."""

    def __init__(
        self,
        *,
        recorder_factory: Callable[[], MicrophoneRecorder] | None = None,
        whisper_factory: Callable[[], WhisperAutoSTT] | None = None,
        manual_transcriber: Callable[..., tuple[str | None, str]] | None = None,
        youtube_resolver: Callable[[str], YouTubeMatch] | None = None,
    ) -> None:
        self._metadata = PluginMetadata(
            id=PLUGIN_ID,
            name="Voice Assistant",
            version="2.0.0",
            api_version="1.0",
            description=(
                "Multilingual 1-finger voice commands with offline 8-language Whisper, "
                "core media control, web resolution, and 2-finger FILO tab closing."
            ),
            author="Hand-MPRIS",
            platforms=("linux", "windows"),
            capabilities=(
                Capability.VISION_LANDMARKS_READ,
                Capability.AUDIO_MICROPHONE,
                Capability.MEDIA_PLAYBACK_CONTROL,
                Capability.MEDIA_VOLUME_CONTROL,
                Capability.BROWSER_TABS_CONTROL,
                Capability.NETWORK_ACCESS,
            ),
            dependencies=(),
            bundled=True,
            license="MIT",
        )
        self._lock = threading.Lock()
        self._ctx: PluginContext | None = None
        self._recorder_factory = recorder_factory or MicrophoneRecorder
        self._whisper_factory = whisper_factory or WhisperAutoSTT
        self._manual_transcriber = manual_transcriber or transcribe_pcm
        self._youtube_resolver = youtube_resolver or search_youtube_best_match

        # Lazily allocated only while active
        self._recorder: MicrophoneRecorder | None = None
        self._whisper: WhisperAutoSTT | None = None
        self._trigger: VoiceGestureTrigger | None = None

        self._active = False
        self._service_running = False
        self._active_mode = CORE_MEDIA_MODE_ID
        self._cfg: dict[str, Any] = {
            "browser": "",
            "language": "en-US",
            "auto_language": False,
            "whisper_model": "base",
            "default_music_service": "ytmusic",
            "search_engine": "google",
            "site_shortcuts": {},
            "volume_step_percent": 5,
            "circular_volume": False,
            "pose_debounce_frames": 3,
        }

    @property
    def metadata(self) -> PluginMetadata:
        return self._metadata

    @property
    def is_recording(self) -> bool:
        with self._lock:
            return bool(self._recorder and self._recorder.is_recording)

    @property
    def whisper_status(self) -> str:
        with self._lock:
            return self._whisper.status_text if self._whisper is not None else "Disabled"

    @property
    def whisper_stt(self) -> WhisperAutoSTT | None:
        with self._lock:
            return self._whisper

    def validate_config(self, config: Mapping[str, Any]) -> ConfigValidationResult:
        if not isinstance(config, Mapping):
            return ConfigValidationResult.fail("Voice Assistant config must be a mapping")

        errors: list[str] = []
        whisper_model = str(
            config.get("whisper_model", config.get("voice_whisper_model", "base"))
        ).strip()
        if whisper_model not in ("base", "small"):
            errors.append("'whisper_model' must be 'base' or 'small'")

        music_svc = str(
            config.get(
                "default_music_service",
                config.get("voice_default_music_service", "ytmusic"),
            )
        ).strip()
        if music_svc not in ("ytmusic", "youtube"):
            errors.append("'default_music_service' must be 'ytmusic' or 'youtube'")

        search_eng = str(
            config.get("search_engine", config.get("voice_search_engine", "google"))
        ).strip()
        if search_eng not in ("google", "duckduckgo"):
            errors.append("'search_engine' must be 'google' or 'duckduckgo'")

        auto_lang = config.get("auto_language", config.get("voice_auto_language", False))
        if not isinstance(auto_lang, bool):
            errors.append("'auto_language' must be a boolean")

        shortcuts = config.get("site_shortcuts", config.get("voice_site_shortcuts", {}))
        if not isinstance(shortcuts, Mapping):
            errors.append("'site_shortcuts' must be a dict")

        if errors:
            return ConfigValidationResult.fail(*errors)

        vol_step = int(round(float(config.get("volume_step_percent", 5))))
        vol_step = max(2, min(15, vol_step))

        return ConfigValidationResult.ok(
            {
                "browser": str(config.get("browser", config.get("voice_browser", "")) or ""),
                "language": str(config.get("language", config.get("voice_language", "en-US")) or "en-US"),
                "auto_language": bool(auto_lang),
                "whisper_model": whisper_model,
                "default_music_service": music_svc,
                "search_engine": search_eng,
                "site_shortcuts": dict(shortcuts),
                "volume_step_percent": vol_step,
                "circular_volume": bool(config.get("circular_volume", False)),
                "pose_debounce_frames": max(2, min(6, int(config.get("pose_debounce_frames", 3)))),
            }
        )

    def _sync_whisper_state_locked(self) -> None:
        if not self._active or self._whisper is None:
            return
        should_load = (
            self._service_running
            and self._active_mode == CORE_MEDIA_MODE_ID
            and bool(self._cfg.get("auto_language", False))
        )
        if should_load:
            self._whisper.preload_async(str(self._cfg.get("whisper_model", "base")))
        else:
            self._whisper.unload()

    def on_config_updated(self, config: Mapping[str, Any]) -> None:
        with self._lock:
            self._cfg.update(dict(config))
            if self._trigger is not None:
                self._trigger.update_options(
                    pose_debounce_frames=int(self._cfg.get("pose_debounce_frames", 3)),
                    circular_volume_active=bool(self._cfg.get("circular_volume", False)),
                )
            self._sync_whisper_state_locked()

    def initialize(self, context: PluginContext) -> None:
        with self._lock:
            self._ctx = context
            self._cfg.update(dict(context.config))

    def activate(self) -> None:
        with self._lock:
            if self._ctx is None:
                raise RuntimeError("VoiceAssistantPlugin must be initialized before activate()")
            if self._active:
                return
            ctx = self._ctx

        ctx.require_capability(Capability.VISION_LANDMARKS_READ)
        ctx.require_capability(Capability.AUDIO_MICROPHONE)

        with self._lock:
            self._recorder = self._recorder_factory()
            self._whisper = self._whisper_factory()
            self._trigger = VoiceGestureTrigger(
                pose_debounce_frames=int(self._cfg.get("pose_debounce_frames", 3)),
                circular_volume_active=bool(self._cfg.get("circular_volume", False)),
            )
            self._active = True
            self._sync_whisper_state_locked()

        ctx.acquire_resource("voice_audio_and_whisper", self._release_resources)
        ctx.subscribe_vision(self._on_vision_frame, include_raw_frame=False)
        ctx.subscribe_event(TOPIC_MODE_CHANGED, self._on_mode_changed)
        ctx.subscribe_event(TOPIC_SERVICE_STATE_CHANGED, self._on_service_state_changed)
        ctx.register_action(
            ActionSpec(
                action_id=CLOSE_TAB_ACTION_ID,
                display_name="Close Last App Tab",
                description="Close the most recently opened app-tracked browser tab (FILO).",
                plugin_id=PLUGIN_ID,
            ),
            self.close_last_tab,
        )
        ctx.register_action(
            ActionSpec(
                action_id=CANCEL_ACTION_ID,
                display_name="Cancel Voice Capture",
                description="Cancel any active microphone recording immediately.",
                plugin_id=PLUGIN_ID,
            ),
            self.cancel_listening,
        )
        ctx.register_action(
            ActionSpec(
                action_id=STATUS_ACTION_ID,
                display_name="Voice Assistant Status",
                description="Return recording and Whisper status.",
                plugin_id=PLUGIN_ID,
            ),
            lambda: {
                "recording": self.is_recording,
                "whisper_status": self.whisper_status,
            },
        )
        ctx.register_ui_contribution(
            UIContributionSpec(
                contribution_id=f"{PLUGIN_ID}.sidebar_tab",
                plugin_id=PLUGIN_ID,
                slot="sidebar_tab",
                title="Voice",
                icon="♪",
                order=40,
            )
        )

    def _release_resources(self) -> None:
        with self._lock:
            rec = self._recorder
            wh = self._whisper
            trig = self._trigger
            ctx = self._ctx
        if rec is not None:
            rec.cancel()
        if wh is not None:
            wh.unload()
        if trig is not None:
            trig.reset()
        if ctx is not None:
            ctx.set_core_gesture_suppression(False, "voice_released")

    def deactivate(self) -> None:
        self._release_resources()
        with self._lock:
            self._active = False
            self._recorder = None
            self._whisper = None
            self._trigger = None

    def shutdown(self) -> None:
        self.deactivate()
        with self._lock:
            self._ctx = None

    def cancel_listening(self) -> None:
        with self._lock:
            rec = self._recorder
            trig = self._trigger
            ctx = self._ctx
        if rec is not None:
            rec.cancel()
        if trig is not None:
            trig.reset()
        if ctx is not None:
            ctx.set_core_gesture_suppression(False, "voice_cancelled")

    def preload_whisper(self, model_size: str | None = None) -> None:
        with self._lock:
            wh = self._whisper
            size = model_size or str(self._cfg.get("whisper_model", "base"))
        if wh is not None:
            wh.preload_async(size)

    def unload_whisper(self) -> None:
        with self._lock:
            wh = self._whisper
        if wh is not None:
            wh.unload()

    def close_last_tab(self) -> tuple[bool, str]:
        with self._lock:
            ctx = self._ctx
        if ctx is None:
            return False, "Voice Assistant not initialized"
        browser_svc = ctx.get_browser_tab_service()
        return browser_svc.close_last_tab()

    def _on_mode_changed(self, event: PluginEvent) -> None:
        new_mode = str(event.payload.get("active_mode", CORE_MEDIA_MODE_ID))
        with self._lock:
            self._active_mode = new_mode
            if new_mode != CORE_MEDIA_MODE_ID:
                if self._recorder is not None and self._recorder.is_recording:
                    self._recorder.cancel()
                if self._trigger is not None:
                    self._trigger.reset()
                if self._ctx is not None:
                    self._ctx.set_core_gesture_suppression(False, "mode_changed")
            self._sync_whisper_state_locked()

    def _on_service_state_changed(self, event: PluginEvent) -> None:
        running = bool(event.payload.get("running", False))
        with self._lock:
            self._service_running = running
            if not running:
                if self._recorder is not None:
                    self._recorder.cancel()
                if self._trigger is not None:
                    self._trigger.reset()
                if self._ctx is not None:
                    self._ctx.set_core_gesture_suppression(False, "service_stopped")
            self._sync_whisper_state_locked()

    def _on_vision_frame(self, frame: VisionFrame) -> None:
        with self._lock:
            if not self._active or self._active_mode != CORE_MEDIA_MODE_ID:
                return
            trigger = self._trigger
        if trigger is None:
            return

        events = trigger.update(frame)
        for ev in events:
            if ev == VoiceTriggerEvent.VOICE_START:
                self._handle_voice_start()
            elif ev == VoiceTriggerEvent.VOICE_STOP:
                self._handle_voice_stop()
            elif ev == VoiceTriggerEvent.CLOSE_TAB:
                self._handle_close_tab_async()

    def _handle_voice_start(self) -> None:
        with self._lock:
            ctx = self._ctx
            rec = self._recorder
        if ctx is None or rec is None:
            return
        ctx.require_capability(Capability.AUDIO_MICROPHONE)
        ok, msg = rec.start()
        if ok:
            ctx.set_core_gesture_suppression(True, "voice_recording")
        ctx.emit_action_feedback(
            ActionFeedback(
                ok=ok,
                action="voice_start",
                target="Microphone",
                detail="Listening… speak & close finger" if ok else msg,
            )
        )

    def _handle_voice_stop(self) -> None:
        with self._lock:
            ctx = self._ctx
            rec = self._recorder
            wh = self._whisper
            cfg = dict(self._cfg)
        if ctx is None or rec is None:
            return

        ctx.set_core_gesture_suppression(False, "voice_stopped")
        pcm = rec.stop()
        sample_rate = rec.sample_rate
        ctx.emit_action_feedback(
            ActionFeedback(
                ok=True,
                action="voice_stop",
                target="Voice Assistant",
                detail="Processing speech…",
            )
        )

        threading.Thread(
            target=self._process_speech_worker,
            args=(ctx, wh, pcm, sample_rate, cfg),
            name="hand-mpris-voice-plugin",
            daemon=True,
        ).start()

    def _dispatch_media_command(
        self, ctx: PluginContext, media_action: str, vol_step: int
    ) -> tuple[bool, str]:
        media = ctx.get_media_controller()
        if media_action == "play":
            res = media.play()
        elif media_action == "pause":
            res = media.pause()
        elif media_action == "next":
            res = media.next_track()
        elif media_action == "previous":
            res = media.previous_track()
        elif media_action == "volume_up":
            res = media.adjust_volume(+vol_step)
        elif media_action == "volume_down":
            res = media.adjust_volume(-vol_step)
        else:
            return False, f"Unknown media action: {media_action}"
        return res.ok, res.detail or media_action

    def execute_transcript(self, transcript: str, detected_lang: str = "") -> VoiceSearchResult:
        """Parse and execute a spoken transcript strictly via public SDK services."""
        with self._lock:
            ctx = self._ctx
            cfg = dict(self._cfg)
        if ctx is None:
            return VoiceSearchResult(False, transcript, None, "", "Plugin not initialized")

        lang_prefix = (
            f"[{LANGUAGE_LABELS.get(detected_lang, detected_lang.upper())}] "
            if detected_lang
            else ""
        )
        cmd = parse_voice_command(
            transcript,
            default_music_service=str(cfg.get("default_music_service", "ytmusic")),
        )

        if cmd.intent == VoiceIntent.MEDIA_CONTROL:
            try:
                ok, detail = self._dispatch_media_command(
                    ctx, cmd.media_action, int(cfg.get("volume_step_percent", 5))
                )
            except Exception as exc:
                ok = False
                detail = str(exc) or "Media command failed"
            return VoiceSearchResult(
                ok=ok,
                transcript=transcript,
                match=None,
                browser_used="MPRIS",
                detail=f"{lang_prefix}Voice → {detail}",
                detected_language=detected_lang,
                intent=cmd.intent.value,
            )

        ctx.require_capability(Capability.NETWORK_ACCESS, "Required to resolve online media/websites")
        target = resolve_voice_command(
            cmd,
            youtube_video_resolver=self._youtube_resolver,
            search_engine=str(cfg.get("search_engine", "google")),
            custom_site_shortcuts=cfg.get("site_shortcuts") or {},
            language=detected_lang or str(cfg.get("language", "en-US")),
        )
        if target is None:
            return VoiceSearchResult(
                ok=False,
                transcript=transcript,
                match=None,
                browser_used="",
                detail=f'{lang_prefix}Could not understand command: "{transcript}"',
                detected_language=detected_lang,
                intent=cmd.intent.value,
            )

        browser_svc = ctx.get_browser_tab_service()
        ok, browser_detail = browser_svc.open_url(
            target.url, browser_cmd=str(cfg.get("browser", ""))
        )
        short_title = target.title if len(target.title) <= 34 else target.title[:31] + "…"
        detail = f"{lang_prefix}{target.source} → {short_title}" if ok else browser_detail
        return VoiceSearchResult(
            ok=ok,
            transcript=transcript,
            match=YouTubeMatch(video_id="", title=target.title, url=target.url),
            browser_used=browser_detail,
            detail=detail,
            detected_language=detected_lang,
            intent=cmd.intent.value,
            target_url=target.url,
        )

    def _process_speech_worker(
        self,
        ctx: PluginContext,
        whisper: WhisperAutoSTT | None,
        pcm: bytes,
        sample_rate: int,
        cfg: dict[str, Any],
    ) -> None:
        detected_lang = ""
        if cfg.get("auto_language") and whisper is not None:
            auto_res = whisper.transcribe_auto(
                pcm,
                model_size=str(cfg.get("whisper_model", "base")),
                sample_rate=sample_rate,
                on_status=lambda m: ctx.emit_action_feedback(
                    ActionFeedback(True, "voice_search", "Voice Assistant", m)
                ),
            )
            text, err, detected_lang = auto_res.text, auto_res.error, auto_res.language
        else:
            ctx.require_capability(Capability.NETWORK_ACCESS, "Manual STT uses online Google Speech")
            ctx.emit_action_feedback(
                ActionFeedback(True, "voice_search", "Voice Assistant", "Transcribing speech…")
            )
            text, err = self._manual_transcriber(
                pcm, sample_rate=sample_rate, language=str(cfg.get("language", "en-US"))
            )

        if not text:
            ctx.emit_action_feedback(
                ActionFeedback(
                    ok=False,
                    action="voice_search",
                    target="Voice Assistant",
                    detail=err or "Could not recognize speech",
                )
            )
            return

        vres = self.execute_transcript(text, detected_lang=detected_lang)
        ctx.emit_action_feedback(
            ActionFeedback(
                ok=vres.ok,
                action="voice_search",
                target=vres.browser_used or "Voice Assistant",
                detail=vres.detail,
            )
        )

    def _handle_close_tab_async(self) -> None:
        with self._lock:
            ctx = self._ctx
        if ctx is None:
            return

        def _worker() -> None:
            try:
                ok, detail = self.close_last_tab()
            except Exception as exc:
                ok, detail = False, str(exc)
            ctx.emit_action_feedback(
                ActionFeedback(ok=ok, action="voice_close_tab", target="Browser", detail=detail)
            )

        threading.Thread(target=_worker, name="hand-mpris-voice-close-tab", daemon=True).start()

    def health(self) -> PluginHealth:
        with self._lock:
            if not self._active:
                return PluginHealth(status=HealthStatus.STOPPED, message="Stopped")
            wh_status = self._whisper.status_text if self._whisper else "Disabled"
            rec = bool(self._recorder and self._recorder.is_recording)
        return PluginHealth(
            status=HealthStatus.HEALTHY,
            message="Listening" if rec else f"Ready ({wh_status})",
            details={"recording": rec, "whisper_status": wh_status},
        )
