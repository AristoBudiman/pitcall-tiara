"""Tes reproduksi & verifikasi Bug 24: klik PTT sangat singkat (< 0,3 s) diabaikan tanpa suara."""

from __future__ import annotations

import logging
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.config import AppConfig, VoiceConfig
from app.engineer.llm import BaseEngineerLlm, EngineerReply, MockEngineerLlm
from app.engineer.tools import EngineerToolbox
from app.state.live_state import LiveState
from app.voice.ptt import MockPttController
from app.voice.queue import VoiceQueue
from app.voice.service import VoiceEngineerService
from app.voice.stt import BaseAudioRecorder, BaseSttEngine, MockAudioRecorder, SttResult
from app.voice.tts import MockTtsEngine, make_silent_wav


class _FixedDurationRecorder(BaseAudioRecorder):
    is_mock = True

    def __init__(self, duration_ms: int) -> None:
        self.duration_ms = duration_ms
        self.stop_calls = 0

    def start(self) -> None:
        pass

    def stop(self) -> bytes:
        self.stop_calls += 1
        return make_silent_wav(duration_ms=self.duration_ms, sample_rate=16000)


class _CountingStt(BaseSttEngine):
    is_mock = True

    def __init__(self) -> None:
        self.calls = 0

    def transcribe(self, wav_bytes: bytes) -> SttResult:
        self.calls += 1
        return SttResult(text="", raw_text="", language="id", latency_s=0.01, is_mock=True)


class _CountingGeminiLikeLlm(BaseEngineerLlm):
    is_mock = False

    def __init__(self) -> None:
        self.ask_calls = 0
        self.ask_audio_calls = 0

    def ask(self, question: str, *, on_sentence: Any = None) -> EngineerReply:
        self.ask_calls += 1
        return EngineerReply(question=question, answer="Ulangi pesan, suara tidak jelas.", tool_calls=[], latency_s=0.01, used_mock=False)

    def ask_audio(self, wav_bytes: bytes, *, on_sentence: Any = None) -> EngineerReply:
        self.ask_audio_calls += 1
        return EngineerReply(question="(audio)", answer="Ulangi pesan, suara tidak jelas.", tool_calls=[], latency_s=0.01, used_mock=False)


def test_bug24_short_ptt_under_300ms_ignored_silently_in_both_whisper_and_gemini_modes(
    caplog: object,
) -> None:
    """Reproduksi log balapan baris 38 & 159 (audio 0.040s) dan batas < 0.30s."""
    for stt_engine_mode in ("gemini", "whisper"):
        for dur_ms in (40, 120, 290):
            vq = VoiceQueue()
            cfg = AppConfig(
                voice=VoiceConfig(
                    stt_engine=stt_engine_mode,
                    min_ptt_duration_s=0.3,
                )
            )
            tb = EngineerToolbox(state=LiveState())
            ptt = MockPttController()
            rec = _FixedDurationRecorder(duration_ms=dur_ms)
            stt = _CountingStt()
            llm = _CountingGeminiLikeLlm()
            tts = MockTtsEngine(simulated_duration_s=0.01)

            svc = VoiceEngineerService(
                config=cfg,
                toolbox=tb,
                voice_queue=vq,
                ptt=ptt,
                recorder=rec,
                stt=stt,
                llm=llm,
                tts=tts,
            )
            with caplog.at_level(logging.INFO):  # type: ignore[attr-defined]
                svc.start()
                try:
                    ptt.simulate_hold(0.01)
                    time.sleep(0.08)

                    assert rec.stop_calls == 1
                    assert stt.calls == 0
                    assert llm.ask_calls == 0
                    assert llm.ask_audio_calls == 0
                    assert tts.spoken_texts == []
                    assert vq.pending_count() == 0
                    assert vq.recent() == []
                    assert svc.recent_interactions() == []
                finally:
                    svc.stop()

    assert any("Diabaikan tanpa suara" in r.message for r in caplog.records)  # type: ignore[attr-defined]


def test_bug24_valid_ptt_at_or_above_300ms_still_processed_normally() -> None:
    vq = VoiceQueue()
    cfg = AppConfig(voice=VoiceConfig(stt_engine="whisper", min_ptt_duration_s=0.3))
    tb = EngineerToolbox(state=LiveState())
    ptt = MockPttController()
    rec = MockAudioRecorder(min_duration_s=0.0)
    tts = MockTtsEngine(simulated_duration_s=0.01)
    svc = VoiceEngineerService(
        config=cfg,
        toolbox=tb,
        voice_queue=vq,
        ptt=ptt,
        recorder=rec,
        llm=MockEngineerLlm(tb),
        tts=tts,
        mock_all=True,
    )
    svc.start()
    try:
        # 1. Tap singkat 40 ms -> diabaikan tanpa suara
        ptt.simulate_hold(0.04)
        time.sleep(0.08)
        assert tts.spoken_texts == []
        assert svc.recent_interactions() == []

        # 2. Tahan >= 320 ms -> diproses normal
        ptt.simulate_hold(0.33)
        deadline = time.perf_counter() + 1.5
        while not tts.spoken_texts and time.perf_counter() < deadline:
            time.sleep(0.01)
        assert len(tts.spoken_texts) == 1
        assert len(svc.recent_interactions()) == 1
    finally:
        svc.stop()
