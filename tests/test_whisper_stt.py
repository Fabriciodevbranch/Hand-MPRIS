"""Unit tests for local Whisper auto-language detection and PCM conversion."""

from __future__ import annotations

import numpy as np

from hand_mpris.whisper_stt import (
    ALLOWED_AUTO_LANGUAGES,
    WhisperAutoSTT,
    pcm16_to_float32,
    select_best_allowed_language,
)


def test_allowed_auto_languages_exact_set() -> None:
    assert set(ALLOWED_AUTO_LANGUAGES) == {"pt", "en", "es", "de", "fr", "ja", "zh", "ru"}
    assert len(ALLOWED_AUTO_LANGUAGES) == 8


def test_pcm16_to_float32_normalization() -> None:
    samples = np.array([0, 16384, -32768], dtype=np.int16)
    arr = pcm16_to_float32(samples.tobytes())
    assert arr.dtype == np.float32
    assert len(arr) == 3
    assert abs(arr[0] - 0.0) < 1e-6
    assert abs(arr[1] - 0.5) < 1e-4
    assert abs(arr[2] - (-1.0)) < 1e-6


def test_select_best_allowed_language_ignores_disallowed_languages() -> None:
    # Even if Dutch (nl) or Galician (gl) scores highest overall, only the 8 allowed languages qualify
    probs = [
        ("nl", 0.62),
        ("gl", 0.55),
        ("de", 0.31),
        ("pt", 0.24),
        ("en", 0.12),
    ]
    lang, prob = select_best_allowed_language(probs)
    assert lang == "de"
    assert abs(prob - 0.31) < 1e-6

    # Verify Japanese/Chinese/Russian/French are accepted
    probs_ja = [("ko", 0.70), ("ja", 0.48), ("zh", 0.15), ("ru", 0.05)]
    lang2, prob2 = select_best_allowed_language(probs_ja)
    assert lang2 == "ja"
    assert abs(prob2 - 0.48) < 1e-6


def test_whisper_auto_stt_transcribe_uses_constrained_language() -> None:
    class _FakeSeg:
        def __init__(self, text: str) -> None:
            self.text = text

    class _FakeModel:
        def __init__(self) -> None:
            self.transcribed_lang = None

        def detect_language(self, _audio):
            return (
                "gl",
                0.55,
                [("gl", 0.55), ("pt", 0.42), ("es", 0.10), ("en", 0.05)],
            )

        def transcribe(self, _audio, language=None, **_kwargs):
            self.transcribed_lang = language
            return [_FakeSeg("Legião Urbana Tempo Perdido")], None

    stt = WhisperAutoSTT()
    fake = _FakeModel()
    stt._model = fake
    stt._loaded_size = "base"

    pcm = np.zeros(16000, dtype=np.int16).tobytes()  # 1.0s audio
    res = stt.transcribe_auto(pcm, model_size="base")
    assert res.error == ""
    assert res.language == "pt"
    assert fake.transcribed_lang == "pt"
    assert res.text == "Legião Urbana Tempo Perdido"


def test_whisper_auto_stt_rejects_short_audio() -> None:
    stt = WhisperAutoSTT()
    res = stt.transcribe_auto(b"\x00\x00" * 100, sample_rate=16000)
    assert res.text == ""
    assert "short" in res.error.lower()
