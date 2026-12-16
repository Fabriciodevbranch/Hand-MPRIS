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


def test_whisper_model_switch_unloads_previous_before_allocating_new() -> None:
    """Switching base -> small must unload & collect base BEFORE constructing small."""
    import gc
    import weakref

    live_refs: list[weakref.ref] = []
    peak_live_during_construct = 0
    constructed: list[str] = []

    class _TrackedModel:
        def __init__(self, size: str) -> None:
            self.size = size

    def factory(size: str):
        nonlocal peak_live_during_construct
        gc.collect()
        alive_now = sum(1 for r in live_refs if r() is not None)
        peak_live_during_construct = max(peak_live_during_construct, alive_now)
        # No previous model may still be alive when allocating the next one!
        assert alive_now == 0, f"Expected 0 live models before constructing {size}, found {alive_now}"
        m = _TrackedModel(size)
        live_refs.append(weakref.ref(m))
        constructed.append(size)
        return m

    stt = WhisperAutoSTT(model_factory=factory)
    m1 = stt._ensure_model("base")
    assert m1.size == "base"
    assert stt.loaded_model_size == "base"
    del m1  # drop test local ref so only WhisperAutoSTT holds it

    m2 = stt._ensure_model("small")
    assert m2.size == "small"
    assert stt.loaded_model_size == "small"
    assert constructed == ["base", "small"]
    assert peak_live_during_construct == 0
    # Previous base model was collected before small was built
    assert live_refs[0]() is None
    del m2


def test_whisper_unload_during_inflight_preload_discards_stale_model() -> None:
    """Calling unload() while preload_async() is constructing a model must not resurrect it."""
    import threading
    import time
    import weakref

    entered = threading.Event()
    release = threading.Event()
    built_ref: list[weakref.ref] = []

    class _SlowModel:
        pass

    def factory(_size: str):
        entered.set()
        release.wait(timeout=3.0)
        m = _SlowModel()
        built_ref.append(weakref.ref(m))
        return m

    stt = WhisperAutoSTT(model_factory=factory)
    stt.preload_async("small")
    assert entered.wait(timeout=2.0)

    # Service turns OFF mid-load
    stt.unload()
    assert stt.is_loaded is False
    assert stt.is_loading is False
    assert stt.status_text == "Disabled"

    release.set()
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline and (not built_ref or built_ref[0]() is not None):
        time.sleep(0.02)

    assert stt.is_loaded is False
    assert stt.loaded_model_size == ""
    assert stt.status_text == "Disabled"
    assert built_ref and built_ref[0]() is None


def test_whisper_switch_during_inflight_preload_supersedes_without_two_models() -> None:
    """Switching base -> small while base is still loading must discard base and load small."""
    import gc
    import threading
    import time
    import weakref

    base_entered = threading.Event()
    release_base = threading.Event()
    small_done = threading.Event()
    refs: dict[str, weakref.ref] = {}
    alive_when_small_built: list[int] = []

    class _DummyModel:
        def __init__(self, size: str) -> None:
            self.size = size

    def factory(size: str):
        if size == "base":
            base_entered.set()
            release_base.wait(timeout=3.0)
            m = _DummyModel("base")
            refs["base"] = weakref.ref(m)
            return m
        gc.collect()
        alive_when_small_built.append(sum(1 for r in refs.values() if r() is not None))
        m = _DummyModel(size)
        refs[size] = weakref.ref(m)
        return m

    stt = WhisperAutoSTT(model_factory=factory)
    stt.preload_async("base")
    assert base_entered.wait(timeout=2.0)

    # Switch to small while base is still loading
    stt.preload_async("small", on_status=lambda s: small_done.set() if "Ready (small" in s else None)
    release_base.set()

    assert small_done.wait(timeout=3.0)
    assert stt.is_loaded is True
    assert stt.loaded_model_size == "small"
    assert alive_when_small_built == [0]
    assert refs["base"]() is None


def test_whisper_duplicate_preload_and_concurrent_transcribe_load_once() -> None:
    """Duplicate preload_async + concurrent transcribe_auto for the same size must load only once."""
    import threading

    entered = threading.Event()
    release = threading.Event()
    calls: list[str] = []

    class _FakeSeg:
        text = "hello"

    class _FakeModel:
        def detect_language(self, _audio):
            return ("en", 0.95, [("en", 0.95)])

        def transcribe(self, _audio, **_kwargs):
            return [_FakeSeg()], None

    def factory(size: str):
        calls.append(size)
        entered.set()
        release.wait(timeout=3.0)
        return _FakeModel()

    stt = WhisperAutoSTT(model_factory=factory)
    stt.preload_async("base")
    assert entered.wait(timeout=2.0)
    stt.preload_async("base")  # Duplicate while loading -> ignored

    result_holder = []
    pcm = np.zeros(16000, dtype=np.int16).tobytes()

    def _run_transcribe() -> None:
        result_holder.append(stt.transcribe_auto(pcm, model_size="base"))

    t = threading.Thread(target=_run_transcribe)
    t.start()
    release.set()
    t.join(timeout=3.0)

    assert len(calls) == 1
    assert len(result_holder) == 1
    assert result_holder[0].text == "hello"


def test_service_does_not_preload_whisper_when_stopped_and_unloads_on_stop() -> None:
    """Whisper must stay unloaded while GestureService is off and unload immediately on stop()."""
    from hand_mpris.config import AppConfig
    from hand_mpris.service import GestureService

    class _FakeMpris:
        pass

    cfg = AppConfig(
        service_enabled=False,
        app_mode="mpris",
        experimental_voice_search=True,
        voice_auto_language=True,
        voice_whisper_model="base",
    )
    svc = GestureService(config=cfg, mpris=_FakeMpris())  # type: ignore[arg-type]
    preload_calls: list[str] = []
    unload_calls: list[int] = []

    svc._voice.start_bridge = lambda: True  # type: ignore[method-assign]
    svc._voice.preload_whisper = lambda size="base": preload_calls.append(size)  # type: ignore[method-assign]
    svc._voice.unload_whisper = lambda: unload_calls.append(1)  # type: ignore[method-assign]

    # Updating config while service is OFF must NOT preload Whisper
    svc.update_config(cfg)
    assert preload_calls == []
    assert len(unload_calls) == 1

    # Stopping the service must unload Whisper
    svc.stop()
    assert len(unload_calls) == 2


def test_whisper_reuses_single_persistent_loader_thread_across_cycles() -> None:
    """Repeated preload/unload cycles must reuse one OS thread to avoid glibc arena bloat."""
    import threading
    import time

    thread_ids: list[int] = []
    ready = threading.Event()

    class _TinyModel:
        pass

    def factory(_size: str):
        thread_ids.append(threading.get_ident())
        return _TinyModel()

    stt = WhisperAutoSTT(model_factory=factory)
    for _ in range(3):
        ready.clear()
        stt.preload_async("base", on_status=lambda s: ready.set() if "Ready" in s else None)
        assert ready.wait(timeout=2.0)
        stt.unload()
        time.sleep(0.01)

    assert len(thread_ids) == 3
    assert len(set(thread_ids)) == 1


def test_service_reuses_single_hand_tracker_and_worker_thread_across_restarts(
    monkeypatch,
) -> None:
    """Start/stop cycles must reuse HandTracker and vision thread, closing tracker only on shutdown()."""
    import threading
    import time
    from hand_mpris import service as svc_mod
    from hand_mpris.config import AppConfig
    from hand_mpris.tracker import HandFrame

    tracker_inits: list[int] = []
    tracker_closes: list[int] = []
    worker_tids: list[int] = []

    class _FakeTracker:
        def __init__(self) -> None:
            tracker_inits.append(1)

        def process(self, _frame, timestamp=None, mirrored=True):
            worker_tids.append(threading.get_ident())
            return HandFrame(timestamp=timestamp or 0.0, landmarks=None)

        def close(self) -> None:
            tracker_closes.append(1)

    class _FakeCam:
        def __init__(self, **_kw) -> None:
            self.active_device_path = "/dev/video0"
            self.active_pixel_format = "MJPG"

        def open(self) -> str:
            return "/dev/video0"

        def read(self):
            return np.zeros((4, 4, 3), dtype=np.uint8)

        def release(self) -> None:
            pass

    class _FakeMpris:
        pass

    monkeypatch.setattr(svc_mod, "HandTracker", _FakeTracker)
    monkeypatch.setattr(svc_mod, "CameraCapture", _FakeCam)

    svc = svc_mod.GestureService(
        config=AppConfig(service_enabled=False, show_preview=False),
        mpris=_FakeMpris(),  # type: ignore[arg-type]
    )
    svc._voice.start_bridge = lambda: True  # type: ignore[method-assign]
    svc._voice.stop_bridge = lambda: None  # type: ignore[method-assign]

    try:
        for _ in range(3):
            svc.start()
            deadline = time.monotonic() + 2.0
            before = len(worker_tids)
            while time.monotonic() < deadline and len(worker_tids) == before:
                time.sleep(0.01)
            svc.stop()
            assert svc.is_running is False

        assert len(tracker_inits) == 1
        assert len(tracker_closes) == 0
        assert len(set(worker_tids)) == 1
    finally:
        svc.shutdown()

    assert len(tracker_closes) == 1
