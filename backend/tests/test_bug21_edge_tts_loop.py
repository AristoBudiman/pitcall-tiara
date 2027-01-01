"""Tes reproduksi & verifikasi Bug 21:
- Satu event loop asyncio permanen di thread khusus untuk EdgeTtsEngine
- Penutupan async generator comm.stream() & aiohttp.ClientSession saat selesai, timeout, maupun interupsi
- Nol "Unclosed client session", "Event loop is closed", maupun "Task was destroyed"
"""

from __future__ import annotations

import asyncio
import gc
import logging
import socket
import threading
import time
from pathlib import Path
from typing import Any

import aiohttp
import pytest

pytest.importorskip("edge_tts", reason="edge-tts tidak ikut terpasang; pilihan tambahan")

from app.voice.tts import EdgeTtsEngine, MockTtsEngine, _SHARED_TTS_LOOP


def _is_edge_reachable() -> bool:
    try:
        with socket.create_connection(("speech.platform.bing.com", 443), timeout=2.0):
            return True
    except OSError:
        return False


def test_edge_tts_uses_single_permanent_loop_and_closes_aiohttp_sessions(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Reproduksi kebocoran aiohttp.ClientSession saat timeout & interupsi di tengah stream."""
    caplog.set_level(logging.ERROR, logger="asyncio")

    loop_ids: list[int] = []
    created_sessions: list[aiohttp.ClientSession] = []
    mode = {"kind": "slow_timeout"}

    class _SessionBackedComm:
        def __init__(self, kind: str) -> None:
            self.kind = kind

        async def stream(self):
            running_loop = asyncio.get_running_loop()
            loop_ids.append(id(running_loop))
            async with aiohttp.ClientSession() as session:
                created_sessions.append(session)
                if self.kind == "slow_timeout":
                    await asyncio.sleep(1.5)
                    yield {"type": "audio", "data": b""}
                elif self.kind == "hang_after_meta":
                    yield {"type": "WordBoundary", "offset": 0}
                    await asyncio.sleep(2.0)

    engine = EdgeTtsEngine(
        voice="id-ID-ArdiNeural",
        rate="+15%",
        timeout_s=0.2,
        fallback_engine=MockTtsEngine(),
        cache_dir=tmp_path / "cache",
        communicate_factory=lambda _t, _v, _r: _SessionBackedComm(mode["kind"]),
    )

    # 1. Tiga kali timeout berturut-turut pada speak() dan synthesize()
    for i in range(3):
        engine.speak(f"Pesan timeout {i}", volume=0.0)
    mode["kind"] = "hang_after_meta"
    for i in range(2):
        with pytest.raises(TimeoutError):
            engine.synthesize(f"Sintesis timeout {i}")

    # 2. Interupsi stop() di tengah stream aktif
    started_ev = threading.Event()

    class _InterruptibleComm:
        async def stream(self):
            loop_ids.append(id(asyncio.get_running_loop()))
            async with aiohttp.ClientSession() as session:
                created_sessions.append(session)
                started_ev.set()
                await asyncio.sleep(2.0)
                yield {"type": "audio", "data": b""}

    engine_int = EdgeTtsEngine(
        voice="id-ID-ArdiNeural",
        rate="+15%",
        timeout_s=3.0,
        fallback_engine=MockTtsEngine(),
        cache_dir=tmp_path / "cache_int",
        communicate_factory=lambda _t, _v, _r: _InterruptibleComm(),
    )
    th = threading.Thread(target=lambda: engine_int.speak("Pesan diinterupsi", volume=0.0))
    th.start()
    assert started_ev.wait(timeout=2.0)
    engine_int.stop()
    th.join(timeout=2.0)
    assert not th.is_alive()

    # Beri 30ms di loop permanen lalu paksa GC
    time.sleep(0.03)
    gc.collect()

    # 3x speak() timeout masing-masing 1x retry koneksi baru (Bug 34) = 6 + 2 synthesize + 1 interrupt = 9
    assert len(created_sessions) == 9
    assert all(s.closed for s in created_sessions), "Masih ada aiohttp.ClientSession yang belum tertutup!"
    assert len(set(loop_ids)) == 1, f"Harus memakai 1 event loop permanen yang sama, dapat: {loop_ids}"
    assert _SHARED_TTS_LOOP.loop is not None and not _SHARED_TTS_LOOP.loop.is_closed()

    asyncio_errors = [
        rec.getMessage()
        for rec in caplog.records
        if "unclosed client session" in rec.getMessage().lower()
        or "event loop is closed" in rec.getMessage().lower()
        or "task was destroyed" in rec.getMessage().lower()
    ]
    assert asyncio_errors == [], f"Ditemukan error kebocoran asyncio: {asyncio_errors}"


def test_edge_tts_real_network_multiple_and_interrupted_without_leak(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    if not _is_edge_reachable():
        pytest.skip("Offline atau endpoint EdgeTTS tidak terjangkau")

    caplog.set_level(logging.ERROR, logger="asyncio")
    engine = EdgeTtsEngine(
        voice="id-ID-ArdiNeural",
        rate="+15%",
        timeout_s=4.0,
        fallback_engine=MockTtsEngine(),
        cache_dir=tmp_path / "cache_real",
    )

    # Dua pemanggilan jaringan berurutan memakai loop permanen yang sama
    wav1 = engine.synthesize("Gap depan satu koma dua.")
    wav2 = engine.synthesize("Push sekarang.")
    assert len(wav1) > 200 and len(wav2) > 200

    # Satu pemutaran yang langsung diinterupsi saat audio mulai keluar
    audio_started = threading.Event()
    th = threading.Thread(
        target=lambda: engine.speak(
            "Kalimat radio cukup panjang untuk diuji interupsi bersih tanpa bocor.",
            volume=0.0,
            on_audio_start=audio_started.set,
        )
    )
    th.start()
    if audio_started.wait(timeout=4.0):
        time.sleep(0.03)
        engine.stop()
    th.join(timeout=4.0)

    time.sleep(0.05)
    gc.collect()

    asyncio_errors = [
        rec.getMessage()
        for rec in caplog.records
        if "unclosed client session" in rec.getMessage().lower()
        or "event loop is closed" in rec.getMessage().lower()
        or "task was destroyed" in rec.getMessage().lower()
    ]
    assert asyncio_errors == [], f"Kebocoran jaringan EdgeTTS terdeteksi: {asyncio_errors}"
