"""Tes review menyeluruh: preload Whisper/Piper, Gemini streaming/timeout fallback, dan peringatan perangkat."""

from __future__ import annotations

import sys
import types as pytypes
from typing import Any

from app.config import AppConfig
from app.engineer.llm import RADIO_ERROR_REPLY, GeminiEngineerLlm
from app.engineer.tools import EngineerToolbox
from app.state.live_state import LiveState
from app.voice.ptt import MockPttController
from app.voice.queue import VoiceQueue
from app.voice.service import VoiceEngineerService
from app.voice.stt import MockAudioRecorder, MockSttEngine
from app.voice.tts import MockTtsEngine


class _CountingStt(MockSttEngine):
    def __init__(self) -> None:
        super().__init__(["Kondisi ban gimana?"])
        self.warmup_calls = 0

    def warmup(self) -> bool:
        self.warmup_calls += 1
        return super().warmup()


class _CountingTts(MockTtsEngine):
    def __init__(self) -> None:
        super().__init__()
        self.warmup_calls = 0

    def warmup(self) -> bool:
        self.warmup_calls += 1
        return super().warmup()


def test_voice_service_preloads_stt_and_tts_on_start() -> None:
    """Whisper & Piper harus di-preload + warm-up saat service.start(), bukan saat PTT pertama."""
    cfg = AppConfig()
    state = LiveState()
    toolbox = EngineerToolbox(state=state)
    vq = VoiceQueue()
    stt = _CountingStt()
    tts = _CountingTts()

    svc = VoiceEngineerService(
        config=cfg,
        toolbox=toolbox,
        voice_queue=vq,
        ptt=MockPttController(),
        recorder=MockAudioRecorder(),
        stt=stt,
        tts=tts,
        mock_all=True,
        start_tts_worker=False,
    )
    assert stt.warmup_calls == 0
    assert tts.warmup_calls == 0

    svc.start()
    try:
        assert stt.warmup_calls == 1
        assert tts.warmup_calls == 1
        snap = svc.status_snapshot()
        assert snap["preloaded"]["stt"] is True
        assert snap["preloaded"]["tts"] is True
    finally:
        svc.stop()


def test_voice_service_reports_clear_warnings_when_devices_or_keys_missing() -> None:
    """Jika mic, setir Fantech, Piper, atau GEMINI_API_KEY tidak ada, status berisi peringatan jelas."""
    cfg = AppConfig()
    cfg.gemini_api_key = ""
    cfg.voice.piper_voice = ""
    cfg.voice.tts_engine = "piper"
    cfg.ptt.device = "joystick"

    state = LiveState()
    toolbox = EngineerToolbox(state=state)
    vq = VoiceQueue()
    svc = VoiceEngineerService(
        config=cfg,
        toolbox=toolbox,
        voice_queue=vq,
        mock_all=True,
        start_tts_worker=False,
    )
    warnings = svc.status_snapshot()["warnings"]
    components = {w["component"] for w in warnings}
    assert "microphone" in components
    assert "wheel" in components
    assert "piper" in components
    assert "gemini_api_key" in components


def _install_fake_genai_module(monkeypatch: Any, stream_fn: Any) -> None:
    fake_types = pytypes.ModuleType("google.genai.types")

    class _FakeObj:
        def __init__(self, **kwargs: Any) -> None:
            for k, v in kwargs.items():
                setattr(self, k, v)

    fake_types.HttpOptions = _FakeObj  # type: ignore[attr-defined]
    fake_types.FunctionDeclaration = _FakeObj  # type: ignore[attr-defined]
    fake_types.Tool = _FakeObj  # type: ignore[attr-defined]
    fake_types.GenerateContentConfig = _FakeObj  # type: ignore[attr-defined]
    fake_types.Content = _FakeObj  # type: ignore[attr-defined]

    class _FakePart:
        @staticmethod
        def from_function_response(**kwargs: Any) -> _FakeObj:
            return _FakeObj(**kwargs)

    fake_types.Part = _FakePart  # type: ignore[attr-defined]

    fake_genai = pytypes.ModuleType("google.genai")
    fake_genai.types = fake_types  # type: ignore[attr-defined]

    class _FakeClient:
        def __init__(self, api_key: str, http_options: Any = None) -> None:
            self.api_key = api_key
            self.http_options = http_options
            self.models = pytypes.SimpleNamespace(generate_content_stream=stream_fn)

    fake_genai.Client = _FakeClient  # type: ignore[attr-defined]

    fake_google = pytypes.ModuleType("google")
    fake_google.genai = fake_genai  # type: ignore[attr-defined]

    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)
    monkeypatch.setitem(sys.modules, "google.genai.types", fake_types)


def test_gemini_llm_streaming_uses_configured_model_and_falls_back_on_error(monkeypatch: Any) -> None:
    """GeminiEngineerLlm memakai model dari config.toml (gemini-4-hydrogen), streaming, & fallback 'Radio bermasalah'."""
    called_models: list[str] = []

    def _ok_stream(*, model: str, contents: Any, config: Any) -> Any:
        _ = (contents, config)
        called_models.append(model)
        yield pytypes.SimpleNamespace(text="Gap ke depan ", function_calls=[])
        yield pytypes.SimpleNamespace(text="1,2 detik. Push.", function_calls=[])

    _install_fake_genai_module(monkeypatch, _ok_stream)

    cfg = AppConfig()
    assert cfg.engineer.model == "gemini-3.5-flash-lite"
    toolbox = EngineerToolbox(state=LiveState())
    llm = GeminiEngineerLlm(
        api_key="dummy-key",
        model=cfg.engineer.model,
        toolbox=toolbox,
        max_words=20,
        timeout_s=5.0,
    )
    reply = llm.ask("Berapa gap ke depan?")
    assert called_models == ["gemini-3.5-flash-lite"]
    assert "1,2" in reply.answer

    # Simulasikan error/timeout API -> harus menjawab 'Radio bermasalah' tanpa crash
    def _fail_stream(*, model: str, contents: Any, config: Any) -> Any:
        _ = (model, contents, config)
        raise TimeoutError("simulated timeout")

    _install_fake_genai_module(monkeypatch, _fail_stream)
    llm_fail = GeminiEngineerLlm(
        api_key="dummy-key",
        model=cfg.engineer.model,
        toolbox=toolbox,
        max_words=20,
        timeout_s=2.0,
    )
    fail_reply = llm_fail.ask("Kondisi ban?")
    assert fail_reply.answer == RADIO_ERROR_REPLY


def test_gemini_llm_switches_immediately_to_fallback_model_on_503_or_429(monkeypatch: Any, caplog: Any) -> None:
    """Reproduksi Bug 9: saat 503/429 langsung coba engineer.fallback_models dan log model yang menjawab."""
    import time

    called_models: list[str] = []

    def _overload_then_ok(*, model: str, contents: Any, config: Any) -> Any:
        _ = (contents, config)
        called_models.append(model)
        if model == "gemini-4-hydrogen":
            raise RuntimeError("503 UNAVAILABLE: model is currently experiencing high demand")
        if model == "gemini-2.5-flash":
            raise RuntimeError("429 RESOURCE_EXHAUSTED: rate limit exceeded")
        yield pytypes.SimpleNamespace(text="Ban aman, push sekarang.", function_calls=[])

    _install_fake_genai_module(monkeypatch, _overload_then_ok)

    cfg = AppConfig()
    assert hasattr(cfg.engineer, "fallback_models")
    assert len(cfg.engineer.fallback_models) >= 1

    toolbox = EngineerToolbox(state=LiveState())
    llm = GeminiEngineerLlm(
        api_key="dummy-key",
        model="gemini-4-hydrogen",
        fallback_models=["gemini-2.5-flash", "gemini-2.5-flash-lite"],
        toolbox=toolbox,
        max_words=20,
        timeout_s=10.0,
    )

    t0 = time.perf_counter()
    with caplog.at_level("INFO"):
        reply = llm.ask("Kondisi ban?")
    elapsed = time.perf_counter() - t0

    assert called_models == ["gemini-4-hydrogen", "gemini-2.5-flash", "gemini-2.5-flash-lite"]
    assert "Ban aman" in reply.answer
    assert reply.model_used == "gemini-2.5-flash-lite"
    assert elapsed < 1.0
    assert any("gemini-2.5-flash-lite" in r.message for r in caplog.records)


def test_gemini_minimal_thinking_max_tokens_and_first_sentence_streaming_tts(monkeypatch: Any) -> None:
    """Reproduksi Bug 10: thinking minimal, batas output token kecil, dan TTS mulai dari kalimat pertama."""
    import time

    captured_configs: list[Any] = []
    stream_events: list[tuple[str, float]] = []

    def _two_sentence_stream(*, model: str, contents: Any, config: Any) -> Any:
        _ = (model, contents)
        captured_configs.append(config)
        yield pytypes.SimpleNamespace(text="Gap ke depan 1,2 detik. ", function_calls=[])
        time.sleep(0.25)
        yield pytypes.SimpleNamespace(text="Push sekarang, ban masih oke.", function_calls=[])

    _install_fake_genai_module(monkeypatch, _two_sentence_stream)
    # Tambahkan ThinkingConfig & ThinkingLevel pada fake types
    fake_types = sys.modules["google.genai.types"]
    fake_types.ThinkingConfig = lambda **kw: pytypes.SimpleNamespace(**kw)  # type: ignore[attr-defined]
    fake_types.ThinkingLevel = pytypes.SimpleNamespace(MINIMAL="MINIMAL", LOW="LOW")  # type: ignore[attr-defined]

    toolbox = EngineerToolbox(state=LiveState())
    llm = GeminiEngineerLlm(
        api_key="dummy-key",
        model="gemini-4-hydrogen",
        toolbox=toolbox,
        max_words=20,
        timeout_s=10.0,
    )

    t0 = time.perf_counter()
    emitted: list[str] = []

    def _on_sentence(sent: str) -> None:
        stream_events.append((sent, time.perf_counter() - t0))
        emitted.append(sent)

    reply = llm.ask("Berapa gap ke depan?", on_sentence=_on_sentence)
    total_s = time.perf_counter() - t0

    assert len(captured_configs) == 1
    gen_cfg = captured_configs[0]
    assert getattr(gen_cfg, "max_output_tokens", None) is not None
    assert gen_cfg.max_output_tokens <= 128
    assert getattr(gen_cfg, "thinking_config", None) is not None

    # Kalimat pertama harus sudah dikirim ke callback sebelum kalimat kedua selesai (~0.25s kemudian)
    assert len(emitted) == 2
    assert "Gap ke depan" in emitted[0]
    assert stream_events[0][1] < 0.15
    assert total_s >= 0.22
    assert "Push sekarang" in reply.answer


def test_gemini_reads_candidates_parts_without_touching_chunk_text(monkeypatch: Any) -> None:
    """Membaca candidates.content.parts langsung agar tidak memicu warning non-text parts dan melewati part thought."""

    class _StrictChunk:
        def __init__(self, parts: list[Any]) -> None:
            self.candidates = [pytypes.SimpleNamespace(content=pytypes.SimpleNamespace(parts=parts))]

        @property
        def text(self) -> str:
            raise AssertionError("chunk.text tidak boleh diakses saat candidates tersedia!")

        @property
        def function_calls(self) -> list[Any]:
            raise AssertionError("chunk.function_calls tidak boleh diakses saat candidates tersedia!")

    def _stream_with_thought_and_text(*, model: str, contents: Any, config: Any) -> Any:
        _ = (model, contents, config)
        yield _StrictChunk(
            [
                pytypes.SimpleNamespace(text="berpikir sebentar", thought=True, function_call=None),
                pytypes.SimpleNamespace(text="Ban Medium masih aman.", thought=False, function_call=None),
            ]
        )

    _install_fake_genai_module(monkeypatch, _stream_with_thought_and_text)
    toolbox = EngineerToolbox(state=LiveState())
    llm = GeminiEngineerLlm(
        api_key="dummy-key",
        model="gemini-4-hydrogen",
        toolbox=toolbox,
        max_words=20,
        timeout_s=10.0,
    )
    reply = llm.ask("Gimana kondisi ban?")
    assert reply.answer == "Ban Medium masih aman."
    assert reply.tool_calls == []



