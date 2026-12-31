"""Tes reproduksi & verifikasi Bug 34:
- Percobaan pertama EdgeTTS timeout cepat (~1,5s atau retry_timeout_s) lalu otomatis mencoba ulang 1x dengan koneksi baru.
- Jika percobaan ulang berhasil, TIDAK failover ke Piper dan statistik retry tercatat.
- Jika kedua percobaan gagal, failover ke Piper dan statistik kegagalan per sesi dicatat di log.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from app.voice.tts import EdgeTtsEngine, MockTtsEngine


class _FakeComm:
    def __init__(self, delay_s: float, mp3_bytes: bytes | None, fail_exc: Exception | None = None) -> None:
        self.delay_s = delay_s
        self.mp3_bytes = mp3_bytes
        self.fail_exc = fail_exc

    async def stream(self):
        if self.delay_s > 0:
            await asyncio.sleep(self.delay_s)
        if self.fail_exc is not None:
            raise self.fail_exc
        if self.mp3_bytes:
            yield {"type": "audio", "data": self.mp3_bytes}


def _tiny_mp3_bytes() -> bytes:
    """Buat beberapa frame MP3 mentah (tanpa header ID3) via PyAV CodecContext."""
    import av
    import numpy as np

    enc = av.CodecContext.create("mp3", "w")
    enc.sample_rate = 24000
    enc.layout = "mono"
    enc.format = "fltp"
    enc.open()
    samples = np.zeros((1, 1152), dtype=np.float32)
    chunks: list[bytes] = []
    for _ in range(4):
        frame = av.AudioFrame.from_ndarray(samples, format="fltp", layout="mono")
        frame.sample_rate = 24000
        for pkt in enc.encode(frame):
            chunks.append(bytes(pkt))
    for pkt in enc.encode(None):
        chunks.append(bytes(pkt))
    return b"".join(chunks)


def test_bug34_fast_retry_recovers_without_piper_failover() -> None:
    mp3 = _tiny_mp3_bytes()
    calls: list[int] = []

    def _factory(text: str, voice: str, rate: str) -> Any:
        calls.append(len(calls) + 1)
        if len(calls) == 1:
            # Percobaan 1 hang lebih lama dari retry_timeout_s (0.25s)
            return _FakeComm(delay_s=2.0, mp3_bytes=mp3)
        # Percobaan 2 (koneksi baru) langsung sukses cepat
        return _FakeComm(delay_s=0.02, mp3_bytes=mp3)

    fallback = MockTtsEngine()
    engine = EdgeTtsEngine(
        timeout_s=1.0,
        retry_timeout_s=0.25,
        fallback_engine=fallback,
        communicate_factory=_factory,
    )

    t0 = time.perf_counter()
    engine.speak("Gap ke depan 1,2 detik.")
    elapsed = time.perf_counter() - t0

    assert len(calls) == 2, f"Seharusnya mencoba ulang 1x dengan koneksi baru, aktual={len(calls)}"
    assert elapsed < 1.2, f"Retry terlalu lambat: {elapsed:.2f}s"
    assert fallback.spoken_texts == [], "Tidak boleh failover ke Piper jika retry berhasil"
    stats = engine.session_stats()
    assert stats["edge_attempts"] == 1
    assert stats["edge_successes"] == 1
    assert stats["edge_retries"] == 1
    assert stats["edge_retry_successes"] == 1
    assert stats["edge_failures"] == 0
    assert stats["failover_count"] == 0


def test_bug34_double_failure_falls_back_to_piper_and_logs_session_stats(caplog: Any) -> None:
    calls: list[int] = []

    def _factory(text: str, voice: str, rate: str) -> Any:
        calls.append(len(calls) + 1)
        return _FakeComm(delay_s=0.0, mp3_bytes=None, fail_exc=RuntimeError(f"conn_err_{len(calls)}"))

    fallback = MockTtsEngine()
    engine = EdgeTtsEngine(
        timeout_s=0.5,
        retry_timeout_s=0.2,
        fallback_engine=fallback,
        communicate_factory=_factory,
    )

    with caplog.at_level(logging.INFO, logger="app.voice.tts"):
        engine.speak("Box lap ini.")

    assert len(calls) == 2
    assert fallback.spoken_texts == ["Box lap ini."]
    stats = engine.session_stats()
    assert stats["edge_attempts"] == 1
    assert stats["edge_retries"] == 1
    assert stats["edge_retry_successes"] == 0
    assert stats["edge_failures"] == 1
    assert stats["failover_count"] == 1
    assert any("[TTS] Statistik EdgeTTS" in rec.message for rec in caplog.records)
