"""Local LLM-free automatic language detection + speech-to-text using faster-whisper.

Restricts automatic language identification strictly to:
  Portuguese (pt), English (en), Spanish (es), German (de),
  French (fr), Japanese (ja), Chinese (zh), Russian (ru).
"""

from __future__ import annotations

from hand_mpris.platform_info import trim_process_memory
import logging
import os
import threading
from dataclasses import dataclass
from typing import Any, Callable, Iterable

import numpy as np

logger = logging.getLogger(__name__)

# Restricted pool of 8 allowed languages for automatic language identification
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


@dataclass(frozen=True)
class AutoTranscriptionResult:
    text: str
    language: str
    probability: float
    error: str = ""


def pcm16_to_float32(pcm_bytes: bytes) -> np.ndarray:
    """Convert raw 16-bit signed little-endian mono PCM bytes into normalized float32 [-1, 1]."""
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
    """Pick the highest-probability language strictly within `allowed`."""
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
    """Construct a local CPU INT8 faster-whisper model."""
    from faster_whisper import WhisperModel

    threads = max(2, min(6, (os.cpu_count() or 4) // 2 + 2))
    return WhisperModel(
        size,
        device="cpu",
        compute_type="int8",
        cpu_threads=threads,
    )


def _release_model_instance(model: Any) -> None:
    """Drop references to a WhisperModel and return native CTranslate2 buffers to the OS."""
    if model is None:
        return
    del model
    trim_process_memory()


class WhisperAutoSTT:
    """Thread-safe lazy loader & runner for local CTranslate2 INT8 Whisper models.

    Guarantees:
      - Lock ordering: ``_load_lock`` is always acquired before ``_state_lock``.
      - Only one Whisper model is ever constructed or held in memory at a time:
        switching model sizes always unloads & collects the previous model before
        allocating the new one.
      - Generation tokens prevent stale/cancelled background loads from resurrecting
        a model after ``unload()`` or clobbering a newer model-size selection.
    """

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
        """Serialize model teardown + construction under ``_load_lock``."""
        with self._load_lock:
            old_model: Any = None
            with self._state_lock:
                # Stale preload cancelled by unload() or superseded by a newer model selection
                if expected_gen is not None and (
                    expected_gen != self._generation or self._desired_size != size
                ):
                    return None

                if self._model is not None and self._loaded_size == size:
                    self._loading = False
                    self._status_text = f"Ready ({size} · 8 languages)"
                    return self._model

                # Unload any previously loaded different model BEFORE constructing the new one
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

            # Release old model memory BEFORE allocating the new model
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

            # Verify generation is still active before publishing the newly constructed model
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
        """Start one persistent daemon loader thread so glibc reuses a single malloc arena."""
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
        """Download (first time only) and load the Whisper model on a single persistent worker.

        If a different model size is currently loaded, it is unloaded immediately before
        the new model begins loading. If a previous load is in-flight for a different size,
        that load is superseded and discarded upon completion before the new size loads.
        """
        size = self._normalize_size(model_size)
        old_model: Any = None
        with self._state_lock:
            if self._model is not None and self._loaded_size == size and self._desired_size == size:
                if on_status:
                    on_status(self._status_text)
                return
            if self._loading and self._desired_size == size:
                return

            # Switching model or starting fresh: bump generation and drop previous model immediately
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
        """Release the loaded Whisper model from RAM and cancel any in-flight load."""
        old_model: Any = None
        with self._state_lock:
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
        else:
            trim_process_memory()

    def transcribe_auto(
        self,
        pcm_bytes: bytes,
        model_size: str = "base",
        sample_rate: int = 16000,
        allowed_languages: tuple[str, ...] = ALLOWED_AUTO_LANGUAGES,
        on_status: Callable[[str], None] | None = None,
    ) -> AutoTranscriptionResult:
        """Detect language within `allowed_languages` and transcribe locally."""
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

            # Step 1: Acoustic language ID constrained strictly to allowed_languages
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
                # Fallback if detect_language helper is absent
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

            # Step 2: Decode speech locked to the detected language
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
