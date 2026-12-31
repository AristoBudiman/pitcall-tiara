"""Tes Fase 7.1: Piper TTS lokal, volume WAV, antrean prioritas, dan interupsi."""

from __future__ import annotations

import time
from pathlib import Path

from app.config import VoiceConfig
from app.voice.queue import VoicePriority, VoiceQueue
from app.voice.tts import (
    MockTtsEngine,
    create_tts_engine,
    make_silent_wav,
    scale_wav_volume,
    wav_duration_seconds,
)


def test_voice_queue_priority_order() -> None:
    vq = VoiceQueue()
    vq.enqueue(VoicePriority.INFO, "alerts", "Hujan 5 menit lagi.")
    vq.enqueue(VoicePriority.COACH, "coach", "T3, brake lebih awal.")
    vq.enqueue(VoicePriority.CRITICAL, "alerts", "Sayap depan rusak!")
    vq.enqueue(VoicePriority.ENGINEER, "engineer", "Box lap ini.")

    popped = []
    while True:
        msg = vq.pop_next()
        if msg is None:
            break
        popped.append((msg.priority, msg.text))

    assert popped == [
        (VoicePriority.ENGINEER, "Box lap ini."),
        (VoicePriority.CRITICAL, "Sayap depan rusak!"),
        (VoicePriority.COACH, "T3, brake lebih awal."),
        (VoicePriority.INFO, "Hujan 5 menit lagi."),
    ]


def test_voice_queue_worker_interrupts_lower_priority() -> None:
    tts = MockTtsEngine(simulated_duration_s=0.4)
    vq = VoiceQueue(volume=0.8)
    vq.start_worker(tts)
    try:
        vq.enqueue(VoicePriority.COACH, "coach", "T3, brake 20 meter lebih awal.")

        # Tunggu sampai worker mulai memutar pesan pelatih
        deadline = time.perf_counter() + 1.0
        while not tts.is_speaking and time.perf_counter() < deadline:
            time.sleep(0.01)
        assert tts.is_speaking

        t_req = time.perf_counter()
        vq.enqueue(VoicePriority.ENGINEER, "engineer", "Ban aman, push terus.")

        # Tunggu kedua pesan selesai diproses
        deadline = time.perf_counter() + 2.0
        while len(vq.recent_spoken(10)) < 2 and time.perf_counter() < deadline:
            time.sleep(0.01)

        elapsed_after_interrupt = time.perf_counter() - t_req
        assert "T3, brake 20 meter lebih awal." in tts.interrupted_texts
        assert "Ban aman, push terus." in tts.spoken_texts
        # Interupsi + speak engineer (~0.4s) jauh lebih cepat daripada menunggu penuh dua pesan (0.8s)
        assert elapsed_after_interrupt < 0.75
        assert vq.is_engineer_speaking is False
    finally:
        vq.stop_worker()


def test_wav_volume_scaling_and_tts_fallback(tmp_path: Path) -> None:
    wav = make_silent_wav(duration_ms=50, sample_rate=16000)
    assert abs(wav_duration_seconds(wav) - 0.05) < 0.01

    # Buat WAV 16-bit non-nol sederhana untuk uji skala volume
    import io
    import struct
    import wave

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(struct.pack("<4h", 10000, -10000, 20000, -20000))

    half = scale_wav_volume(buf.getvalue(), 0.5)
    with wave.open(io.BytesIO(half), "rb") as wf:
        vals = struct.unpack("<4h", wf.readframes(4))
    assert vals == (5000, -5000, 10000, -10000)

    muted = scale_wav_volume(buf.getvalue(), 0.0)
    with wave.open(io.BytesIO(muted), "rb") as wf:
        vals_muted = struct.unpack("<4h", wf.readframes(4))
    assert vals_muted == (0, 0, 0, 0)

    # Jika model Piper belum diisi/tidak ada, factory harus aman fallback ke MockTtsEngine
    engine_no_model = create_tts_engine(VoiceConfig(tts_engine="piper", piper_voice=""))
    assert isinstance(engine_no_model, MockTtsEngine)

    missing_model = tmp_path / "missing.onnx"
    engine_missing = create_tts_engine(VoiceConfig(tts_engine="piper", piper_voice=str(missing_model)))
    assert isinstance(engine_missing, MockTtsEngine)


def test_piper_resolves_venv_executable_and_relative_voice_path(tmp_path: Path, monkeypatch) -> None:
    """Reproduksi Bug 4: cari piper.exe di venv aktif & resolve path relatif terhadap root repo."""
    from app.config import REPO_ROOT
    from app.voice.tts import PiperTtsEngine

    voice_rel = "voices/id_ID-news_tts-medium.onnx"
    voice_abs = REPO_ROOT / voice_rel
    if not voice_abs.is_file():
        # Fallback buat dummy file di tmp_path sebagai root_dir bila voices belum ada
        dummy_voice = tmp_path / "voices" / "test.onnx"
        dummy_voice.parent.mkdir(parents=True, exist_ok=True)
        dummy_voice.write_bytes(b"onnx")
        root_dir = tmp_path
        voice_rel = "voices/test.onnx"
        voice_abs = dummy_voice
    else:
        root_dir = REPO_ROOT

    # Simulasikan dijalankan dari direktori lain & PATH tidak memuat .venv/Scripts
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", "")

    engine = create_tts_engine(
        VoiceConfig(tts_engine="piper", piper_voice=voice_rel, piper_executable="piper"),
        root_dir=root_dir,
    )
    assert isinstance(engine, PiperTtsEngine)
    assert engine.model_path.resolve() == voice_abs.resolve()
    assert Path(engine.executable).is_file()


def test_piper_real_audio_playback_and_interrupt_without_winsound_error(tmp_path: Path) -> None:
    """Reproduksi Bug 5: pemutaran audio sungguhan via sounddevice (tanpa RuntimeError winsound) & interupsi."""
    import threading
    from app.voice.tts import PiperTtsEngine

    class _LocalWavPiper(PiperTtsEngine):
        def __init__(self, duration_ms: int) -> None:
            super().__init__(model_path=tmp_path / "dummy.onnx", executable="piper")
            self._duration_ms = duration_ms

        def synthesize(self, text: str) -> bytes:
            return make_silent_wav(duration_ms=self._duration_ms, sample_rate=22050)

    # 1. Pemutaran pendek sungguhan ke perangkat output default (volume=0.5) tidak boleh crash RuntimeError
    short_engine = _LocalWavPiper(duration_ms=120)
    elapsed = short_engine.speak("tes radio", volume=0.5)
    assert elapsed >= 0.05
    assert short_engine.is_speaking is False

    # 2. Interupsi di tengah pemutaran harus menghentikan sounddevice jauh sebelum 1.0 detik selesai
    long_engine = _LocalWavPiper(duration_ms=1000)
    result: dict[str, float] = {}
    errors: list[BaseException] = []

    def _run() -> None:
        try:
            result["elapsed"] = long_engine.speak("pesan panjang pelatih", volume=0.4)
        except BaseException as exc:
            errors.append(exc)

    th = threading.Thread(target=_run)
    th.start()
    deadline = time.perf_counter() + 1.0
    while not long_engine.is_speaking and time.perf_counter() < deadline:
        time.sleep(0.01)
    assert long_engine.is_speaking
    time.sleep(0.08)
    long_engine.stop()
    th.join(timeout=2.0)

    assert not errors, f"Playback error: {errors!r}"
    assert "elapsed" in result
    assert result["elapsed"] < 0.6
    assert long_engine.is_speaking is False


