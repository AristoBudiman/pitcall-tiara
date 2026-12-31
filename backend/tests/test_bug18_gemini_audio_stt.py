"""Tes reproduksi & verifikasi Bug 18:
- Input audio PTT langsung ke Gemini (1 panggilan: WAV + konteks telemetri live)
- Config voice.stt_engine = "gemini" | "whisper" (default "gemini")
- Whisper sebagai cadangan offline dengan cpu_threads dibatasi + filter halusinasi kata berulang
- Pipeline UDP tidak melambat saat suara diproses
"""

from __future__ import annotations

import asyncio
import socket
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.config import AppConfig, VoiceConfig, load_config
from app.engineer.llm import BaseEngineerLlm, EngineerReply, GeminiEngineerLlm
from app.engineer.tools import EngineerToolbox
from app.parser.header import PacketId
from app.state.live_state import LiveState
from app.state.pipeline import TelemetryPipeline
from app.udp.receiver import UdpReceiver
from app.udp.recorder import iter_recorded_packets
from app.voice.ptt import MockPttController
from app.voice.queue import VoiceQueue
from app.voice.service import VoiceEngineerService
from app.voice.stt import (
    FasterWhisperStt,
    MockAudioRecorder,
    MockSttEngine,
    generate_f1_cockpit_noise,
    mix_f1_cockpit_noise,
    normalize_f1_transcript,
    pcm16_to_wav_bytes,
    strip_stt_hallucinations,
)
from app.voice.tts import MockTtsEngine, PiperTtsEngine, create_tts_engine, make_silent_wav
from tools.synth import build_motion_packet, make_header


def _latest_real_recording() -> Path | None:
    rec_dir = REPO_ROOT / "recordings"
    if not rec_dir.exists():
        return None
    race1 = rec_dir / "20261127_213745_session.bin"
    if race1.exists():
        return race1
    files = sorted(rec_dir.glob("*.bin"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0] if files else None


def _load_p2_state_from_recording(rec_path: Path) -> LiveState:
    pipeline = TelemetryPipeline(expected_format=2025)
    for rec in iter_recorded_packets(rec_path):
        pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)
        st = pipeline.state
        p = st.player_car
        if p.lap_num >= 2 and p.position == 2 and float(st.session.session_time) >= 96.5:
            return st
    return pipeline.state


def test_voice_config_stt_engine_default_gemini_and_validation() -> None:
    cfg = VoiceConfig()
    assert cfg.stt_engine == "gemini"
    assert cfg.stt_cpu_threads == 2

    cfg_w = VoiceConfig(stt_engine="whisper", stt_cpu_threads=3)
    assert cfg_w.stt_engine == "whisper"
    assert cfg_w.stt_cpu_threads == 3

    with pytest.raises(ValueError):
        VoiceConfig(stt_engine="invalid_engine")


def test_whisper_hallucination_filter_and_cpu_threads() -> None:
    # Reproduksi halusinasi nyata dari balapan sungguhan
    assert strip_stt_hallucinations("diknau, berapa, kena, kena, kena, kena,") == ""
    assert strip_stt_hallucinations("kena, kena, kena") == ""
    assert strip_stt_hallucinations("berjalan, asal, suara, di lecil, asal, asal,") == ""
    assert strip_stt_hallucinations("Terima kasih telah menonton.") == ""

    # Kata ganda F1 sah (2x) dan kalimat normal tetap utuh
    assert normalize_f1_transcript("Box box lap ini") == "Box box lap ini"
    assert strip_stt_hallucinations("Sibuk tentu penalti, lap, penalti, lap, penalti.") == ""
    assert (
        normalize_f1_transcript("mobil depan pakai ban apa")
        == "mobil depan pakai ban apa"
    )
    assert (
        normalize_f1_transcript("berapa di depan berapa di depan")
        == "berapa di depan"
    )

    # Pastikan FasterWhisperStt meneruskan threshold halusinasi & membuang segmen buruk
    captured_kwargs: dict[str, Any] = {}

    class _FakeWhisperModel:
        def transcribe(self, _audio: Any, **kwargs: Any) -> tuple[list[Any], Any]:
            captured_kwargs.update(kwargs)
            segs = [
                # Segmen noise dengan compression_ratio tinggi -> harus dibuang
                SimpleNamespace(
                    text="kena kena kena kena kena",
                    compression_ratio=3.2,
                    avg_logprob=-0.4,
                    no_speech_prob=0.1,
                ),
                # Segmen ucapan valid
                SimpleNamespace(
                    text="Mobil depan pakai ban apa?",
                    compression_ratio=1.1,
                    avg_logprob=-0.25,
                    no_speech_prob=0.05,
                ),
            ]
            return segs, SimpleNamespace(language="id")

    stt = FasterWhisperStt(model_size="base", cpu_threads=2)
    assert stt.cpu_threads == 2
    stt._model = _FakeWhisperModel()
    res = stt.transcribe(make_silent_wav(duration_ms=400, sample_rate=16000))
    assert res.text == "Mobil depan pakai ban apa?"
    assert captured_kwargs["compression_ratio_threshold"] == pytest.approx(1.8)
    assert captured_kwargs["log_prob_threshold"] == pytest.approx(-0.8)
    assert captured_kwargs["no_speech_threshold"] == pytest.approx(0.6)


def test_gemini_direct_audio_flow_and_offline_whisper_fallback() -> None:
    state = LiveState()
    toolbox = EngineerToolbox(state=state)
    vq = VoiceQueue()

    # 1. Mode utama stt_engine="gemini": kirim WAV langsung ke llm.ask_audio tanpa menyentuh Whisper
    audio_calls: list[int] = []

    class _FakeGeminiAudioLlm(BaseEngineerLlm):
        is_mock = False

        def ask(self, question: str, *, on_sentence: Callable[[str], None] | None = None) -> EngineerReply:
            raise AssertionError("ask(text) tidak boleh dipanggil saat stt_engine='gemini' online!")

        def ask_audio(
            self,
            wav_bytes: bytes,
            *,
            on_sentence: Callable[[str], None] | None = None,
        ) -> EngineerReply:
            audio_calls.append(len(wav_bytes))
            ans = "Piastri di depan pakai Soft umur 1 lap."
            if on_sentence is not None:
                on_sentence(ans)
            return EngineerReply(
                question="(audio Gemini)",
                answer=ans,
                tool_calls=[],
                latency_s=0.45,
                used_mock=False,
                model_used="gemini-3.5-flash-lite",
            )

    class _NeverCalledWhisper(MockSttEngine):
        def transcribe(self, wav_bytes: bytes) -> Any:
            raise AssertionError("Whisper tidak boleh dipanggil saat Gemini Audio aktif!")

    cfg = AppConfig(voice=VoiceConfig(stt_engine="gemini", latency_target_s=3.0))
    svc = VoiceEngineerService(
        config=cfg,
        toolbox=toolbox,
        voice_queue=vq,
        ptt=MockPttController(),
        recorder=MockAudioRecorder(),
        stt=_NeverCalledWhisper(),
        llm=_FakeGeminiAudioLlm(),
        tts=MockTtsEngine(),
        start_tts_worker=False,
    )
    res = svc.process_ptt_release()
    assert len(audio_calls) == 1 and audio_calls[0] > 44
    assert "Piastri" in res.answer
    assert res.latency.stt_s == 0.0

    # 2. Jika Gemini offline (network_error=True), otomatis fallback ke Whisper lokal + MockEngineerLlm
    class _OfflineGeminiLlm(BaseEngineerLlm):
        is_mock = False

        def ask(self, question: str, *, on_sentence: Callable[[str], None] | None = None) -> EngineerReply:
            return EngineerReply(question=question, answer="", network_error=True)

        def ask_audio(
            self,
            wav_bytes: bytes,
            *,
            on_sentence: Callable[[str], None] | None = None,
        ) -> EngineerReply:
            return EngineerReply(
                question="(audio Gemini)",
                answer="Radio bermasalah",
                network_error=True,
            )

    whisper_fb = MockSttEngine(["Gimana kondisi ban?"])
    svc_off = VoiceEngineerService(
        config=cfg,
        toolbox=toolbox,
        voice_queue=VoiceQueue(),
        ptt=MockPttController(),
        recorder=MockAudioRecorder(),
        stt=whisper_fb,
        llm=_OfflineGeminiLlm(),
        tts=MockTtsEngine(),
        start_tts_worker=False,
    )
    res_off = svc_off.process_ptt_release()
    assert res_off.transcript == "Gimana kondisi ban?"
    assert "ban" in res_off.answer.lower()


def test_udp_pipeline_rate_does_not_drop_during_ptt_processing() -> None:
    """Pastikan laju UDP tetap penuh (~50+/s, 0 drop) saat PTT rilis sedang memproses suara."""

    class _SlowAudioLlm(BaseEngineerLlm):
        is_mock = False

        def ask(self, question: str, *, on_sentence: Callable[[str], None] | None = None) -> EngineerReply:
            return EngineerReply(question=question, answer="Aman.")

        def ask_audio(
            self,
            wav_bytes: bytes,
            *,
            on_sentence: Callable[[str], None] | None = None,
        ) -> EngineerReply:
            time.sleep(0.35)
            return EngineerReply(
                question="(audio Gemini)",
                answer="P1 aman, terus push.",
                latency_s=0.35,
                model_used="gemini-3.5-flash-lite",
            )

    async def _run_concurrent_udp_and_ptt() -> tuple[int, float]:
        pipeline = TelemetryPipeline(expected_format=2025)
        receiver = UdpReceiver(
            host="127.0.0.1",
            port=0,
            expected_format=2025,
            on_packet=lambda _hdr, raw, ts: pipeline.ingest_raw(raw, timestamp_ns=ts),
            stats_interval_s=0.0,
        )
        cfg = AppConfig(voice=VoiceConfig(stt_engine="gemini"))
        ptt = MockPttController()
        tts = MockTtsEngine(simulated_duration_s=0.02)
        svc = VoiceEngineerService(
            config=cfg,
            toolbox=EngineerToolbox(state=pipeline.state),
            voice_queue=VoiceQueue(),
            ptt=ptt,
            recorder=MockAudioRecorder(),
            stt=MockSttEngine(),
            llm=_SlowAudioLlm(),
            tts=tts,
        )

        svc.start()
        await receiver.start()
        try:
            port = receiver.bound_port
            _, raw_motion = build_motion_packet(
                packet_format=2025,
                header=make_header(PacketId.MOTION, packet_format=2025, session_uid=12345),
            )
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                total_sent = 50
                # Picu PTT di awal dan tengah pengiriman 50 paket (~60 Hz)
                ptt.trigger_press()
                ptt.trigger_release()
                for i in range(total_sent):
                    sock.sendto(raw_motion, ("127.0.0.1", port))
                    if i == 25:
                        ptt.trigger_press()
                        ptt.trigger_release()
                    await asyncio.sleep(0.012)
                await asyncio.sleep(0.02)
                rates = receiver.flush_stats_snapshot(now_monotonic=time.monotonic())
            finally:
                sock.close()

            deadline = time.perf_counter() + 2.0
            while len(tts.spoken_texts) < 1 and time.perf_counter() < deadline:
                await asyncio.sleep(0.02)
            return receiver.counts_by_id[PacketId.MOTION], rates.get(PacketId.MOTION, 0.0)
        finally:
            svc.stop()
            await receiver.stop()

    received_count, motion_rate = asyncio.run(_run_concurrent_udp_and_ptt())
    assert received_count == 50
    assert motion_rate >= 48.0


def test_real_gemini_audio_with_synthetic_speech_and_engine_noise() -> None:
    """Uji sungguhan input audio bercampur noise mesin F1 ke Gemini API + konteks rekaman asli."""
    import numpy as np

    cfg = load_config()
    if not cfg.gemini_api_key.strip():
        pytest.skip("GEMINI_API_KEY tidak tersedia di .env")
    rec_path = _latest_real_recording()
    if rec_path is None:
        pytest.skip("Belum ada rekaman asli di recordings/*.bin")
    onnx_files = sorted((REPO_ROOT / "voices").glob("*.onnx"))
    if not onnx_files:
        pytest.skip("Model suara Piper tidak ditemukan di voices/*.onnx")

    piper = create_tts_engine(
        VoiceConfig(tts_engine="piper", piper_voice=str(onnx_files[0])),
        root_dir=REPO_ROOT,
    )
    assert isinstance(piper, PiperTtsEngine)

    clean_wav = piper.synthesize("Mobil di depan pakai ban apa?")
    noisy_wav = mix_f1_cockpit_noise(clean_wav, snr_db=2.0, seed=101)
    assert len(noisy_wav) > 1000

    # Pastikan noise mesin juga bisa dibuat berdiri sendiri
    pure_noise_f32 = generate_f1_cockpit_noise(1.5, sample_rate=16000, seed=7)
    pure_noise_wav = pcm16_to_wav_bytes(
        (np.clip(pure_noise_f32 * 0.35, -0.95, 0.95) * 32767.0).astype(np.int16).tobytes(),
        sample_rate=16000,
    )
    assert len(pure_noise_wav) > 1000

    state = _load_p2_state_from_recording(rec_path)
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

    reply = llm.ask_audio(noisy_wav)
    ans_low = reply.answer.lower()
    assert reply.answer != "Radio bermasalah", f"Gemini gagal menjawab audio: {reply}"
    assert "piastri" in ans_low or "soft" in ans_low, (
        f"Jawaban Gemini audio tidak sesuai data rekaman P2 (Piastri Soft): {reply.answer!r}"
    )
