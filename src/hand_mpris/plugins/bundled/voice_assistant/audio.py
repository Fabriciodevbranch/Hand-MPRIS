"""Audio capture, lazy STT helpers, and YouTube video search for Voice Assistant plugin."""

from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import urllib.parse
import urllib.request
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

logger = logging.getLogger(__name__)


def _is_windows() -> bool:
    return sys.platform in ("win32", "cygwin", "msys")


def _detached_popen_kwargs() -> dict[str, Any]:
    if _is_windows():
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200) | getattr(
            subprocess, "CREATE_NO_WINDOW", 0x08000000
        )
        return {"creationflags": flags}
    return {"start_new_session": True}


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

KNOWN_WINDOWS_BROWSERS: tuple[tuple[str, tuple[str, ...], str], ...] = (
    ("chrome.exe", (r"Google\Chrome\Application\chrome.exe",), "Google Chrome"),
    ("msedge.exe", (r"Microsoft\Edge\Application\msedge.exe",), "Microsoft Edge"),
    ("firefox.exe", (r"Mozilla Firefox\firefox.exe",), "Firefox"),
    ("brave.exe", (r"BraveSoftware\Brave-Browser\Application\brave.exe",), "Brave"),
    ("vivaldi.exe", (r"Vivaldi\Application\vivaldi.exe",), "Vivaldi"),
    ("opera.exe", (r"Programs\Opera\opera.exe", r"Opera\opera.exe"), "Opera"),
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
    command: str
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
    options = [BrowserOption(command="", label="System Default")]
    seen_labels: set[str] = set()
    use_win = _is_windows() if windows_mode is None else windows_mode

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

    vid_match = re.search(r'"videoId":"([a-zA-Z0-9_-]{11})"', html)
    if vid_match:
        vid = vid_match.group(1)
        return YouTubeMatch(
            video_id=vid,
            title=query,
            url=f"https://www.youtube.com/watch?v={vid}",
        )

    encoded = urllib.parse.urlencode({"search_query": query})
    return YouTubeMatch(
        video_id="",
        title=query,
        url=f"https://www.youtube.com/results?{encoded}",
    )


def search_youtube_best_match(query: str, timeout: float = 8.0) -> YouTubeMatch:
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
    cmd = browser_cmd.strip()
    resolved = None
    if cmd:
        resolved = cmd if Path(cmd).is_file() else which(cmd)

    if resolved:
        launch_argv = [resolved, url]
        used_name = Path(cmd).name if Path(cmd).is_file() else cmd
    elif _is_windows():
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
            **_detached_popen_kwargs(),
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
    """Lazily import SpeechRecognition and transcribe 16-bit mono PCM bytes."""
    min_bytes = int(sample_rate * 2 * 0.35)
    if len(pcm_bytes) < min_bytes:
        return None, "Audio too short"

    import speech_recognition as sr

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
    """Lazy microphone recorder using PipeWire pw-record or sounddevice (PortAudio)."""

    def __init__(self, sample_rate: int = 16000) -> None:
        self.sample_rate = sample_rate
        self._lock = threading.Lock()
        self._chunks: list[bytes] = []
        self._stream: Any = None
        self._pw_proc: subprocess.Popen[bytes] | None = None
        self._pw_thread: threading.Thread | None = None
        self._recording = False

    @property
    def is_recording(self) -> bool:
        with self._lock:
            return self._recording

    def start(self) -> tuple[bool, str]:
        with self._lock:
            if self._recording:
                return True, "Already recording"
            self._chunks = []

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

            try:
                import sounddevice as sd
            except Exception:
                return False, "No microphone backend available (pw-record / PortAudio missing)"

            try:
                def _audio_cb(indata: Any, _frames: int, _time_info: Any, status: Any) -> None:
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
