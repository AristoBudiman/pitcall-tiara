"""Tes EdgeTtsEngine: streaming ArdiNeural, failover ke Piper, cache disk, dan log latensi."""

from __future__ import annotations

import asyncio
import logging
import socket
import time
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("edge_tts", reason="edge-tts tidak ikut terpasang; pilihan tambahan")

from app.config import AppConfig, VoiceConfig
from app.engineer.tools import EngineerToolbox
from app.state.live_state import LiveState
from app.voice.queue import VoiceQueue
from app.voice.service import VoiceEngineerService
from app.voice.tts import (
    EdgeTtsEngine,
    MockTtsEngine,
    PiperTtsEngine,
    create_tts_engine,
    is_cacheable_phrase,
    make_silent_wav,
)


def _is_edge_reachable() -> bool:
    try:
        with socket.create_connection(("speech.platform.bing.com", 443), timeout=2.0):
            return True
    except OSError:
        return False


def test_edge_tts_real_network_playback(tmp_path: Path) -> None:
    """Pemutaran edge-tts sungguhan (id-ID-ArdiNeural) dengan jaringan; skip otomatis jika offline."""
    if not _is_edge_reachable():
        pytest.skip("Offline atau endpoint EdgeTTS tidak terjangkau")

    fallback = MockTtsEngine()
    engine = EdgeTtsEngine(
        voice="id-ID-ArdiNeural",
        rate="+15%",
        timeout_s=4.0,
        fallback_engine=fallback,
        cache_dir=tmp_path / "cache",
    )
    elapsed = engine.speak("Box box.", volume=0.4)
    assert elapsed > 0.05
    assert engine.is_speaking is False
    status = engine.tts_status()
    assert status["engine"] == "edge"
    assert status["last_engine_used"] == "edge"
    assert status["failover_active"] is False
    assert fallback.spoken_texts == []
    # Frasa tetap "Box box." harus tersimpan di cache
    assert status["cache_entries"] == 1


def test_edge_tts_failover_on_error_and_timeout(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """Jika edge-tts error atau timeout melewati edge_timeout_s, failover instan ke Piper."""
    caplog.set_level(logging.WARNING)

    class _LocalPiper(PiperTtsEngine):
        def __init__(self) -> None:
            super().__init__(model_path=tmp_path / "dummy.onnx", executable="piper")
            self.spoken: list[str] = []

        def synthesize(self, text: str) -> bytes:
            return make_silent_wav(duration_ms=60, sample_rate=22050)

        def speak(self, text: str, *, volume: float = 1.0) -> float:
            self.spoken.append(text)
            return super().speak(text, volume=volume)

    # 1. Simulasikan error jaringan langsung
    class _FailingComm:
        async def stream(self):
            raise ConnectionError("jaringan putus")
            yield  # pragma: no cover

    piper_fb = _LocalPiper()
    engine_err = EdgeTtsEngine(
        voice="id-ID-ArdiNeural",
        rate="+15%",
        timeout_s=1.0,
        fallback_engine=piper_fb,
        cache_dir=tmp_path / "cache_err",
        communicate_factory=lambda _t, _v, _r: _FailingComm(),
    )
    engine_err.speak("Gap ke depan 1,2 detik.", volume=0.5)
    assert piper_fb.spoken == ["Gap ke depan 1,2 detik."]
    st_err = engine_err.tts_status()
    assert st_err["failover_active"] is True
    assert st_err["failover_count"] == 1
    assert st_err["last_engine_used"] == "piper"
    assert "jaringan putus" in st_err["last_failover_reason"]
    assert any("failover ke piper" in rec.message.lower() for rec in caplog.records)

    # 2. Simulasikan chunk pertama terlambat melewati edge_timeout_s
    class _SlowComm:
        async def stream(self):
            await asyncio.sleep(1.0)
            yield {"type": "audio", "data": b""}

    piper_to = _LocalPiper()
    engine_to = EdgeTtsEngine(
        voice="id-ID-ArdiNeural",
        rate="+15%",
        timeout_s=0.25,
        fallback_engine=piper_to,
        cache_dir=tmp_path / "cache_to",
        communicate_factory=lambda _t, _v, _r: _SlowComm(),
    )
    t0 = time.perf_counter()
    engine_to.speak("Ban masih oke.", volume=0.5)
    elapsed = time.perf_counter() - t0

    assert piper_to.spoken == ["Ban masih oke."]
    assert elapsed < 0.85
    st_to = engine_to.tts_status()
    assert st_to["failover_active"] is True
    assert st_to["last_engine_used"] == "piper"


def test_edge_tts_disk_cache_plays_offline_for_fixed_phrases(tmp_path: Path) -> None:
    """Frasa tetap yang sudah ter-cache di voices/cache/ diputar tanpa akses jaringan."""
    assert is_cacheable_phrase("Radio bermasalah")
    assert is_cacheable_phrase("Box box.")
    assert is_cacheable_phrase("Full Safety Car keluar, jaga delta positif.")
    assert not is_cacheable_phrase("Gap ke Verstappen 1,4 detik.")

    cache_dir = tmp_path / "voices" / "cache"
    fallback = MockTtsEngine()

    def _never_called(_t: str, _v: str, _r: str) -> Any:
        raise AssertionError("Jaringan tidak boleh dipanggil saat cache tersedia!")

    # Tulis cache valid untuk "Radio bermasalah" lalu pastikan diputar offline
    engine = EdgeTtsEngine(
        voice="id-ID-ArdiNeural",
        rate="+15%",
        timeout_s=0.5,
        fallback_engine=fallback,
        cache_dir=cache_dir,
        communicate_factory=_never_called,
    )
    cache_path = engine._cache_path_for("Radio bermasalah")
    assert cache_path is not None
    engine._write_cache_wav(cache_path, make_silent_wav(duration_ms=80, sample_rate=24000))

    elapsed = engine.speak("Radio bermasalah", volume=0.5)
    assert elapsed >= 0.04
    assert fallback.spoken_texts == []
    st = engine.tts_status()
    assert st["last_engine_used"] == "edge-cache"
    assert st["cache_entries"] == 1
    assert st["failover_active"] is False


def test_create_tts_engine_edge_default_and_latency_log(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Factory default edge membuat EdgeTtsEngine + fallback Piper, dan log latensi mencatat tts_start & mesin."""
    caplog.set_level(logging.INFO)
    cfg = AppConfig(root_dir=tmp_path)
    assert cfg.voice.tts_engine == "windows"
    cfg.voice.tts_engine = "edge"
    assert cfg.voice.edge_voice == "id-ID-ArdiNeural"
    assert cfg.voice.edge_rate == "+15%"
    assert cfg.voice.edge_timeout_s == 3.0

    engine = create_tts_engine(cfg.voice, root_dir=tmp_path)
    assert isinstance(engine, EdgeTtsEngine)
    assert engine.voice == "id-ID-ArdiNeural"
    assert engine.rate == "+15%"
    assert isinstance(engine.fallback_engine, MockTtsEngine)

    # Uji log latensi dari VoiceEngineerService mencakup tts_start dan tts=
    svc = VoiceEngineerService(
        config=cfg,
        toolbox=EngineerToolbox(state=LiveState()),
        voice_queue=VoiceQueue(),
        mock_all=True,
        start_tts_worker=False,
    )
    res = svc.ask_text("Gap ke depan berapa?")
    assert res.latency.tts_start_s >= 0.0
    assert res.latency.tts_engine == "mock"
    snap = svc.status_snapshot()
    assert "tts_status" in snap
    assert any(
        "[VOICE LATENCY]" in rec.message and "tts_start=" in rec.message and "tts=" in rec.message
        for rec in caplog.records
    )


def test_honest_tts_start_latency_measures_first_audio_frame(tmp_path: Path) -> None:
    """tts_start_s & total_s harus mengukur sampai frame audio pertama mulai diputar, bukan saat masuk antrean."""

    class _DelayedTts(MockTtsEngine):
        is_mock = False
        engine_name = "delayed-mock"

        def speak(self, text: str, *, volume: float = 1.0, on_audio_start=None) -> float:
            time.sleep(0.15)
            return super().speak(text, volume=volume, on_audio_start=on_audio_start)

    cfg = AppConfig(root_dir=tmp_path)
    vq = VoiceQueue()
    svc = VoiceEngineerService(
        config=cfg,
        toolbox=EngineerToolbox(state=LiveState()),
        voice_queue=vq,
        tts=_DelayedTts(),
        mock_all=True,
        start_tts_worker=True,
    )
    svc.start()
    try:
        res = svc.ask_text("Gimana kondisi ban?")
        assert res.latency.tts_start_s >= 0.12
        assert res.latency.total_s >= res.latency.tts_start_s
    finally:
        svc.stop()


def test_edge_tts_warmup_fills_cache_without_playing(tmp_path: Path) -> None:
    """warmup() menyintesis frasa tetap ke cache tanpa memutar audio dan tahan error offline."""
    from app.voice.tts import CACHEABLE_PHRASES

    cache_dir = tmp_path / "voices" / "cache"
    synth_calls: list[str] = []

    class _FakeEdge(EdgeTtsEngine):
        def synthesize(self, text: str) -> bytes:
            synth_calls.append(text)
            wav = make_silent_wav(duration_ms=40, sample_rate=24000)
            cpath = self._cache_path_for(text)
            if cpath is not None:
                self._write_cache_wav(cpath, wav)
            return wav

        def speak(self, text: str, *, volume: float = 1.0, on_audio_start=None) -> float:
            raise AssertionError("warmup() tidak boleh memutar audio!")

    engine = _FakeEdge(
        voice="id-ID-ArdiNeural",
        rate="+15%",
        timeout_s=3.0,
        fallback_engine=MockTtsEngine(),
        cache_dir=cache_dir,
    )
    ok = engine.warmup()
    assert ok is True
    assert engine.is_warmed_up is True
    assert len(synth_calls) == len(CACHEABLE_PHRASES)
    assert engine.tts_status()["cache_entries"] == len(CACHEABLE_PHRASES)

    # Panggil warmup() lagi saat cache penuh -> tetap sintesis frasa pendek "ok"
    synth_calls.clear()
    ok2 = engine.warmup()
    assert ok2 is True
    assert synth_calls == ["ok"]

    # Saat offline/error -> tidak crash, return False, tetap is_warmed_up=True
    class _OfflineEdge(EdgeTtsEngine):
        def synthesize(self, text: str) -> bytes:
            raise ConnectionError("offline")

    off = _OfflineEdge(cache_dir=tmp_path / "empty_cache")
    assert off.warmup() is False
    assert off.is_warmed_up is True


def test_edge_tts_warmup_pauses_and_yields_for_radio(tmp_path: Path) -> None:
    """Warm-up cache EdgeTTS wajib jeda/mengalah saat permintaan radio aktif agar tidak berebut jaringan."""
    import threading
    from app.voice.tts import CACHEABLE_PHRASES

    cache_dir = tmp_path / "voices" / "cache"
    first_started = threading.Event()
    radio_was_busy_during_synth: list[bool] = []
    synth_count = {"n": 0}

    class _SlowYieldComm:
        def __init__(self, text: str) -> None:
            self.text = text

        async def stream(self):
            first_started.set()
            # Simulasikan respons jaringan lambat pada frasa pertama agar radio sempat masuk di tengah stream
            await asyncio.sleep(0.25)
            yield {"type": "audio", "data": b"fake"}

    class _ControlledEdge(EdgeTtsEngine):
        def synthesize(self, text: str) -> bytes:
            radio_was_busy_during_synth.append(self._radio_active.is_set())
            synth_count["n"] += 1
            if synth_count["n"] == 1:
                # Lewatkan ke jalur _collect_mp3 asli agar yield di tengah stream teruji
                return super().synthesize(text)
            wav = make_silent_wav(duration_ms=30, sample_rate=24000)
            cpath = self._cache_path_for(text)
            if cpath is not None:
                self._write_cache_wav(cpath, wav)
            return wav

    engine = _ControlledEdge(
        voice="id-ID-ArdiNeural",
        rate="+15%",
        timeout_s=3.0,
        fallback_engine=MockTtsEngine(),
        cache_dir=cache_dir,
        communicate_factory=lambda t, _v, _r: _SlowYieldComm(t),
    )

    t = threading.Thread(target=engine.warmup, daemon=True)
    t.start()

    # Tunggu warm-up masuk ke frasa pertama, lalu aktifkan radio -> warm-up harus mengalah & jeda
    assert first_started.wait(timeout=2.0)
    engine.set_radio_busy(True, source="engineer")
    time.sleep(0.22)
    count_while_busy = synth_count["n"]
    # Pastikan warm-up tidak melaju ke frasa berikutnya selama radio sibuk
    time.sleep(0.15)
    assert synth_count["n"] == count_while_busy

    # Lepas radio -> warm-up lanjut dan menyelesaikan seluruh cache
    engine.set_radio_busy(False, source="engineer")
    t.join(timeout=5.0)
    assert not t.is_alive()
    assert engine.is_warmed_up is True
    assert engine.tts_status()["cache_entries"] == len(CACHEABLE_PHRASES)
    # Tidak boleh ada sintesis baru yang dimulai saat radio aktif
    assert not any(radio_was_busy_during_synth)

