"""Tes reproduksi & verifikasi Bug 25:
Mode audio Gemini harus mengembalikan teks yang didengar + jawaban (output terstruktur),
dicatat sebagai [STT] "<pertanyaan>" di log (bukan "(audio Gemini)"),
dan tampil di kotak Radio dashboard (`last_interaction.transcript`).
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.config import AppConfig, VoiceConfig, load_config
from app.engineer.llm import (
    BaseEngineerLlm,
    EngineerReply,
    GeminiEngineerLlm,
    parse_structured_audio_response,
)
from app.engineer.tools import EngineerToolbox
from app.state.live_state import LiveState
from app.voice.ptt import MockPttController
from app.voice.queue import VoiceQueue
from app.voice.service import VoiceEngineerService
from app.voice.stt import MockAudioRecorder, MockSttEngine
from app.voice.tts import MockTtsEngine, PiperTtsEngine, create_tts_engine, make_silent_wav


def test_parse_structured_audio_response_formats() -> None:
    tr, ans = parse_structured_audio_response(
        "TRANSKRIP: Gap ke belakang berapa?\nJAWABAN: Norris di belakang gap 5,2 detik."
    )
    assert tr == "Gap ke belakang berapa?"
    assert ans == "Norris di belakang gap 5,2 detik."

    # Silent / tidak terdengar -> transcript kosong
    tr2, ans2 = parse_structured_audio_response(
        "TRANSKRIP: TIDAK_TERDENGAR\nJAWABAN: Ulangi pesan, suara tidak jelas."
    )
    assert tr2 == ""
    assert "Ulangi pesan" in ans2

    # Fallback JSON
    tr3, ans3 = parse_structured_audio_response(
        '{"transcript": "Ban aman?", "answer": "Ban Soft umur 2 lap, wear 4 persen."}'
    )
    assert tr3 == "Ban aman?"
    assert "Soft" in ans3

    # Fallback teks polos tanpa label
    tr4, ans4 = parse_structured_audio_response("Kamu P1, terus push.")
    assert tr4 == ""
    assert ans4 == "Kamu P1, terus push."


def test_gemini_audio_streaming_skips_transcript_and_streams_only_answer() -> None:
    """Streaming on_sentence hanya boleh meneruskan JAWABAN ke TTS, tidak boleh membacakan TRANSKRIP."""
    state = LiveState()
    toolbox = EngineerToolbox(state=state)
    llm = GeminiEngineerLlm(
        api_key="dummy-key",
        model="gemini-3.5-flash-lite",
        toolbox=toolbox,
    )

    chunks = [
        SimpleNamespace(text="TRANS"),
        SimpleNamespace(text="KRIP: Gap belakang "),
        SimpleNamespace(text="berapa?\nJAW"),
        SimpleNamespace(text="ABAN: Norris di belakang gap 5,2 detik. "),
        SimpleNamespace(text="Aman, terus push."),
    ]

    class _FakeModels:
        def generate_content_stream(self, **_kwargs: Any) -> Any:
            return iter(chunks)

    llm._client = SimpleNamespace(models=_FakeModels())
    streamed: list[str] = []
    reply = llm.ask_audio(make_silent_wav(duration_ms=500).replace(bytes(200), bytes((0, 16)) * 100), on_sentence=streamed.append)

    assert reply.transcript == "Gap belakang berapa?"
    assert reply.question == "Gap belakang berapa?"
    assert "Norris di belakang" in reply.answer
    assert "TRANSKRIP" not in reply.answer
    assert "JAWABAN" not in reply.answer
    assert len(streamed) >= 1
    assert all("TRANSKRIP" not in s and "Gap belakang" not in s for s in streamed)
    assert any("Norris" in s for s in streamed)


def test_voice_service_logs_real_transcript_and_exposes_to_dashboard(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Log [STT] dan last_interaction.transcript harus mencatat ucapan pembalap, bukan '(audio Gemini)'."""
    state = LiveState()
    toolbox = EngineerToolbox(state=state)
    vq = VoiceQueue()

    class _FakeStructuredAudioLlm(BaseEngineerLlm):
        is_mock = False

        def ask(self, question: str, *, on_sentence: Any = None) -> EngineerReply:
            raise AssertionError("ask() tidak dipanggil di mode audio Gemini")

        def ask_audio(self, wav_bytes: bytes, *, on_sentence: Any = None) -> EngineerReply:
            _ = wav_bytes
            ans = "Norris di belakang gap 4,7 detik."
            if on_sentence is not None:
                on_sentence(ans)
            return EngineerReply(
                question="Gap belakang berapa?",
                transcript="Gap belakang berapa?",
                answer=ans,
                tool_calls=[],
                latency_s=0.4,
                used_mock=False,
                model_used="gemini-3.5-flash-lite",
            )

    svc = VoiceEngineerService(
        config=AppConfig(voice=VoiceConfig(stt_engine="gemini")),
        toolbox=toolbox,
        voice_queue=vq,
        ptt=MockPttController(),
        recorder=MockAudioRecorder(),
        stt=MockSttEngine(),
        llm=_FakeStructuredAudioLlm(),
        tts=MockTtsEngine(),
        start_tts_worker=False,
    )

    with caplog.at_level(logging.INFO, logger="app.voice.service"):
        res = svc.process_ptt_release()

    assert res.transcript == "Gap belakang berapa?"
    assert res.transcript != "(audio Gemini)"
    snap = svc.status_snapshot()
    assert snap["last_interaction"]["transcript"] == "Gap belakang berapa?"
    assert any('[STT] "Gap belakang berapa?"' in r.message for r in caplog.records)
    assert not any('"(audio Gemini)"' in r.message for r in caplog.records)


def test_real_gemini_audio_returns_structured_transcript_and_answer() -> None:
    """Uji langsung ke Gemini API: audio sintetis harus mengembalikan transcript & answer terpisah."""
    cfg = load_config()
    if not cfg.gemini_api_key.strip():
        pytest.skip("GEMINI_API_KEY tidak tersedia di .env")
    onnx_files = sorted((REPO_ROOT / "voices").glob("*.onnx"))
    if not onnx_files:
        pytest.skip("Model suara Piper tidak ditemukan di voices/*.onnx")

    piper = create_tts_engine(
        VoiceConfig(tts_engine="piper", piper_voice=str(onnx_files[0])),
        root_dir=REPO_ROOT,
    )
    assert isinstance(piper, PiperTtsEngine)
    wav_bytes = piper.synthesize("Bagaimana kondisi ban sekarang?")

    state = LiveState()
    toolbox = EngineerToolbox(state=state, alerts_config=cfg.alerts)
    llm = GeminiEngineerLlm(
        api_key=cfg.gemini_api_key.strip(),
        model=cfg.engineer.model,
        fallback_models=cfg.engineer.fallback_models,
        toolbox=toolbox,
        max_words=cfg.engineer.max_words,
        max_output_tokens=cfg.engineer.max_output_tokens,
        thinking_level=cfg.engineer.thinking_level,
        timeout_s=cfg.engineer.timeout_s,
    )

    streamed: list[str] = []
    reply = llm.ask_audio(wav_bytes, on_sentence=streamed.append)
    assert reply.answer != "Radio bermasalah"
    assert reply.transcript.strip() != "", f"Transkrip kosong dari Gemini audio: {reply}"
    assert "ban" in reply.transcript.lower(), f"Transkrip tidak sesuai ucapan: {reply.transcript!r}"
    assert "TRANSKRIP" not in reply.answer.upper()
    assert "JAWABAN" not in reply.answer.upper()
