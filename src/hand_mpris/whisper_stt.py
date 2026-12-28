"""Backward-compatible shim for the bundled Voice Assistant Whisper STT runner.

The canonical implementation now lives in
``hand_mpris.plugins.bundled.voice_assistant.whisper``.
"""

from __future__ import annotations

from hand_mpris.plugins.bundled.voice_assistant.whisper import (
    ALLOWED_AUTO_LANGUAGES,
    LANGUAGE_LABELS,
    WHISPER_MODELS,
    AutoTranscriptionResult,
    WhisperAutoSTT,
    pcm16_to_float32,
    select_best_allowed_language,
)

__all__ = [
    "ALLOWED_AUTO_LANGUAGES",
    "LANGUAGE_LABELS",
    "WHISPER_MODELS",
    "AutoTranscriptionResult",
    "WhisperAutoSTT",
    "pcm16_to_float32",
    "select_best_allowed_language",
]
