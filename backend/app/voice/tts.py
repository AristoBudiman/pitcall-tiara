"""Mesin Text-to-Speech (Edge TTS utama + Piper lokal cadangan + cache disk + mode mock)."""

from __future__ import annotations

import asyncio
import atexit
import contextlib
import hashlib
import io
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import wave
from abc import ABC, abstractmethod
from array import array
from pathlib import Path
from typing import Any, Callable

from app.config import REPO_ROOT, VoiceConfig, resolve_repo_path
from app.sertifikat import pakai_sertifikat_windows

logger = logging.getLogger(__name__)

# Frasa tetap yang sering diulang — disimpan di voices/cache/ agar instan & bisa diputar offline.
CACHEABLE_PHRASES: tuple[str, ...] = (
    "Radio bermasalah",
    "Ulangi pesan, suara tidak jelas.",
    "Box box",
    "Box lap ini.",
    "Red Flag! Balapan dihentikan, masuk pit lane.",
    "Warning track limit diterima, jaga garis trek.",
    "Full Safety Car keluar, jaga delta positif.",
    "VSC aktif, patuhi delta di setir.",
    "Safety Car masuk, siap restart.",
    "Yellow flag di sektor depan, dilarang overtake.",
    "Blue flag, beri jalan mobil di belakang.",
    "Mesin rusak serius, segera menepi.",
    "DRS fault terdeteksi, DRS tidak tersedia.",
    "ERS fault terdeteksi, cek mode baterai.",
    "Fuel kritis! Lakukan lift and coast.",
    "Mobil di belakang dalam jarak DRS, jaga pertahanan.",
    "Masuk jarak DRS mobil depan, siap overtake.",
)


def _normalize_phrase_key(text: str) -> str:
    return " ".join(text.strip().lower().split()).rstrip(".!,?")


_NORMALIZED_CACHEABLE_PHRASES: frozenset[str] = frozenset(
    _normalize_phrase_key(p) for p in CACHEABLE_PHRASES
)


def is_cacheable_phrase(text: str) -> bool:
    """Periksa apakah frasa termasuk frasa tetap yang layak di-cache ke disk."""
    norm = _normalize_phrase_key(text)
    return bool(norm) and norm in _NORMALIZED_CACHEABLE_PHRASES


def make_silent_wav(duration_ms: int = 40, sample_rate: int = 22050) -> bytes:
    """Bangun buffer WAV PCM 16-bit mono hening (atau nada sangat pelan) yang valid."""
    n_frames = max(1, int(sample_rate * max(1, duration_ms) / 1000))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * n_frames)
    return buf.getvalue()


def pcm_int16_to_wav_bytes(
    pcm_bytes: bytes,
    *,
    sample_rate: int = 24000,
    channels: int = 1,
) -> bytes:
    """Bungkus buffer PCM int16 menjadi bytes WAV standar."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(max(1, int(channels)))
        wf.setsampwidth(2)
        wf.setframerate(max(8000, int(sample_rate)))
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def scale_wav_volume(wav_bytes: bytes, volume: float) -> bytes:
    """Skalakan amplitudo WAV PCM 16-bit dengan faktor 0.0..1.0."""
    vol = max(0.0, min(1.0, float(volume)))
    if abs(vol - 1.0) < 1e-4:
        return wav_bytes

    with wave.open(io.BytesIO(wav_bytes), "rb") as src:
        params = src.getparams()
        raw = src.readframes(params.nframes)

    if params.sampwidth != 2:
        return wav_bytes

    samples = array("h")
    samples.frombytes(raw)
    if vol <= 0.0:
        scaled = array("h", [0] * len(samples))
    else:
        scaled = array(
            "h",
            (max(-32768, min(32767, int(round(s * vol)))) for s in samples),
        )

    out = io.BytesIO()
    with wave.open(out, "wb") as dst:
        dst.setparams(params)
        dst.writeframes(scaled.tobytes())
    return out.getvalue()


def wav_duration_seconds(wav_bytes: bytes) -> float:
    """Hitung durasi audio WAV dalam detik."""
    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        rate = wf.getframerate()
        if rate <= 0:
            return 0.0
        return wf.getnframes() / float(rate)


def wav_bytes_to_float32(wav_bytes: bytes) -> tuple[object, int]:
    """Decode WAV PCM 16-bit menjadi (numpy.ndarray float32 [-1..1], sample_rate)."""
    import numpy as np

    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        sample_rate = wf.getframerate()
        raw = wf.readframes(wf.getnframes())

    if sampwidth != 2:
        raise ValueError(f"Format WAV harus PCM 16-bit (sampwidth=2), didapat {sampwidth}")

    pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if channels > 1:
        pcm = pcm.reshape(-1, channels)
    return pcm, sample_rate


def _call_speak(
    engine: BaseTtsEngine,
    text: str,
    *,
    volume: float,
    on_audio_start: Callable[[], None] | None = None,
) -> float:
    """Panggil engine.speak dengan dukungan opsional callback on_audio_start."""
    if on_audio_start is None:
        return engine.speak(text, volume=volume)
    try:
        return engine.speak(text, volume=volume, on_audio_start=on_audio_start)
    except TypeError:
        on_audio_start()
        return engine.speak(text, volume=volume)


def _play_wav_bytes(
    wav_bytes: bytes,
    *,
    volume: float,
    stop_event: threading.Event,
    on_audio_start: Callable[[], None] | None = None,
) -> float:
    """Putar buffer WAV via sounddevice dengan dukungan volume & interupsi stop_event."""
    t0 = time.perf_counter()
    scaled_wav = scale_wav_volume(wav_bytes, volume)
    duration_s = max(0.05, wav_duration_seconds(scaled_wav))

    try:
        import sounddevice as sd
    except ImportError:
        logger.warning("sounddevice tidak tersedia; menunggu durasi WAV saja.")
        if on_audio_start is not None:
            on_audio_start()
        stop_event.wait(timeout=duration_s)
        return time.perf_counter() - t0

    pcm, sample_rate = wav_bytes_to_float32(scaled_wav)
    sd.play(pcm, samplerate=sample_rate, blocking=False)
    if on_audio_start is not None:
        on_audio_start()

    deadline = time.perf_counter() + duration_s + 0.25
    while time.perf_counter() < deadline:
        if stop_event.wait(timeout=0.02):
            sd.stop()
            break
        try:
            stream = sd.get_stream()
            if stream is None or not stream.active:
                break
        except Exception:
            break
    else:
        sd.stop()
    return time.perf_counter() - t0


def _audio_frame_to_int16(frame: Any) -> Any:
    """Konversi av.AudioFrame menjadi numpy.ndarray int16 (1D mono atau 2D (samples, channels))."""
    import numpy as np

    arr = frame.to_ndarray()
    if frame.format.is_planar and arr.ndim == 2:
        arr = arr.T
    if arr.ndim == 2 and arr.shape[1] == 1:
        arr = arr[:, 0]

    if arr.dtype != np.int16:
        if np.issubdtype(arr.dtype, np.floating):
            arr = np.clip(arr * 32767.0, -32768.0, 32767.0).astype(np.int16)
        else:
            arr = arr.astype(np.int16)
    return np.ascontiguousarray(arr)


def decode_mp3_bytes_to_wav(mp3_bytes: bytes) -> bytes:
    """Decode bytes MP3 penuh menjadi WAV PCM 16-bit menggunakan PyAV."""
    import av
    import numpy as np

    if not mp3_bytes:
        return make_silent_wav(20)

    codec = av.CodecContext.create("mp3", "r")
    chunks: list[Any] = []
    sample_rate = 24000
    channels = 1

    for pkt in codec.parse(mp3_bytes):
        for frame in codec.decode(pkt):
            sample_rate = int(frame.sample_rate or 24000)
            arr = _audio_frame_to_int16(frame)
            channels = 1 if arr.ndim == 1 else int(arr.shape[1])
            chunks.append(arr)
    for pkt in codec.parse(b""):
        for frame in codec.decode(pkt):
            sample_rate = int(frame.sample_rate or sample_rate)
            arr = _audio_frame_to_int16(frame)
            chunks.append(arr)
    for frame in codec.decode(None):
        sample_rate = int(frame.sample_rate or sample_rate)
        arr = _audio_frame_to_int16(frame)
        chunks.append(arr)

    if not chunks:
        return make_silent_wav(20, sample_rate=sample_rate)

    merged = np.concatenate(chunks, axis=0)
    return pcm_int16_to_wav_bytes(
        merged.tobytes(),
        sample_rate=sample_rate,
        channels=channels,
    )


class BaseTtsEngine(ABC):
    """Kontrak dasar mesin TTS."""

    is_mock: bool = False
    is_warmed_up: bool = False
    engine_name: str = "base"

    @property
    def active_engine_name(self) -> str:
        return self.engine_name

    @property
    def last_engine_used(self) -> str:
        return self.engine_name

    def tts_status(self) -> dict[str, Any]:
        return {
            "engine": self.active_engine_name,
            "last_engine_used": self.last_engine_used,
            "failover_active": False,
            "failover_count": 0,
            "last_failover_reason": "",
            "fallback_engine": None,
            "cache_entries": 0,
        }

    def warmup(self) -> bool:
        """Muat & hangatkan mesin TTS saat aplikasi start agar jawaban pertama tidak lambat."""
        self.is_warmed_up = True
        return True

    def set_radio_busy(self, busy: bool, *, source: str = "radio") -> None:
        """Tandai apakah permintaan radio aktif agar proses latar (mis. warm-up) memberi jalan."""
        _ = (busy, source)

    @property
    @abstractmethod
    def is_speaking(self) -> bool:
        """Apakah audio sedang diputar saat ini."""

    @abstractmethod
    def synthesize(self, text: str) -> bytes:
        """Ubah teks menjadi bytes WAV."""

    @abstractmethod
    def speak(
        self,
        text: str,
        *,
        volume: float = 1.0,
        on_audio_start: Callable[[], None] | None = None,
    ) -> float:
        """Ucapkan teks secara sinkron (dapat diinterupsi lewat stop()). Kembalikan durasi detik."""

    @abstractmethod
    def stop(self) -> None:
        """Hentikan pemutaran audio saat ini seketika."""


class MockTtsEngine(BaseTtsEngine):
    """TTS mock tanpa perangkat audio untuk tes otomatis dan mode tanpa speaker."""

    is_mock: bool = True
    engine_name: str = "mock"

    def __init__(self, *, simulated_duration_s: float = 0.0) -> None:
        self.simulated_duration_s = max(0.0, float(simulated_duration_s))
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._speaking = False
        self._current_text: str | None = None
        self.spoken_texts: list[str] = []
        self.interrupted_texts: list[str] = []
        self.speak_events: list[dict[str, object]] = []

    @property
    def is_speaking(self) -> bool:
        with self._lock:
            return self._speaking

    def synthesize(self, text: str) -> bytes:
        # Durasi proporsional ringkas untuk validasi WAV tanpa beban memori besar
        dur_ms = max(20, min(200, len(text.strip()) * 4))
        return make_silent_wav(duration_ms=dur_ms)

    def speak(
        self,
        text: str,
        *,
        volume: float = 1.0,
        on_audio_start: Callable[[], None] | None = None,
    ) -> float:
        t0 = time.perf_counter()
        self._stop_event.clear()
        with self._lock:
            self._speaking = True
            self._current_text = text

        if on_audio_start is not None:
            on_audio_start()

        interrupted = False
        try:
            if self.simulated_duration_s > 0.0:
                interrupted = self._stop_event.wait(timeout=self.simulated_duration_s)
            else:
                interrupted = self._stop_event.is_set()
        finally:
            with self._lock:
                self._speaking = False
                self._current_text = None
                if interrupted:
                    self.interrupted_texts.append(text)
                else:
                    self.spoken_texts.append(text)
                self.speak_events.append(
                    {
                        "text": text,
                        "volume": max(0.0, min(1.0, float(volume))),
                        "interrupted": interrupted,
                    }
                )
        return time.perf_counter() - t0

    def stop(self) -> None:
        self._stop_event.set()


class PiperTtsEngine(BaseTtsEngine):
    """TTS lokal menggunakan binary Piper (.onnx) dan pemutaran audio via sounddevice."""

    is_mock: bool = False
    engine_name: str = "piper"

    def __init__(
        self,
        model_path: str | Path,
        *,
        executable: str = "piper",
    ) -> None:
        self.model_path = Path(model_path)
        self.executable = executable
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._speaking = False

    def warmup(self) -> bool:
        """Hangatkan Piper & cache file model .onnx saat startup tanpa memutar audio."""
        t0 = time.perf_counter()
        try:
            self.synthesize("ok")
            self.is_warmed_up = True
            logger.info(
                "Suara Piper '%s' siap (warm-up %.2fs).",
                self.model_path.name,
                time.perf_counter() - t0,
            )
            return True
        except Exception as exc:
            logger.warning("Warm-up Piper '%s' gagal: %s", self.model_path, exc)
            return False

    @property
    def is_speaking(self) -> bool:
        with self._lock:
            return self._speaking

    def synthesize(self, text: str) -> bytes:
        cleaned = text.strip()
        if not cleaned:
            return make_silent_wav(20)

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp_path = Path(tmp.name)

        try:
            cmd = [
                self.executable,
                "--model",
                str(self.model_path),
                "--output_file",
                str(tmp_path),
            ]
            proc = subprocess.run(
                cmd,
                input=cleaned.encode("utf-8"),
                capture_output=True,
                timeout=15.0,
                check=False,
            )
            if proc.returncode != 0 or not tmp_path.exists():
                err = proc.stderr.decode("utf-8", errors="ignore").strip()
                raise RuntimeError(f"Piper gagal (exit={proc.returncode}): {err}")
            return tmp_path.read_bytes()
        finally:
            if tmp_path.exists():
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

    def speak(
        self,
        text: str,
        *,
        volume: float = 1.0,
        on_audio_start: Callable[[], None] | None = None,
    ) -> float:
        self._stop_event.clear()
        wav_bytes = self.synthesize(text)

        with self._lock:
            self._speaking = True
        try:
            return _play_wav_bytes(
                wav_bytes,
                volume=volume,
                stop_event=self._stop_event,
                on_audio_start=on_audio_start,
            )
        finally:
            with self._lock:
                self._speaking = False

    def stop(self) -> None:
        self._stop_event.set()
        try:
            import sounddevice as sd

            sd.stop()
        except Exception:
            pass


class _WarmupYielded(Exception):
    """Sinyal internal bahwa warm-up mengalah karena permintaan radio masuk."""


class _PermanentAsyncioRunner:
    """Satu event loop asyncio permanen di thread khusus TTS untuk mencegah kebocoran aiohttp/SSL."""

    def __init__(self, name: str = "edge-tts-loop") -> None:
        self._name = name
        self._lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()

    def ensure_loop(self) -> asyncio.AbstractEventLoop:
        with self._lock:
            if (
                self._loop is not None
                and not self._loop.is_closed()
                and self._thread is not None
                and self._thread.is_alive()
            ):
                return self._loop

            self._ready.clear()
            loop_holder: dict[str, asyncio.AbstractEventLoop] = {}

            def _entry() -> None:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                loop_holder["loop"] = loop
                self._ready.set()
                try:
                    loop.run_forever()
                finally:
                    with contextlib.suppress(Exception):
                        pending = [t for t in asyncio.all_tasks(loop) if not t.done()]
                        for task in pending:
                            task.cancel()
                        if pending:
                            loop.run_until_complete(
                                asyncio.gather(*pending, return_exceptions=True)
                            )
                        loop.run_until_complete(loop.shutdown_asyncgens())
                        loop.run_until_complete(loop.shutdown_default_executor())
                    loop.close()

            th = threading.Thread(target=_entry, name=self._name, daemon=True)
            th.start()
            self._ready.wait(timeout=5.0)
            self._loop = loop_holder["loop"]
            self._thread = th
            return self._loop

    @property
    def loop(self) -> asyncio.AbstractEventLoop | None:
        return self._loop

    @property
    def thread(self) -> threading.Thread | None:
        return self._thread

    def run(self, coro: Any) -> Any:
        loop = self.ensure_loop()
        if threading.current_thread() is self._thread:
            raise RuntimeError("_PermanentAsyncioRunner.run tidak boleh dipanggil dari dalam loop sendiri")
        fut = asyncio.run_coroutine_threadsafe(coro, loop)
        return fut.result()

    def shutdown(self, *, drain_s: float = 0.05) -> None:
        with self._lock:
            loop = self._loop
            th = self._thread
            self._loop = None
            self._thread = None
        if loop is None or loop.is_closed():
            return
        if drain_s > 0.0 and th is not None and th.is_alive():
            with contextlib.suppress(Exception):
                asyncio.run_coroutine_threadsafe(asyncio.sleep(drain_s), loop).result(timeout=1.0)
        loop.call_soon_threadsafe(loop.stop)
        if th is not None and th.is_alive():
            th.join(timeout=2.0)


_SHARED_TTS_LOOP = _PermanentAsyncioRunner("edge-tts-loop")
atexit.register(_SHARED_TTS_LOOP.shutdown)


async def _safe_aclose_aiter(aiter: Any) -> None:
    """Tutup async generator comm.stream() secara rapi agar aiohttp.ClientSession selalu tertutup."""
    aclose = getattr(aiter, "aclose", None)
    if callable(aclose):
        try:
            await asyncio.wait_for(asyncio.shield(aclose()), timeout=2.0)
        except BaseException:
            pass
    # Beri kesempatan callback SSL/connector aiohttp selesai di loop yang masih hidup
    await asyncio.sleep(0)


class EdgeTtsEngine(BaseTtsEngine):
    """TTS streaming via edge-tts (suara neural Microsoft) dengan cache disk & failover Piper."""

    is_mock: bool = False
    engine_name: str = "edge"

    def __init__(
        self,
        *,
        voice: str = "id-ID-ArdiNeural",
        rate: str = "+15%",
        timeout_s: float = 3.0,
        retry_timeout_s: float = 1.5,
        fallback_engine: BaseTtsEngine | None = None,
        cache_dir: str | Path | None = None,
        cache_all: bool = False,
        communicate_factory: Callable[[str, str, str], Any] | None = None,
    ) -> None:
        self.voice = voice.strip() or "id-ID-ArdiNeural"
        self.rate = rate.strip() or "+15%"
        self.timeout_s = max(0.2, float(timeout_s))
        self.retry_timeout_s = max(0.1, float(retry_timeout_s))
        self.fallback_engine = fallback_engine
        self.cache_dir = Path(cache_dir) if cache_dir is not None else None
        self.cache_all = cache_all
        self._communicate_factory = communicate_factory

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._speaking = False
        self._active_stream: Any = None
        self._active_async_task: asyncio.Task[Any] | None = None

        self._radio_sources: set[str] = set()
        self._radio_active = threading.Event()
        self._radio_idle = threading.Event()
        self._radio_idle.set()
        self._warmup_local = threading.local()

        self._last_engine_used: str = "edge"
        self._failover_active: bool = False
        self._failover_count: int = 0
        self._last_failover_reason: str = ""
        # Statistik kegagalan & retry per sesi (Bug 34)
        self._edge_attempts: int = 0
        self._edge_successes: int = 0
        self._edge_retries: int = 0
        self._edge_retry_successes: int = 0
        self._edge_failures: int = 0

    def set_radio_busy(self, busy: bool, *, source: str = "radio") -> None:
        """Jeda warm-up cache jaringan selama permintaan radio (PTT/engineer/speak) aktif."""
        with self._lock:
            if busy:
                self._radio_sources.add(source)
                self._radio_active.set()
                self._radio_idle.clear()
            else:
                self._radio_sources.discard(source)
                if not self._radio_sources:
                    self._radio_active.clear()
                    self._radio_idle.set()

    def _wait_for_radio_idle(self, max_wait_s: float = 30.0) -> None:
        """Tunggu hingga permintaan radio selesai sebelum warm-up memakai jaringan."""
        if not self._radio_active.is_set():
            return
        logger.debug("Warm-up EdgeTTS dijeda sementara karena permintaan radio aktif.")
        self._radio_idle.wait(timeout=max_wait_s)

    @property
    def active_engine_name(self) -> str:
        if self._failover_active and self.fallback_engine is not None:
            return self.fallback_engine.active_engine_name
        return "edge"

    @property
    def last_engine_used(self) -> str:
        with self._lock:
            return self._last_engine_used

    def _cache_count(self) -> int:
        if self.cache_dir is None or not self.cache_dir.is_dir():
            return 0
        return sum(1 for _ in self.cache_dir.glob("*.wav"))

    def session_stats(self) -> dict[str, int]:
        """Kembalikan statistik percobaan, retry, dan failover EdgeTTS pada sesi berjalan."""
        with self._lock:
            return {
                "edge_attempts": self._edge_attempts,
                "edge_successes": self._edge_successes,
                "edge_retries": self._edge_retries,
                "edge_retry_successes": self._edge_retry_successes,
                "edge_failures": self._edge_failures,
                "failover_count": self._failover_count,
            }

    def log_session_stats(self, *, reason: str = "sesi") -> dict[str, int]:
        """Catat ringkasan statistik kegagalan & retry EdgeTTS per sesi di log."""
        stats = self.session_stats()
        if stats["edge_attempts"] > 0 or stats["failover_count"] > 0:
            logger.info(
                "[TTS] Statistik EdgeTTS (%s): percobaan=%d, sukses=%d, retry=%d (retry_sukses=%d), "
                "gagal=%d, failover_piper=%d",
                reason,
                stats["edge_attempts"],
                stats["edge_successes"],
                stats["edge_retries"],
                stats["edge_retry_successes"],
                stats["edge_failures"],
                stats["failover_count"],
            )
        return stats

    def reset_session_stats(self, *, log_before_reset: bool = True, reason: str = "ganti_sesi") -> None:
        if log_before_reset:
            self.log_session_stats(reason=reason)
        with self._lock:
            self._edge_attempts = 0
            self._edge_successes = 0
            self._edge_retries = 0
            self._edge_retry_successes = 0
            self._edge_failures = 0
            self._failover_count = 0

    def tts_status(self) -> dict[str, Any]:
        with self._lock:
            last_used = self._last_engine_used
            failover_active = self._failover_active
            failover_count = self._failover_count
            reason = self._last_failover_reason
            stats = {
                "edge_attempts": self._edge_attempts,
                "edge_successes": self._edge_successes,
                "edge_retries": self._edge_retries,
                "edge_retry_successes": self._edge_retry_successes,
                "edge_failures": self._edge_failures,
            }
        return {
            "engine": self.active_engine_name,
            "voice": self.voice,
            "rate": self.rate,
            "last_engine_used": last_used,
            "failover_active": failover_active,
            "failover_count": failover_count,
            "last_failover_reason": reason,
            "fallback_engine": self.fallback_engine.active_engine_name if self.fallback_engine else None,
            "cache_entries": self._cache_count(),
            **stats,
        }

    def warmup(self) -> bool:
        """Hangatkan edge-tts (sintesis tanpa putar + isi cache frasa tetap) & cadangan Piper."""
        t0 = time.perf_counter()
        if self.fallback_engine is not None:
            try:
                self.fallback_engine.warmup()
            except Exception as exc:
                logger.warning("Warm-up fallback Piper gagal: %s", exc)
        if self.cache_dir is not None:
            try:
                self.cache_dir.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                logger.warning("Gagal membuat folder cache TTS (%s): %s", self.cache_dir, exc)

        warmed_network = False
        cached_filled = 0
        edge_ok = True
        self._warmup_local.active = True
        try:
            for phrase in CACHEABLE_PHRASES:
                cpath = self._cache_path_for(phrase)
                if cpath is not None and cpath.is_file() and cpath.stat().st_size > 44:
                    continue
                for _attempt in range(4):
                    self._wait_for_radio_idle()
                    try:
                        self.synthesize(phrase)
                        warmed_network = True
                        cached_filled += 1
                        break
                    except _WarmupYielded:
                        # Permintaan radio masuk saat sintesis berlangsung; jeda lalu coba lagi.
                        continue
            if not warmed_network:
                # Semua frasa tetap sudah ter-cache; sintesis frasa pendek untuk hangatkan koneksi edge-tts.
                for _attempt in range(3):
                    self._wait_for_radio_idle()
                    try:
                        self.synthesize("ok")
                        warmed_network = True
                        break
                    except _WarmupYielded:
                        continue
        except Exception as exc:
            edge_ok = False
            logger.warning("Warm-up EdgeTTS gagal (mungkin offline): %s", exc)
        finally:
            self._warmup_local.active = False

        self.is_warmed_up = True
        logger.info(
            "EdgeTtsEngine siap (voice=%s, rate=%s, timeout=%.2fs, edge_ok=%s, cache_baru=%d, %.2fs).",
            self.voice,
            self.rate,
            self.timeout_s,
            edge_ok,
            cached_filled,
            time.perf_counter() - t0,
        )
        return edge_ok

    @property
    def is_speaking(self) -> bool:
        with self._lock:
            speaking_self = self._speaking
        if speaking_self:
            return True
        return self.fallback_engine.is_speaking if self.fallback_engine is not None else False

    def _cache_path_for(self, text: str) -> Path | None:
        if self.cache_dir is None:
            return None
        if not self.cache_all and not is_cacheable_phrase(text):
            return None
        norm = _normalize_phrase_key(text)
        if not norm:
            return None
        digest = hashlib.sha256(f"{self.voice}|{self.rate}|{norm}".encode("utf-8")).hexdigest()[:16]
        return self.cache_dir / f"{digest}.wav"

    def _write_cache_wav(self, cache_path: Path, wav_bytes: bytes) -> None:
        try:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = cache_path.with_suffix(".wav.tmp")
            tmp_path.write_bytes(wav_bytes)
            os.replace(tmp_path, cache_path)
        except OSError as exc:
            logger.debug("Gagal menulis cache TTS %s: %s", cache_path, exc)

    def _make_communicate(self, text: str) -> Any:
        if self._communicate_factory is not None:
            return self._communicate_factory(text, self.voice, self.rate)
        pakai_sertifikat_windows()
        import edge_tts

        conn_timeout = max(2, int(round(self.timeout_s)) + 1)
        recv_timeout = max(6, int(round(self.timeout_s * 3.0)))
        return edge_tts.Communicate(
            text,
            self.voice,
            rate=self.rate,
            connect_timeout=conn_timeout,
            receive_timeout=recv_timeout,
        )

    def synthesize(self, text: str) -> bytes:
        cleaned = text.strip()
        if not cleaned:
            return make_silent_wav(20)

        cache_path = self._cache_path_for(cleaned)
        if cache_path is not None and cache_path.is_file() and cache_path.stat().st_size > 44:
            return cache_path.read_bytes()

        in_warmup = bool(getattr(self._warmup_local, "active", False))

        async def _collect_mp3() -> bytes:
            if in_warmup and self._radio_active.is_set():
                raise _WarmupYielded()
            comm = self._make_communicate(cleaned)
            aiter = comm.stream().__aiter__()
            chunks: list[bytes] = []
            deadline = time.perf_counter() + self.timeout_s
            got_first = False
            next_task: asyncio.Task[Any] | None = None
            try:
                while True:
                    if in_warmup and self._radio_active.is_set():
                        raise _WarmupYielded()
                    wait_s = (deadline - time.perf_counter()) if not got_first else max(5.0, self.timeout_s * 3.0)
                    if not got_first and wait_s <= 0:
                        raise TimeoutError(f"EdgeTTS timeout ({self.timeout_s:.2f}s)")
                    if in_warmup:
                        if next_task is None:
                            next_task = asyncio.create_task(aiter.__anext__())
                        done, _pending = await asyncio.wait({next_task}, timeout=min(wait_s, 0.1))
                        if not done:
                            if self._radio_active.is_set():
                                raise _WarmupYielded()
                            continue
                        try:
                            msg = next_task.result()
                        except StopAsyncIteration:
                            break
                        finally:
                            next_task = None
                    else:
                        try:
                            msg = await asyncio.wait_for(aiter.__anext__(), timeout=wait_s)
                        except StopAsyncIteration:
                            break
                        except asyncio.TimeoutError as exc:
                            raise TimeoutError(f"EdgeTTS timeout ({self.timeout_s:.2f}s)") from exc
                    if msg.get("type") == "audio" and msg.get("data"):
                        got_first = True
                        chunks.append(msg["data"])
            finally:
                if next_task is not None and not next_task.done():
                    next_task.cancel()
                    with contextlib.suppress(BaseException):
                        await next_task
                await _safe_aclose_aiter(aiter)
            if not chunks:
                raise RuntimeError("EdgeTTS tidak mengirim chunk audio")
            return b"".join(chunks)

        mp3_bytes = _SHARED_TTS_LOOP.run(_collect_mp3())
        wav_bytes = decode_mp3_bytes_to_wav(mp3_bytes)
        if cache_path is not None:
            self._write_cache_wav(cache_path, wav_bytes)
        return wav_bytes

    def _stream_and_play(
        self,
        text: str,
        *,
        volume: float,
        on_audio_start: Callable[[], None] | None = None,
        timeout_override_s: float | None = None,
    ) -> tuple[float, bytes | None]:
        """Streaming MP3 dari edge-tts, decode per chunk ke PCM, dan putar langsung via sounddevice."""
        import av
        import numpy as np

        try:
            import sounddevice as sd
        except ImportError:
            sd = None  # type: ignore[assignment]

        vol = max(0.0, min(1.0, float(volume)))
        t0 = time.perf_counter()
        first_chunk_timeout = (
            self.timeout_s
            if timeout_override_s is None
            else max(0.05, float(timeout_override_s))
        )

        async def _run() -> bytes | None:
            with self._lock:
                self._active_async_task = asyncio.current_task()
            comm = self._make_communicate(text)
            aiter = comm.stream().__aiter__()
            codec = av.CodecContext.create("mp3", "r")

            first_deadline = time.perf_counter() + first_chunk_timeout
            playback_started = False
            notified_audio_start = False
            stream: Any = None
            sample_rate = 24000
            channels = 1
            pcm_int16_chunks: list[bytes] = []

            def _open_stream(sr: int, ch: int) -> Any:
                if sd is None:
                    return None
                s = sd.OutputStream(samplerate=sr, channels=ch, dtype="float32")
                s.start()
                with self._lock:
                    self._active_stream = s
                return s

            def _emit_frame(frame: Any) -> None:
                nonlocal playback_started, notified_audio_start, stream, sample_rate, channels
                arr = _audio_frame_to_int16(frame)
                if arr.size == 0:
                    return
                if not playback_started:
                    sample_rate = int(frame.sample_rate or 24000)
                    channels = 1 if arr.ndim == 1 else int(arr.shape[1])
                    stream = _open_stream(sample_rate, channels)
                    playback_started = True

                pcm_int16_chunks.append(arr.tobytes())
                if self._stop_event.is_set():
                    return
                if stream is not None:
                    f32 = (arr.astype(np.float32) / 32768.0) * vol
                    if f32.ndim == 1 and channels == 1:
                        f32 = f32.reshape(-1, 1)
                    stream.write(f32)
                    if not notified_audio_start:
                        notified_audio_start = True
                        if on_audio_start is not None:
                            on_audio_start()
                else:
                    if not notified_audio_start:
                        notified_audio_start = True
                        if on_audio_start is not None:
                            on_audio_start()
                    # Fallback bila sounddevice tidak terpasang (mis. headless)
                    dur = (arr.shape[0] / float(sample_rate))
                    self._stop_event.wait(timeout=dur)

            try:
                while not self._stop_event.is_set():
                    wait_s = (
                        (first_deadline - time.perf_counter())
                        if not playback_started
                        else max(5.0, self.timeout_s * 3.0)
                    )
                    if not playback_started and wait_s <= 0:
                        raise TimeoutError(
                            f"Chunk pertama EdgeTTS tidak datang dalam {first_chunk_timeout:.2f}s"
                        )
                    try:
                        msg = await asyncio.wait_for(aiter.__anext__(), timeout=wait_s)
                    except StopAsyncIteration:
                        break
                    except asyncio.TimeoutError as exc:
                        raise TimeoutError(
                            f"Chunk pertama EdgeTTS tidak datang dalam {first_chunk_timeout:.2f}s"
                        ) from exc

                    if self._stop_event.is_set():
                        break
                    if msg.get("type") != "audio" or not msg.get("data"):
                        continue

                    for pkt in codec.parse(msg["data"]):
                        for frame in codec.decode(pkt):
                            _emit_frame(frame)
                            if self._stop_event.is_set():
                                break
                        if self._stop_event.is_set():
                            break

                if not self._stop_event.is_set():
                    for pkt in codec.parse(b""):
                        for frame in codec.decode(pkt):
                            _emit_frame(frame)
                    for frame in codec.decode(None):
                        _emit_frame(frame)

                if not playback_started and not self._stop_event.is_set():
                    raise RuntimeError("EdgeTTS tidak mengembalikan frame audio")

                if self._stop_event.is_set() or not pcm_int16_chunks:
                    return None
                return pcm_int16_to_wav_bytes(
                    b"".join(pcm_int16_chunks),
                    sample_rate=sample_rate,
                    channels=channels,
                )
            except asyncio.CancelledError:
                if self._stop_event.is_set():
                    return None
                raise
            except Exception:
                if playback_started and self._stop_event.is_set():
                    return None
                raise
            finally:
                with self._lock:
                    self._active_async_task = None
                await _safe_aclose_aiter(aiter)
                with self._lock:
                    self._active_stream = None
                if stream is not None:
                    try:
                        if self._stop_event.is_set():
                            stream.abort()
                        else:
                            stream.stop()
                    except Exception:
                        pass
                    try:
                        stream.close()
                    except Exception:
                        pass

        wav_for_cache = _SHARED_TTS_LOOP.run(_run())
        return time.perf_counter() - t0, wav_for_cache

    def _speak_fallback(
        self,
        text: str,
        *,
        volume: float,
        reason: str,
        on_audio_start: Callable[[], None] | None = None,
    ) -> float:
        with self._lock:
            self._failover_active = True
            self._failover_count += 1
            self._last_failover_reason = reason

        if self.fallback_engine is None:
            logger.error("EdgeTTS gagal (%s) dan tidak ada mesin cadangan Piper.", reason)
            return 0.0

        fb_name = self.fallback_engine.active_engine_name
        logger.warning(
            "EdgeTTS gagal (%s); failover ke %s untuk: %s",
            reason,
            fb_name,
            text,
        )
        with self._lock:
            self._last_engine_used = fb_name
        return _call_speak(
            self.fallback_engine,
            text,
            volume=volume,
            on_audio_start=on_audio_start,
        )

    def speak(
        self,
        text: str,
        *,
        volume: float = 1.0,
        on_audio_start: Callable[[], None] | None = None,
    ) -> float:
        cleaned = text.strip()
        if not cleaned:
            return 0.0

        self._stop_event.clear()

        # 1. Cek cache disk terlebih dahulu (jalan tanpa jaringan!)
        cache_path = self._cache_path_for(cleaned)
        if cache_path is not None and cache_path.is_file() and cache_path.stat().st_size > 44:
            with self._lock:
                self._speaking = True
                self._last_engine_used = "edge-cache"
            try:
                wav_bytes = cache_path.read_bytes()
                return _play_wav_bytes(
                    wav_bytes,
                    volume=volume,
                    stop_event=self._stop_event,
                    on_audio_start=on_audio_start,
                )
            except Exception as exc:
                logger.warning("Gagal memutar cache TTS %s (%s); lanjut streaming.", cache_path, exc)
            finally:
                with self._lock:
                    self._speaking = False

        # 2. Streaming langsung dari edge-tts dengan 1x retry cepat (koneksi baru) sebelum failover Piper (Bug 34)
        self.set_radio_busy(True, source="speak")
        with self._lock:
            self._speaking = True
            self._last_engine_used = "edge"
            self._edge_attempts += 1

        audio_started = False

        def _on_start_wrapper() -> None:
            nonlocal audio_started
            audio_started = True
            if on_audio_start is not None:
                on_audio_start()

        first_try_timeout = min(self.retry_timeout_s, max(0.1, self.timeout_s * 0.5))
        try:
            try:
                elapsed, wav_for_cache = self._stream_and_play(
                    cleaned,
                    volume=volume,
                    on_audio_start=_on_start_wrapper,
                    timeout_override_s=first_try_timeout,
                )
            except BaseException as first_exc:
                if self._stop_event.is_set():
                    return 0.0
                if isinstance(first_exc, (KeyboardInterrupt, SystemExit)):
                    raise
                if audio_started:
                    raise
                # Coba ulang 1x dengan koneksi baru sebelum jatuh ke Piper
                with self._lock:
                    self._edge_retries += 1
                logger.warning(
                    "EdgeTTS percobaan 1 gagal (%s); mencoba ulang 1x dengan koneksi baru...",
                    first_exc,
                )
                elapsed, wav_for_cache = self._stream_and_play(
                    cleaned,
                    volume=volume,
                    on_audio_start=_on_start_wrapper,
                    timeout_override_s=self.timeout_s,
                )
                with self._lock:
                    self._edge_retry_successes += 1
                logger.info(
                    "EdgeTTS percobaan ulang berhasil (%.2fs) tanpa failover Piper.",
                    elapsed,
                )

            with self._lock:
                self._edge_successes += 1
                self._failover_active = False
                self._last_failover_reason = ""
                self._last_engine_used = "edge"
            if cache_path is not None and wav_for_cache is not None:
                self._write_cache_wav(cache_path, wav_for_cache)
            return elapsed
        except BaseException as exc:
            if self._stop_event.is_set():
                return 0.0
            if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                raise
            with self._lock:
                self._speaking = False
                self._edge_failures += 1
            res = self._speak_fallback(
                cleaned,
                volume=volume,
                reason=str(exc),
                on_audio_start=on_audio_start,
            )
            self.log_session_stats(reason="failover")
            return res
        finally:
            with self._lock:
                self._speaking = False
            self.set_radio_busy(False, source="speak")

    def stop(self) -> None:
        self._stop_event.set()
        with self._lock:
            stream = self._active_stream
            async_task = self._active_async_task
        loop = _SHARED_TTS_LOOP.loop
        if async_task is not None and loop is not None and not loop.is_closed():
            with contextlib.suppress(RuntimeError):
                loop.call_soon_threadsafe(async_task.cancel)
        if stream is not None:
            try:
                stream.abort()
            except Exception:
                pass
        try:
            import sounddevice as sd

            sd.stop()
        except Exception:
            pass
        if self.fallback_engine is not None:
            try:
                self.fallback_engine.stop()
            except Exception:
                pass


def _resolve_piper_executable(
    executable: str,
    *,
    root_dir: Path | None = None,
) -> str | None:
    exe_str = executable.strip() or "piper"
    exe_path = Path(exe_str)
    if exe_path.is_file():
        return str(exe_path)

    if not exe_path.is_absolute():
        rel_candidate = resolve_repo_path(exe_path, root_dir=root_dir or REPO_ROOT)
        if rel_candidate.is_file():
            return str(rel_candidate)
    else:
        # Alamat penuh dari sebelum folder repo diganti nama atau dipindah: cari program yang sama di .venv repo ini.
        moved_exe = REPO_ROOT / ".venv" / "Scripts" / exe_path.name
        if moved_exe.is_file():
            logger.warning("Piper tidak ada di '%s'; memakai %s.", exe_path, moved_exe)
            return str(moved_exe)
        exe_str = exe_path.name

    # Cari otomatis di folder Scripts/bin milik venv aktif (sys.executable)
    scripts_dir = Path(sys.executable).resolve().parent
    venv_candidates = [
        scripts_dir / exe_str,
        scripts_dir / f"{exe_str}.exe",
    ]
    if exe_str.lower() in ("piper", "piper.exe"):
        venv_candidates.extend([scripts_dir / "piper.exe", scripts_dir / "piper"])
    for cand in venv_candidates:
        if cand.is_file():
            return str(cand)

    return shutil.which(exe_str)


def _create_piper_or_mock(
    config: VoiceConfig,
    *,
    root_dir: Path | None = None,
) -> BaseTtsEngine:
    model_str = config.piper_voice.strip()
    if not model_str:
        logger.warning("voice.piper_voice kosong; memakai MockTtsEngine.")
        return MockTtsEngine()

    model_path = resolve_repo_path(model_str, root_dir=root_dir)
    if not model_path.is_file():
        # Alamat penuh dari sebelum folder repo diganti nama atau dipindah.
        moved_model = REPO_ROOT / "voices" / model_path.name
        if moved_model.is_file():
            logger.warning("Suara Piper tidak ada di '%s'; memakai %s.", model_path, moved_model)
            model_path = moved_model
    if not model_path.is_file():
        logger.warning("File model Piper tidak ditemukan (%s); memakai MockTtsEngine.", model_path)
        return MockTtsEngine()

    exe = _resolve_piper_executable(config.piper_executable, root_dir=root_dir)
    if exe is None:
        logger.warning("Executable Piper '%s' tidak ditemukan; memakai MockTtsEngine.", config.piper_executable)
        return MockTtsEngine()

    return PiperTtsEngine(model_path=model_path, executable=exe)


def create_tts_engine(
    config: VoiceConfig,
    *,
    mock: bool | None = None,
    root_dir: Path | None = None,
) -> BaseTtsEngine:
    """Buat mesin TTS utama: suara Windows, Piper lokal, EdgeTTS bila paketnya terpasang (cadangannya Piper), atau MockTtsEngine."""
    engine_kind = config.tts_engine.strip().lower()
    if mock is True or engine_kind == "mock":
        return MockTtsEngine()

    if engine_kind == "windows":
        from app.voice.tts_windows import WindowsTtsEngine

        return WindowsTtsEngine("id")

    if engine_kind == "piper":
        return _create_piper_or_mock(config, root_dir=root_dir)

    if engine_kind == "edge":
        fallback = _create_piper_or_mock(config, root_dir=root_dir)
        try:
            import av  # noqa: F401
            pakai_sertifikat_windows()
            import edge_tts  # noqa: F401
        except ImportError as exc:
            logger.warning("edge-tts atau av belum terpasang (%s); memakai cadangan %s.", exc, fallback.active_engine_name)
            return fallback

        cache_dir = resolve_repo_path("voices/cache", root_dir=root_dir or REPO_ROOT)
        return EdgeTtsEngine(
            voice=config.edge_voice,
            rate=config.edge_rate,
            timeout_s=config.edge_timeout_s,
            fallback_engine=fallback,
            cache_dir=cache_dir,
        )

    logger.warning("voice.tts_engine tidak dikenal (%r); memakai cadangan Piper/Mock.", config.tts_engine)
    return _create_piper_or_mock(config, root_dir=root_dir)


__all__ = [
    "BaseTtsEngine",
    "CACHEABLE_PHRASES",
    "EdgeTtsEngine",
    "MockTtsEngine",
    "PiperTtsEngine",
    "create_tts_engine",
    "decode_mp3_bytes_to_wav",
    "is_cacheable_phrase",
    "make_silent_wav",
    "pcm_int16_to_wav_bytes",
    "scale_wav_volume",
    "wav_bytes_to_float32",
    "wav_duration_seconds",
]
