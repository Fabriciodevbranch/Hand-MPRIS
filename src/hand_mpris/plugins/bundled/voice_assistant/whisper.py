"""Local 8-language faster-whisper INT8 runner for the bundled Voice Assistant plugin.

Preserves single persistent loader thread, monotonic generation tokens,
unload-before-allocate model switching, and OS heap trimming without importing
private core internals.
"""

from __future__ import annotations

import gc
import logging
import os
import sys
import threading
from dataclasses import dataclass
from typing import Any, Callable, Iterable

import numpy as np

logger = logging.getLogger(__name__)

ALLOWED_AUTO_LANGUAGES: tuple[str, ...] = (
    "pt",
    "en",
    "es",
    "de",
    "fr",
    "ja",
    "zh",
    "ru",
)

LANGUAGE_LABELS: dict[str, str] = {
    "pt": "PT",
    "en": "EN",
    "es": "ES",
    "de": "DE",
    "fr": "FR",
    "ja": "JA",
    "zh": "ZH",
    "ru": "RU",
}

WHISPER_MODELS: tuple[tuple[str, str], ...] = (
    ("base", "Fast (base · ~145 MB)"),
    ("small", "Accurate (small · ~460 MB)"),
)

_LIBC_MALLOC_TRIM: Any = None
_LIBC_PROBED: bool = False


def _trim_memory() -> None:
    global _LIBC_MALLOC_TRIM, _LIBC_PROBED
    gc.collect()
    if sys.platform.startswith("linux"):
        if not _LIBC_PROBED:
            _LIBC_PROBED = True
            try:
                import ctypes

                libc = ctypes.CDLL("libc.so.6")
                _LIBC_MALLOC_TRIM = getattr(libc, "malloc_trim", None)
            except Exception:
                _LIBC_MALLOC_TRIM = None
        if _LIBC_MALLOC_TRIM is not None:
            try:
                _LIBC_MALLOC_TRIM(0)
            except Exception:
                pass
    elif sys.platform == "win32":
        try:
            import ctypes

            handle = ctypes.windll.kernel32.GetCurrentProcess()
            ctypes.windll.psapi.EmptyWorkingSet(handle)
        except Exception:
            pass


@dataclass(frozen=True)
class AutoTranscriptionResult:
    text: str
    language: str
    probability: float
    error: str = ""


def pcm16_to_float32(pcm_bytes: bytes) -> np.ndarray:
    if not pcm_bytes:
        return np.zeros(0, dtype=np.float32)
    usable = len(pcm_bytes) - (len(pcm_bytes) % 2)
    if usable <= 0:
        return np.zeros(0, dtype=np.float32)
    samples = np.frombuffer(pcm_bytes[:usable], dtype=np.int16).astype(np.float32)
    return samples / 32768.0


def select_best_allowed_language(
    all_language_probs: Iterable[tuple[str, float]] | dict[str, float],
    allowed: tuple[str, ...] = ALLOWED_AUTO_LANGUAGES,
) -> tuple[str, float]:
    allowed_set = set(allowed)
    items = (
        all_language_probs.items()
        if isinstance(all_language_probs, dict)
        else all_language_probs
    )
    best_lang = allowed[0]
    best_prob = -1.0
    for lang, prob in items:
        code = str(lang).lower().strip()
        if code in allowed_set and float(prob) > best_prob:
            best_lang = code
            best_prob = float(prob)
    if best_prob < 0.0:
        return allowed[0], 0.0
    return best_lang, best_prob


def _default_model_factory(size: str) -> Any:
    from faster_whisper import WhisperModel

    threads = max(2, min(6, (os.cpu_count() or 4) // 2 + 2))
    return WhisperModel(
        size,
        device="cpu",
        compute_type="int8",
        cpu_threads=threads,
    )


def _release_model_instance(model: Any) -> None:
    if model is None:
        return
    del model
    _trim_memory()


class WhisperAutoSTT:
    """Thread-safe lazy loader & runner for local CTranslate2 INT8 Whisper models."""

    def __init__(
        self,
        model_factory: Callable[[str], Any] | None = None,
    ) -> None:
        self._state_lock = threading.Lock()
        self._load_lock = threading.Lock()
        self._loader_cond = threading.Condition(self._state_lock)
        self._loader_thread: threading.Thread | None = None
        self._pending_load_gen: int = 0
        self._pending_load_size: str = ""
        self._pending_on_status: Callable[[str], None] | None = None
        self._model_factory: Callable[[str], Any] = model_factory or _default_model_factory
        self._model: Any = None
        self._loaded_size: str = ""
        self._desired_size: str = ""
        self._generation: int = 0
        self._loading: bool = False
        self._status_text: str = "Not loaded"

    @property
    def is_loaded(self) -> bool:
        with self._state_lock:
            return self._model is not None

    @property
    def is_loading(self) -> bool:
        with self._state_lock:
            return self._loading

    @property
    def loaded_model_size(self) -> str:
        with self._state_lock:
            return self._loaded_size

    @property
    def status_text(self) -> str:
        with self._state_lock:
            return self._status_text

    @staticmethod
    def _normalize_size(model_size: str) -> str:
        return model_size if model_size in ("base", "small") else "base"

    def _load_serialized(
        self,
        size: str,
        expected_gen: int | None = None,
        on_status: Callable[[str], None] | None = None,
    ) -> Any:
        with self._load_lock:
            old_model: Any = None
            with self._state_lock:
                if expected_gen is not None and (
                    expected_gen != self._generation or self._desired_size != size
                ):
                    return None

                if self._model is not None and self._loaded_size == size:
                    self._loading = False
                    self._status_text = f"Ready ({size} · 8 languages)"
                    return self._model

                if self._model is not None:
                    old_model = self._model
                    self._model = None
                    self._loaded_size = ""

                if expected_gen is None:
                    self._generation += 1
                    expected_gen = self._generation
                    self._desired_size = size

                self._loading = True
                self._status_text = f"Loading Whisper ({size})…"

            if old_model is not None:
                _release_model_instance(old_model)
                old_model = None

            if on_status:
                on_status(f"Loading Whisper ({size})…")

            try:
                model = self._model_factory(size)
            except Exception as exc:
                with self._state_lock:
                    if expected_gen == self._generation and self._desired_size == size:
                        self._loading = False
                        self._status_text = f"Whisper error: {exc}"
                if on_status:
                    on_status(f"Whisper error: {exc}")
                raise

            stale = False
            with self._state_lock:
                if expected_gen != self._generation or self._desired_size != size:
                    stale = True
                else:
                    self._model = model
                    self._loaded_size = size
                    self._loading = False
                    self._status_text = f"Ready ({size} · 8 languages)"

            if stale:
                _release_model_instance(model)
                return None

            if on_status:
                on_status(f"Ready ({size} · 8 languages)")
            return model

    def _ensure_model(
        self,
        model_size: str,
        on_status: Callable[[str], None] | None = None,
    ) -> Any:
        size = self._normalize_size(model_size)
        with self._state_lock:
            if self._model is not None and self._loaded_size == size:
                return self._model

        model = self._load_serialized(size, expected_gen=None, on_status=on_status)
        if model is None:
            raise RuntimeError("Whisper load cancelled")
        return model

    def _ensure_loader_thread_locked(self) -> None:
        if self._loader_thread is not None and self._loader_thread.is_alive():
            return
        self._loader_thread = threading.Thread(
            target=self._loader_loop,
            name="hand-mpris-whisper-loader",
            daemon=True,
        )
        self._loader_thread.start()

    def _loader_loop(self) -> None:
        while True:
            with self._state_lock:
                while self._pending_load_gen == 0:
                    self._loader_cond.wait()
                my_gen = self._pending_load_gen
                size = self._pending_load_size
                on_status = self._pending_on_status
                self._pending_load_gen = 0
                self._pending_load_size = ""
                self._pending_on_status = None
            try:
                self._load_serialized(size, expected_gen=my_gen, on_status=on_status)
            except Exception as exc:
                logger.warning("Whisper preload failed: %s", exc)

    def preload_async(
        self,
        model_size: str = "base",
        on_status: Callable[[str], None] | None = None,
    ) -> None:
        size = self._normalize_size(model_size)
        old_model: Any = None
        with self._state_lock:
            if self._model is not None and self._loaded_size == size and self._desired_size == size:
                if on_status:
                    on_status(self._status_text)
                return
            if self._loading and self._desired_size == size:
                return

            self._generation += 1
            my_gen = self._generation
            self._desired_size = size
            if self._model is not None and self._loaded_size != size:
                old_model = self._model
                self._model = None
                self._loaded_size = ""
            self._loading = True
            self._status_text = f"Loading Whisper ({size})…"
            self._pending_load_gen = my_gen
            self._pending_load_size = size
            self._pending_on_status = on_status
            self._ensure_loader_thread_locked()
            self._loader_cond.notify()

        if old_model is not None:
            _release_model_instance(old_model)

    def unload(self) -> None:
        old_model: Any = None
        was_loaded_or_loading = False
        with self._state_lock:
            was_loaded_or_loading = self._model is not None or self._loading
            self._generation += 1
            self._desired_size = ""
            self._pending_load_gen = 0
            self._pending_load_size = ""
            self._pending_on_status = None
            old_model = self._model
            self._model = None
            self._loaded_size = ""
            self._loading = False
            self._status_text = "Disabled"
        if old_model is not None:
            _release_model_instance(old_model)
        elif was_loaded_or_loading:
            _trim_memory()

    def transcribe_auto(
        self,
        pcm_bytes: bytes,
        model_size: str = "base",
        sample_rate: int = 16000,
        allowed_languages: tuple[str, ...] = ALLOWED_AUTO_LANGUAGES,
        on_status: Callable[[str], None] | None = None,
    ) -> AutoTranscriptionResult:
        min_bytes = int(sample_rate * 2 * 0.35)
        if len(pcm_bytes) < min_bytes:
            return AutoTranscriptionResult("", "", 0.0, "Audio too short")

        audio = pcm16_to_float32(pcm_bytes)
        try:
            model = self._ensure_model(model_size, on_status=on_status)
        except Exception as exc:
            return AutoTranscriptionResult("", "", 0.0, f"Whisper load failed: {exc}")

        try:
            if on_status:
                on_status("Detecting language…")
            detected_lang = allowed_languages[0]
            detected_prob = 0.0

            if hasattr(model, "detect_language"):
                try:
                    _top_lang, _top_prob, all_probs = model.detect_language(
                        audio, vad_filter=True
                    )
                except TypeError:
                    _top_lang, _top_prob, all_probs = model.detect_language(audio)
                detected_lang, detected_prob = select_best_allowed_language(
                    all_probs, allowed=allowed_languages
                )
            else:
                _segs, info = model.transcribe(audio, language=None, beam_size=1)
                all_probs = getattr(info, "all_language_probs", None)
                if all_probs:
                    detected_lang, detected_prob = select_best_allowed_language(
                        all_probs, allowed=allowed_languages
                    )
                elif getattr(info, "language", "") in allowed_languages:
                    detected_lang = info.language
                    detected_prob = float(getattr(info, "language_probability", 0.0))

            if on_status:
                tag = LANGUAGE_LABELS.get(detected_lang, detected_lang.upper())
                on_status(f"Transcribing [{tag}]…")

            segments, _info = model.transcribe(
                audio,
                language=detected_lang,
                beam_size=3,
                vad_filter=True,
                condition_on_previous_text=False,
            )
            text = " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()
            if not text:
                return AutoTranscriptionResult(
                    "", detected_lang, detected_prob, "Could not understand speech"
                )
            return AutoTranscriptionResult(
                text=text,
                language=detected_lang,
                probability=detected_prob,
                error="",
            )
        except Exception as exc:
            logger.warning("Local Whisper transcription failed: %s", exc)
            return AutoTranscriptionResult("", "", 0.0, f"Transcription failed: {exc}")
