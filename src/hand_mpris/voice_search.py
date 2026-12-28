"""Backward-compatible shim for Voice Assistant helpers & controller.

Canonical voice assistant code lives in
``hand_mpris.plugins.bundled.voice_assistant``. Core browser tab management
remains in ``hand_mpris.tab_manager``.
"""

from __future__ import annotations

import threading
from typing import Any, Callable

from hand_mpris.plugins.bundled.voice_assistant.audio import (
    KNOWN_BROWSERS,
    KNOWN_WINDOWS_BROWSERS,
    VOICE_LANGUAGES,
    BrowserOption,
    MicrophoneRecorder,
    VoiceSearchResult,
    YouTubeMatch,
    list_browsers,
    open_url_in_browser,
    parse_youtube_search_html,
    search_youtube_best_match,
    transcribe_pcm,
)
from hand_mpris.plugins.bundled.voice_assistant.intents import (
    VoiceIntent,
    parse_voice_command,
)
from hand_mpris.plugins.bundled.voice_assistant.resolvers import resolve_voice_command
from hand_mpris.plugins.bundled.voice_assistant.whisper import (
    LANGUAGE_LABELS,
    WhisperAutoSTT,
)
from hand_mpris.tab_manager import ManagedTabManager, TabActionResult


class VoiceSearchController:
    """Backward-compatible facade wrapping Voice Assistant helpers and a tab manager."""

    def __init__(
        self,
        recorder: MicrophoneRecorder | None = None,
        tab_manager: ManagedTabManager | None = None,
        whisper_stt: WhisperAutoSTT | None = None,
    ) -> None:
        self._recorder = recorder or MicrophoneRecorder()
        self._tab_manager = tab_manager or ManagedTabManager()
        self._whisper_stt = whisper_stt or WhisperAutoSTT()

    @property
    def is_recording(self) -> bool:
        return self._recorder.is_recording

    @property
    def is_extension_connected(self) -> bool:
        return self._tab_manager.is_extension_connected

    @property
    def whisper_status(self) -> str:
        return self._whisper_stt.status_text

    @property
    def tab_manager(self) -> ManagedTabManager:
        return self._tab_manager

    def start_bridge(self) -> bool:
        return self._tab_manager.start_bridge()

    def stop_bridge(self) -> None:
        self._tab_manager.stop()

    def preload_whisper(
        self,
        model_size: str = "base",
        on_status: Callable[[str], None] | None = None,
    ) -> None:
        self._whisper_stt.preload_async(model_size=model_size, on_status=on_status)

    def unload_whisper(self) -> None:
        self._whisper_stt.unload()

    def start_listening(self) -> tuple[bool, str]:
        return self._recorder.start()

    def cancel(self) -> None:
        self._recorder.cancel()

    def close_last_tab(self) -> TabActionResult:
        return self._tab_manager.close_last_tab()

    def stop_and_search_async(
        self,
        browser_cmd: str,
        language: str,
        auto_language: bool = False,
        whisper_model: str = "base",
        default_music_service: str = "ytmusic",
        search_engine: str = "google",
        custom_site_shortcuts: dict[str, str] | None = None,
        on_media_command: Callable[[str], Any] | None = None,
        on_status: Callable[[str], None] | None = None,
        on_complete: Callable[[VoiceSearchResult], None] | None = None,
    ) -> None:
        pcm = self._recorder.stop()
        sample_rate = self._recorder.sample_rate

        def _worker() -> None:
            detected_lang = ""
            if auto_language:
                auto_res = self._whisper_stt.transcribe_auto(
                    pcm,
                    model_size=whisper_model,
                    sample_rate=sample_rate,
                    on_status=on_status,
                )
                text, err, detected_lang = auto_res.text, auto_res.error, auto_res.language
            else:
                if on_status:
                    on_status("Transcribing speech…")
                # Resolve via module global so test monkeypatches on voice_search.transcribe_pcm apply
                text, err = transcribe_pcm(pcm, sample_rate=sample_rate, language=language)

            if not text:
                res = VoiceSearchResult(
                    ok=False,
                    transcript="",
                    match=None,
                    browser_used="",
                    detail=err or "Could not recognize speech",
                    detected_language=detected_lang,
                )
                if on_complete:
                    on_complete(res)
                return

            lang_prefix = (
                f"[{LANGUAGE_LABELS.get(detected_lang, detected_lang.upper())}] "
                if detected_lang
                else ""
            )
            cmd = parse_voice_command(text, default_music_service=default_music_service)

            if cmd.intent == VoiceIntent.MEDIA_CONTROL and on_media_command is not None:
                if on_status:
                    on_status(f"{lang_prefix}MPRIS: {cmd.media_action}…")
                try:
                    mpris_res = on_media_command(cmd.media_action)
                    ok = bool(getattr(mpris_res, "ok", True))
                    mpris_detail = str(getattr(mpris_res, "detail", cmd.media_action))
                except Exception as exc:
                    ok = False
                    mpris_detail = str(exc) or "Media command failed"
                res = VoiceSearchResult(
                    ok=ok,
                    transcript=text,
                    match=None,
                    browser_used="MPRIS",
                    detail=f"{lang_prefix}Voice → {mpris_detail}",
                    detected_language=detected_lang,
                    intent=cmd.intent.value,
                )
                if on_complete:
                    on_complete(res)
                return

            target = resolve_voice_command(
                cmd,
                youtube_video_resolver=search_youtube_best_match,
                search_engine=search_engine,
                custom_site_shortcuts=custom_site_shortcuts,
                language=detected_lang or language,
            )
            if target is None:
                res = VoiceSearchResult(
                    ok=False,
                    transcript=text,
                    match=None,
                    browser_used="",
                    detail=f'{lang_prefix}Could not understand command: "{text}"',
                    detected_language=detected_lang,
                    intent=cmd.intent.value,
                )
                if on_complete:
                    on_complete(res)
                return

            tab_res = self._tab_manager.open_url(target.url, browser_cmd=browser_cmd)
            short_title = target.title if len(target.title) <= 34 else target.title[:31] + "…"
            detail = f"{lang_prefix}{target.source} → {short_title}" if tab_res.ok else tab_res.detail
            res = VoiceSearchResult(
                ok=tab_res.ok,
                transcript=text,
                match=YouTubeMatch(video_id="", title=target.title, url=target.url),
                browser_used=tab_res.detail,
                detail=detail,
                detected_language=detected_lang,
                intent=cmd.intent.value,
                target_url=target.url,
            )
            if on_complete:
                on_complete(res)

        threading.Thread(
            target=_worker,
            name="hand-mpris-voice-search",
            daemon=True,
        ).start()


__all__ = [
    "BrowserOption",
    "KNOWN_BROWSERS",
    "KNOWN_WINDOWS_BROWSERS",
    "MicrophoneRecorder",
    "VOICE_LANGUAGES",
    "VoiceSearchController",
    "VoiceSearchResult",
    "YouTubeMatch",
    "list_browsers",
    "open_url_in_browser",
    "parse_youtube_search_html",
    "search_youtube_best_match",
    "transcribe_pcm",
]
