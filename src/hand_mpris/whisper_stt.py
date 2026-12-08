"""Local LLM-free automatic language detection + speech-to-text using faster-whisper.

Restricts automatic language identification strictly to:
  Portuguese (pt), English (en), Spanish (es), German (de),
  French (fr), Japanese (ja), Chinese (zh), Russian (ru).
"""

from __future__ import annotations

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


class WhisperAutoSTT:
    """Thread-safe lazy loader & runner for local CTranslate2 INT8 Whisper models."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._model: Any = None
        self._loaded_size: str = ""
        self._loading: bool = False
        self._status_text: str = "Not loaded"

    @property
    def is_loaded(self) -> bool:
        with self._lock:
            return self._model is not None

    @property
    def is_loading(self) -> bool:
        with self._lock:
            return self._loading

    @property
    def loaded_model_size(self) -> str:
        with self._lock:
            return self._loaded_size

    @property
    def status_text(self) -> str:
        with self._lock:
            return self._status_text

    def _ensure_model(
        self,
        model_size: str,
        on_status: Callable[[str], None] | None = None,
    ) -> Any:
        size = model_size if model_size in ("base", "small") else "base"
        with self._lock:
            if self._model is not None and self._loaded_size == size:
                return self._model
            self._loading = True
            self._status_text = f"Loading Whisper ({size})…"

        if on_status:
            on_status(f"Loading Whisper ({size})…")

        try:
            from faster_whisper import WhisperModel

            threads = max(2, min(6, (os.cpu_count() or 4) // 2 + 2))
            model = WhisperModel(
                size,
                device="cpu",
                compute_type="int8",
                cpu_threads=threads,
            )
            with self._lock:
                self._model = model
                self._loaded_size = size
                self._loading = False
                self._status_text = f"Ready ({size} · 8 languages)"
            if on_status:
                on_status(f"Ready ({size} · 8 languages)")
            return model
        except Exception as exc:
            with self._lock:
                self._loading = False
                self._status_text = f"Whisper error: {exc}"
            if on_status:
                on_status(f"Whisper error: {exc}")
            raise

    def preload_async(
        self,
        model_size: str = "base",
        on_status: Callable[[str], None] | None = None,
    ) -> None:
        """Download (first time only) and load the Whisper model in a background thread."""
        size = model_size if model_size in ("base", "small") else "base"
        with self._lock:
            if self._model is not None and self._loaded_size == size:
                if on_status:
                    on_status(self._status_text)
                return
            if self._loading:
                return

        def _worker() -> None:
            try:
                self._ensure_model(size, on_status=on_status)
            except Exception as exc:
                logger.warning("Whisper preload failed: %s", exc)

        threading.Thread(
            target=_worker,
            name="hand-mpris-whisper-load",
            daemon=True,
        ).start()

    def unload(self) -> None:
        """Release the loaded Whisper model from RAM when auto-detect is disabled."""
        with self._lock:
            self._model = None
            self._loaded_size = ""
            self._loading = False
            self._status_text = "Disabled"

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
