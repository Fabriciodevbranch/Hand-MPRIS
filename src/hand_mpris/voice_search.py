"""Multilingual voice assistant module (YouTube Music, YouTube, Websites, Search, Voice MPRIS).

Flow:
  1. One-finger pose opens the microphone and streams 16-bit mono PCM audio.
  2. Closing the finger releases the microphone, transcribes speech (manual or local
     8-language faster-whisper), parses multilingual intent, and dispatches either a
     direct MPRIS command or opens the resolved URL via ManagedTabManager (FILO stack).
"""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import threading
import urllib.parse
import urllib.request
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import numpy as np
import speech_recognition as sr

try:
    import sounddevice as sd
except Exception:  # pragma: no cover - headless CI containers without PortAudio
    sd = None  # type: ignore[assignment]

from hand_mpris.platform_info import detached_popen_kwargs, is_windows
from hand_mpris.resolvers import resolve_voice_command
from hand_mpris.tab_manager import ManagedTabManager, TabActionResult
from hand_mpris.voice_intents import VoiceIntent, parse_voice_command
from hand_mpris.whisper_stt import LANGUAGE_LABELS, WhisperAutoSTT

logger = logging.getLogger(__name__)

KNOWN_BROWSERS: tuple[tuple[str, str], ...] = (
    ("google-chrome", "Google Chrome"),
    ("google-chrome-stable", "Google Chrome"),
    ("chromium", "Chromium"),
    ("chromium-browser", "Chromium"),
    ("firefox", "Firefox"),
    ("brave-browser", "Brave"),
    ("vivaldi", "Vivaldi"),
    ("zen-browser", "Zen Browser"),
    ("opera", "Opera"),
    ("microsoft-edge", "Microsoft Edge"),
    ("epiphany", "GNOME Web"),
)

# Relative paths under Program Files / Program Files (x86) / LOCALAPPDATA on Windows
KNOWN_WINDOWS_BROWSERS: tuple[tuple[str, tuple[str, ...], str], ...] = (
    (
        "chrome.exe",
        (r"Google\Chrome\Application\chrome.exe",),
        "Google Chrome",
    ),
    (
        "msedge.exe",
        (r"Microsoft\Edge\Application\msedge.exe",),
        "Microsoft Edge",
    ),
    (
        "firefox.exe",
        (r"Mozilla Firefox\firefox.exe",),
        "Firefox",
    ),
    (
        "brave.exe",
        (r"BraveSoftware\Brave-Browser\Application\brave.exe",),
        "Brave",
    ),
    (
        "vivaldi.exe",
        (r"Vivaldi\Application\vivaldi.exe",),
        "Vivaldi",
    ),
    (
        "opera.exe",
        (r"Programs\Opera\opera.exe", r"Opera\opera.exe"),
        "Opera",
    ),
)

VOICE_LANGUAGES: tuple[tuple[str, str], ...] = (
    ("en-US", "English (US)"),
    ("pt-BR", "Português (Brasil)"),
    ("es-ES", "Español"),
    ("de-DE", "Deutsch"),
    ("fr-FR", "Français"),
    ("ja-JP", "日本語 (Japanese)"),
    ("zh-CN", "中文 (Chinese)"),
    ("ru-RU", "Русский (Russian)"),
)


@dataclass(frozen=True)
class BrowserOption:
    command: str  # Executable name or "" for system default (xdg-open)
    label: str


@dataclass(frozen=True)
class YouTubeMatch:
    video_id: str
    title: str
    url: str


@dataclass(frozen=True)
class VoiceSearchResult:
    ok: bool
    transcript: str
    match: YouTubeMatch | None
    browser_used: str
    detail: str
    detected_language: str = ""
    intent: str = ""
    target_url: str = ""


def list_browsers(
    which: Callable[[str], str | None] = shutil.which,
    windows_mode: bool | None = None,
) -> list[BrowserOption]:
    """Return System Default plus all installed browsers discovered on Linux or Windows."""
    options = [BrowserOption(command="", label="System Default")]
    seen_labels: set[str] = set()
    use_win = is_windows() if windows_mode is None else windows_mode

    if use_win:
        roots = [
            Path(p)
            for p in (
                os.environ.get("PROGRAMFILES", ""),
                os.environ.get("PROGRAMFILES(X86)", ""),
                os.environ.get("LOCALAPPDATA", ""),
            )
            if p
        ]
        for exe, rel_paths, label in KNOWN_WINDOWS_BROWSERS:
            if label in seen_labels:
                continue
            found = which(exe)
            if not found:
                for root in roots:
                    for rel in rel_paths:
                        cand = root / rel
                        if cand.exists():
                            found = str(cand)
                            break
                    if found:
                        break
            if found:
                seen_labels.add(label)
                options.append(BrowserOption(command=found, label=label))
        return options

    for cmd, label in KNOWN_BROWSERS:
        if label in seen_labels:
            continue
        if which(cmd):
            seen_labels.add(label)
            options.append(BrowserOption(command=cmd, label=label))
    return options


def _extract_top_video_from_yt_data(data: Any) -> tuple[str, str] | None:
    """Recursively find the first organic videoRenderer entry in ytInitialData."""
    if isinstance(data, dict):
        vr = data.get("videoRenderer")
        if isinstance(vr, dict) and vr.get("videoId"):
            vid = str(vr["videoId"])
            runs = vr.get("title", {}).get("runs", [])
            title = "".join(str(r.get("text", "")) for r in runs if isinstance(r, dict)).strip()
            return vid, title
        for value in data.values():
            found = _extract_top_video_from_yt_data(value)
            if found is not None:
                return found
    elif isinstance(data, list):
        for item in data:
            found = _extract_top_video_from_yt_data(item)
            if found is not None:
                return found
    return None


def parse_youtube_search_html(html: str, query: str) -> YouTubeMatch:
    """Extract the best-matching YouTube watch URL from search page HTML."""
    m = re.search(r"var ytInitialData\s*=\s*(\{.*?\});</script>", html)
    if m:
        try:
            data = json.loads(m.group(1))
            found = _extract_top_video_from_yt_data(data)
            if found is not None:
                vid, title = found
                return YouTubeMatch(
                    video_id=vid,
                    title=title or query,
                    url=f"https://www.youtube.com/watch?v={vid}",
                )
        except (json.JSONDecodeError, ValueError) as exc:
            logger.debug("Failed to parse ytInitialData JSON: %s", exc)

    # Fallback: regex scan for first 11-char videoId
    vid_match = re.search(r'"videoId":"([a-zA-Z0-9_-]{11})"', html)
    if vid_match:
        vid = vid_match.group(1)
        return YouTubeMatch(
            video_id=vid,
            title=query,
            url=f"https://www.youtube.com/watch?v={vid}",
        )

    # Final fallback: open the YouTube search results page directly
    encoded = urllib.parse.urlencode({"search_query": query})
    return YouTubeMatch(
        video_id="",
        title=query,
        url=f"https://www.youtube.com/results?{encoded}",
    )


def search_youtube_best_match(query: str, timeout: float = 8.0) -> YouTubeMatch:
    """Search YouTube for `query` and return the top matching video URL."""
    clean_query = query.strip()
    encoded = urllib.parse.urlencode({"search_query": clean_query})
    search_url = f"https://www.youtube.com/results?{encoded}"
    req = urllib.request.Request(
        search_url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
            "Accept-Language": "en-US,en;q=0.9",
            "Cookie": "SOCS=CAI",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            html = resp.read().decode("utf-8", errors="ignore")
        return parse_youtube_search_html(html, clean_query)
    except Exception as exc:
        logger.warning("YouTube search request failed (%s); falling back to search URL", exc)
        return YouTubeMatch(video_id="", title=clean_query, url=search_url)


def open_url_in_browser(
    url: str,
    browser_cmd: str = "",
    which: Callable[[str], str | None] = shutil.which,
    popen: Callable[..., Any] = subprocess.Popen,
) -> tuple[bool, str]:
    """Open `url` in the configured browser (detached cross-platform process)."""
    cmd = browser_cmd.strip()
    resolved = None
    if cmd:
        if Path(cmd).is_file():
            resolved = cmd
        else:
            resolved = which(cmd)

    if resolved:
        launch_argv = [resolved, url]
        used_name = Path(cmd).name if Path(cmd).is_file() else cmd
    elif is_windows():
        try:
            webbrowser.open(url, new=2)
            return True, "System Default"
        except Exception as exc:
            logger.warning("Failed to open default Windows browser: %s", exc)
            return False, "System Default"
    else:
        xdg = which("xdg-open")
        if not xdg:
            return False, "No browser or xdg-open available"
        launch_argv = [xdg, url]
        used_name = "System Default"

    try:
        popen(
            launch_argv,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            **detached_popen_kwargs(),
        )
        return True, used_name
    except Exception as exc:
        logger.warning("Failed to launch browser %s: %s", used_name, exc)
        return False, used_name


def transcribe_pcm(
    pcm_bytes: bytes,
    sample_rate: int = 16000,
    language: str = "en-US",
) -> tuple[str | None, str]:
    """Convert 16-bit mono PCM bytes to text using SpeechRecognition."""
    # Require at least ~0.35s of audio
    min_bytes = int(sample_rate * 2 * 0.35)
    if len(pcm_bytes) < min_bytes:
        return None, "Audio too short"

    recognizer = sr.Recognizer()
    audio_data = sr.AudioData(pcm_bytes, sample_rate, sample_width=2)
    try:
        text = recognizer.recognize_google(audio_data, language=language)
        cleaned = str(text).strip()
        if not cleaned:
            return None, "No speech recognized"
        return cleaned, ""
    except sr.UnknownValueError:
        return None, "Could not understand speech"
    except sr.RequestError as exc:
        return None, f"Speech service error: {exc}"
    except Exception as exc:
        return None, f"Transcription failed: {exc}"


class MicrophoneRecorder:
    """Records 16-bit mono PCM from the default microphone via sounddevice or pw-record."""

    def __init__(self, sample_rate: int = 16000) -> None:
        self.sample_rate = sample_rate
        self._lock = threading.Lock()
        self._chunks: list[bytes] = []
        self._stream: sd.InputStream | None = None
        self._pw_proc: subprocess.Popen[bytes] | None = None
        self._pw_thread: threading.Thread | None = None
        self._recording = False

    @property
    def is_recording(self) -> bool:
        with self._lock:
            return self._recording

    def start(self) -> tuple[bool, str]:
        """Open the microphone and begin capturing audio."""
        with self._lock:
            if self._recording:
                return True, "Already recording"
            self._chunks = []

            # Prefer PipeWire native pw-record on Linux for zero ALSA/PortAudio contention
            pw_record = shutil.which("pw-record")
            if pw_record:
                try:
                    proc = subprocess.Popen(
                        [
                            pw_record,
                            "--format=s16",
                            f"--rate={self.sample_rate}",
                            "--channels=1",
                            "-",
                        ],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL,
                    )
                    self._pw_proc = proc
                    self._recording = True
                    self._pw_thread = threading.Thread(
                        target=self._read_pw_stdout,
                        args=(proc,),
                        name="hand-mpris-mic",
                        daemon=True,
                    )
                    self._pw_thread.start()
                    return True, "Microphone listening (PipeWire)"
                except Exception as exc:
                    logger.debug("pw-record failed (%s); falling back to sounddevice", exc)
                    self._pw_proc = None

            # Fallback to sounddevice InputStream
            if sd is None:
                return False, "No microphone backend available (pw-record / PortAudio missing)"
            try:
                def _audio_cb(indata: np.ndarray, _frames: int, _time_info: Any, status: Any) -> None:
                    if status:
                        logger.debug("sounddevice status: %s", status)
                    self._chunks.append(bytes(indata))

                stream = sd.InputStream(
                    samplerate=self.sample_rate,
                    channels=1,
                    dtype="int16",
                    callback=_audio_cb,
                )
                stream.start()
                self._stream = stream
                self._recording = True
                return True, "Microphone listening"
            except Exception as exc:
                logger.warning("Failed to open microphone: %s", exc)
                return False, f"Microphone error: {exc}"

    def _read_pw_stdout(self, proc: subprocess.Popen[bytes]) -> None:
        if proc.stdout is None:
            return
        try:
            # pw-record outputs a 44-byte WAV header before raw s16 PCM when writing to '-'
            header_skipped = False
            while True:
                data = proc.stdout.read(4096)
                if not data:
                    break
                if not header_skipped:
                    header_skipped = True
                    if data.startswith(b"RIFF") and len(data) > 44:
                        data = data[44:]
                if data:
                    self._chunks.append(data)
        except Exception as exc:
            logger.debug("pw-record reader ended: %s", exc)

    def stop(self) -> bytes:
        """Stop capturing and immediately release the microphone; return raw PCM bytes."""
        with self._lock:
            if not self._recording:
                return b""
            self._recording = False
            proc = self._pw_proc
            pw_thread = self._pw_thread
            stream = self._stream
            self._pw_proc = None
            self._pw_thread = None
            self._stream = None

        if proc is not None:
            try:
                proc.terminate()
                proc.wait(timeout=1.5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        if pw_thread is not None and pw_thread.is_alive():
            pw_thread.join(timeout=1.5)

        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass

        return b"".join(self._chunks)

    def cancel(self) -> None:
        self.stop()


class VoiceSearchController:
    """Coordinates mic recording, background transcription, YouTube search, and tab control."""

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
        """Close ONLY the specific tab/window opened by the last voice search."""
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
        """Release mic immediately and run STT -> Intent Router -> Action in a worker thread."""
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
                text = auto_res.text
                err = auto_res.error
                detected_lang = auto_res.language
            else:
                if on_status:
                    on_status("Transcribing speech…")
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

            cmd = parse_voice_command(
                text,
                default_music_service=default_music_service,
            )

            # 1. Direct MPRIS voice command (pause, resume, next, previous, volume +/-)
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

            # 2. Browser-based intents: YouTube Music, YouTube Video, Website, Web Search
            progress_labels = {
                VoiceIntent.PLAY_MUSIC: f'{lang_prefix}YouTube Music: "{cmd.query}"…',
                VoiceIntent.PLAY_VIDEO: f'{lang_prefix}YouTube: "{cmd.query}"…',
                VoiceIntent.OPEN_WEBSITE: f'{lang_prefix}Opening site: "{cmd.query}"…',
                VoiceIntent.WEB_SEARCH: f'{lang_prefix}Searching: "{cmd.query}"…',
            }
            if on_status:
                on_status(progress_labels.get(cmd.intent, f'{lang_prefix}"{cmd.query}"…'))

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
            short_title = (
                target.title if len(target.title) <= 34 else target.title[:31] + "…"
            )
            if tab_res.ok:
                detail = f"{lang_prefix}{target.source} → {short_title}"
            else:
                detail = tab_res.detail

            compat_match = YouTubeMatch(video_id="", title=target.title, url=target.url)
            res = VoiceSearchResult(
                ok=tab_res.ok,
                transcript=text,
                match=compat_match,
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
