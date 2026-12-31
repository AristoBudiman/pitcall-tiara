"""Speech-to-Text lokal berbasis faster-whisper + perekam audio mikrofon & mode mock."""

from __future__ import annotations

import io
import logging
import re
import threading
import time
import wave
from abc import ABC, abstractmethod
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from app.config import VoiceConfig
from app.voice.tts import make_silent_wav

logger = logging.getLogger(__name__)

F1_INITIAL_PROMPT: str = (
    "Percakapan pembalap F1 25 dan race engineer berbahasa Indonesia santai "
    "(gimana, berapa, kapan, aman, nggak) campur istilah F1: "
    "box, pit window, undercut, overcut, push, lift and coast, trail braking, "
    "ERS, DRS, Safety Car, VSC, soft, medium, hard, inters, wets, "
    "ban, wear, suhu, rem, gap, rival, delta, penalti, lap, "
    "front wing, rear wing, floor, fuel, bensin, cuaca, hujan."
)

_F1_CORRECTIONS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(?:di\s*er\s*es|dr\s*s|de\s*er\s*es)\b", re.IGNORECASE), "DRS"),
    (re.compile(r"\b(?:i\s*er\s*es|e\s*er\s*es|ai\s*er\s*es)\b", re.IGNORECASE), "ERS"),
    (re.compile(r"\b(?:sefti\s*kar|safety\s*kar|septy\s*car)\b", re.IGNORECASE), "Safety Car"),
    (re.compile(r"\b(?:vi\s*es\s*si|v\s*es\s*ce)\b", re.IGNORECASE), "VSC"),
    (re.compile(r"\b(?:anderkat|under\s*cut)\b", re.IGNORECASE), "undercut"),
    (re.compile(r"\b(?:overkat|over\s*cut)\b", re.IGNORECASE), "overcut"),
    (re.compile(r"\b(?:pit\s*windo|fit\s*window|pit\s*windau)\b", re.IGNORECASE), "pit window"),
    (re.compile(r"\b(?:front\s*win|fran\s*wing)\b", re.IGNORECASE), "front wing"),
    (re.compile(r"\b(?:rear\s*win|rir\s*wing)\b", re.IGNORECASE), "rear wing"),
    (re.compile(r"\b(?:boks|bok)\b", re.IGNORECASE), "box"),
    (re.compile(r"\binter\b", re.IGNORECASE), "inters"),
    (re.compile(r"\bmed\s*yum\b", re.IGNORECASE), "medium"),
)


_HALLUCINATION_PHRASES: tuple[str, ...] = (
    "terima kasih telah menonton",
    "terima kasih sudah menonton",
    "sampai jumpa di video berikutnya",
    "jangan lupa like dan subscribe",
    "subtitle oleh",
    "amara.org",
)


def strip_stt_hallucinations(text: str) -> str:
    """Buang halusinasi khas Whisper saat noise mesin (kata berulang >=3x & frasa noise YouTube)."""
    from collections import Counter

    cleaned = " ".join(text.strip().split())
    if not cleaned:
        return ""

    low_full = cleaned.lower().strip(" .,!?-")
    for bad in _HALLUCINATION_PHRASES:
        if bad in low_full:
            return ""

    trailing_punct = cleaned[-1] if cleaned[-1] in ".!?" else ""
    raw_tokens = [tok.strip(" ,.;:!?\"'()[]") for tok in cleaned.split()]
    tokens = [tok for tok in raw_tokens if tok]
    if not tokens:
        return ""

    # Pada kalimat radio pendek (<= 12 kata), kemunculan 1 kata >= 3x (berurutan atau selang-seling,
    # mis. "kena, kena, kena", "berjalan, asal, suara, di lecil, asal, asal,",
    # atau "Sibuk tentu penalti, lap, penalti, lap, penalti.") adalah halusinasi loop noise mesin.
    counts = Counter(t.lower() for t in tokens)
    most_word, most_cnt = counts.most_common(1)[0]
    _ = most_word
    if len(tokens) <= 12 and most_cnt >= 3:
        return ""

    # Hapus run kata identik berurutan >= 3 kali pada kalimat lebih panjang; kata ganda 2x ("Box box") tetap utuh.
    kept: list[str] = []
    i = 0
    changed = False
    while i < len(tokens):
        j = i + 1
        w_low = tokens[i].lower()
        while j < len(tokens) and tokens[j].lower() == w_low:
            j += 1
        if (j - i) >= 3:
            changed = True
        else:
            kept.extend(tokens[i:j])
        i = j

    if not kept:
        return ""

    # Hapus pengulangan frasa berurutan n-gram (n = 4, 3, 2; mis. "berapa di depan berapa di depan")
    dedup_ng = list(kept)
    for n in (4, 3, 2):
        out_ng: list[str] = []
        k = 0
        while k < len(dedup_ng):
            chunk_low = [w.lower() for w in dedup_ng[k : k + n]]
            if (
                k + 2 * n <= len(dedup_ng)
                and [w.lower() for w in dedup_ng[k + n : k + 2 * n]] == chunk_low
            ):
                changed = True
                out_ng.extend(dedup_ng[k : k + n])
                k += 2 * n
                while (
                    k + n <= len(dedup_ng)
                    and [w.lower() for w in dedup_ng[k : k + n]] == chunk_low
                ):
                    k += n
            else:
                out_ng.append(dedup_ng[k])
                k += 1
        dedup_ng = out_ng

    lower_words = [w.lower() for w in dedup_ng]
    if len(lower_words) >= 5 and (len(set(lower_words)) / float(len(lower_words))) <= 0.5:
        return ""

    if not changed:
        return cleaned

    out = " ".join(dedup_ng)
    if trailing_punct and not out.endswith((".", "!", "?")):
        out += trailing_punct
    return out


def normalize_f1_transcript(text: str) -> str:
    """Bersihkan transkrip, saring halusinasi berulang, dan perbaiki salah dengar istilah F1."""
    cleaned = strip_stt_hallucinations(text)
    if not cleaned:
        return ""
    for pattern, replacement in _F1_CORRECTIONS:
        cleaned = pattern.sub(replacement, cleaned)
    return " ".join(cleaned.split())


def pcm16_to_wav_bytes(pcm_bytes: bytes, *, sample_rate: int = 16000, channels: int = 1) -> bytes:
    """Kemas data PCM 16-bit mentah menjadi buffer WAV valid."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def wav_bytes_to_16k_mono_float32(wav_bytes: bytes) -> Any:
    """Decode WAV PCM 16-bit menjadi array numpy float32 16 kHz mono [-1..1] tanpa PyAV/FFmpeg."""
    import numpy as np

    with wave.open(io.BytesIO(wav_bytes), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        sample_rate = wf.getframerate()
        raw = wf.readframes(wf.getnframes())

    if sampwidth != 2:
        raise ValueError(f"Format WAV harus PCM 16-bit (sampwidth=2), didapat {sampwidth}")

    audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if channels > 1:
        audio = audio.reshape(-1, channels).mean(axis=1).astype(np.float32)

    if sample_rate != 16000 and audio.size > 1:
        target_len = max(1, int(round(audio.size * 16000.0 / float(sample_rate))))
        src_x = np.linspace(0.0, 1.0, num=audio.size, endpoint=False)
        dst_x = np.linspace(0.0, 1.0, num=target_len, endpoint=False)
        audio = np.interp(dst_x, src_x, audio).astype(np.float32)

    return np.ascontiguousarray(audio, dtype=np.float32)


def generate_f1_cockpit_noise(
    duration_s: float,
    *,
    sample_rate: int = 16000,
    seed: int = 42,
) -> Any:
    """Bangun sinyal noise sintetis kokpit F1 (raungan harmonik mesin V6 + whine turbo + deru angin)."""
    import numpy as np

    n_samples = max(1, int(round(max(0.05, float(duration_s)) * sample_rate)))
    rng = np.random.default_rng(seed)
    t = np.arange(n_samples, dtype=np.float32) / float(sample_rate)

    # Sapuan RPM realistis saat akselerasi/tikungan (10.200 -> 12.600 RPM -> f0 ~ 510..630 Hz)
    rpm = 10200.0 + 2400.0 * (0.5 + 0.5 * np.sin(2.0 * np.pi * 0.7 * t))
    f0 = (rpm / 60.0) * 3.0
    phase = 2.0 * np.pi * np.cumsum(f0 / float(sample_rate))

    engine = (
        0.50 * np.sin(phase)
        + 0.32 * np.sin(2.0 * phase + 0.4)
        + 0.20 * np.sin(3.0 * phase + 1.1)
        + 0.12 * np.sin(0.5 * phase)
        + 0.08 * np.sin(2.0 * np.pi * 2450.0 * t)  # turbo/gearbox whine
    ).astype(np.float32)

    # Deru angin & aspal (broadband filtered noise)
    white = rng.standard_normal(n_samples).astype(np.float32)
    kernel = np.array([0.15, 0.25, 0.20, 0.25, 0.15], dtype=np.float32)
    wind = np.convolve(white, kernel, mode="same").astype(np.float32)

    combined = 0.65 * engine + 0.35 * wind
    rms = float(np.sqrt(np.mean(combined * combined)) + 1e-8)
    return (combined / rms).astype(np.float32)


def mix_f1_cockpit_noise(
    speech_wav_bytes: bytes,
    *,
    snr_db: float = 3.0,
    seed: int = 42,
) -> bytes:
    """Campur WAV ucapan 16 kHz dengan noise mesin/kokpit F1 pada rasio SNR (dB) tertentu."""
    import numpy as np

    speech = wav_bytes_to_16k_mono_float32(speech_wav_bytes)
    if speech.size == 0:
        return speech_wav_bytes

    active = speech[np.abs(speech) > 0.015]
    speech_rms = float(
        np.sqrt(np.mean(active * active))
        if active.size > 64
        else (np.sqrt(np.mean(speech * speech)) + 1e-4)
    )
    speech_rms = max(speech_rms, 0.03)

    noise_unit = generate_f1_cockpit_noise(
        speech.size / 16000.0,
        sample_rate=16000,
        seed=seed,
    )[: speech.size]
    target_noise_rms = speech_rms / float(10.0 ** (float(snr_db) / 20.0))
    mixed = np.clip(speech + noise_unit * target_noise_rms, -0.98, 0.98)
    pcm16 = (mixed * 32767.0).astype(np.int16).tobytes()
    return pcm16_to_wav_bytes(pcm16, sample_rate=16000, channels=1)


class BaseAudioRecorder(ABC):
    """Kontrak dasar perekam audio mikrofon selama PTT ditahan."""

    is_mock: bool = False

    @abstractmethod
    def start(self) -> None:
        """Mulai merekam audio."""

    @abstractmethod
    def stop(self) -> bytes:
        """Hentikan rekaman dan kembalikan bytes WAV."""


class MockAudioRecorder(BaseAudioRecorder):
    """Perekam audio mock yang menghasilkan WAV hening tanpa mikrofon fisik."""

    is_mock: bool = True

    def __init__(self, *, sample_rate: int = 16000, min_duration_s: float = 0.5) -> None:
        self.sample_rate = sample_rate
        self.min_duration_s = max(0.0, float(min_duration_s))
        self._started_at: float | None = None
        self.record_count: int = 0

    def start(self) -> None:
        self._started_at = time.perf_counter()

    def stop(self) -> bytes:
        elapsed = max(0.05, self.min_duration_s)
        if self._started_at is not None:
            raw_elapsed = max(0.01, min(2.0, time.perf_counter() - self._started_at))
            elapsed = max(self.min_duration_s, raw_elapsed)
        self._started_at = None
        self.record_count += 1
        return make_silent_wav(duration_ms=max(10, int(round(elapsed * 1000))), sample_rate=self.sample_rate)


class SoundDeviceAudioRecorder(BaseAudioRecorder):
    """Perekam mikrofon 16 kHz mono PCM16 memakai sounddevice."""

    is_mock: bool = False

    def __init__(self, *, sample_rate: int = 16000) -> None:
        self.sample_rate = sample_rate
        self._lock = threading.Lock()
        self._chunks: list[bytes] = []
        self._stream: Any = None

    def start(self) -> None:
        import sounddevice as sd  # type: ignore[import-not-found]

        with self._lock:
            self._chunks.clear()

        def _callback(indata: Any, _frames: int, _time_info: Any, _status: Any) -> None:
            with self._lock:
                self._chunks.append(bytes(indata))

        self._stream = sd.RawInputStream(
            samplerate=self.sample_rate,
            channels=1,
            dtype="int16",
            callback=_callback,
        )
        self._stream.start()

    def stop(self) -> bytes:
        stream = self._stream
        self._stream = None
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                logger.debug("Gagal menutup stream sounddevice", exc_info=True)
        with self._lock:
            pcm = b"".join(self._chunks)
            self._chunks.clear()
        if not pcm:
            return make_silent_wav(duration_ms=40, sample_rate=self.sample_rate)
        return pcm16_to_wav_bytes(pcm, sample_rate=self.sample_rate, channels=1)


@dataclass(slots=True, frozen=True)
class SttResult:
    """Hasil transkripsi STT beserta teks ternormalisasi dan latensi."""

    text: str
    raw_text: str
    language: str
    latency_s: float
    is_mock: bool


class BaseSttEngine(ABC):
    """Kontrak dasar mesin Speech-to-Text."""

    is_mock: bool = False
    is_warmed_up: bool = False

    def warmup(self) -> bool:
        """Muat & hangatkan model STT saat aplikasi start agar PTT pertama tidak lambat."""
        self.is_warmed_up = True
        return True

    @abstractmethod
    def transcribe(self, wav_bytes: bytes) -> SttResult:
        """Transkripsi buffer WAV menjadi SttResult."""


class MockSttEngine(BaseSttEngine):
    """Mesin STT mock untuk pengujian otomatis dan simulasi pertanyaan tanpa mikrofon."""

    is_mock: bool = True

    def __init__(
        self,
        transcripts: Sequence[str] | Callable[[bytes], str] | None = None,
        *,
        language: str = "id",
        simulated_latency_s: float = 0.0,
    ) -> None:
        self.language = language
        self.simulated_latency_s = max(0.0, float(simulated_latency_s))
        self._lock = threading.Lock()
        self._handler: Callable[[bytes], str] | None = (
            transcripts if callable(transcripts) else None
        )
        self._queue: deque[str] = deque(
            [] if (transcripts is None or callable(transcripts)) else list(transcripts)
        )
        self._default_text = "Gimana kondisi ban sekarang?"

    def push_transcript(self, text: str) -> None:
        with self._lock:
            self._queue.append(text)

    def transcribe(self, wav_bytes: bytes) -> SttResult:
        t0 = time.perf_counter()
        if self.simulated_latency_s > 0.0:
            time.sleep(self.simulated_latency_s)

        with self._lock:
            if self._handler is not None:
                raw = self._handler(wav_bytes)
            elif self._queue:
                raw = self._queue.popleft()
            else:
                raw = self._default_text

        normalized = normalize_f1_transcript(raw)
        return SttResult(
            text=normalized,
            raw_text=raw,
            language=self.language,
            latency_s=time.perf_counter() - t0,
            is_mock=True,
        )


class FasterWhisperStt(BaseSttEngine):
    """Mesin STT lokal faster-whisper (cadangan offline, cpu_threads dibatasi + filter halusinasi)."""

    is_mock: bool = False

    def __init__(
        self,
        *,
        model_size: str = "base",
        language: str = "id",
        device: str = "cpu",
        compute_type: str = "int8",
        cpu_threads: int = 2,
        compression_ratio_threshold: float = 1.8,
        log_prob_threshold: float = -0.8,
        no_speech_threshold: float = 0.6,
        initial_prompt: str = F1_INITIAL_PROMPT,
    ) -> None:
        self.model_size = model_size
        self.language = language
        self.device = device
        self.compute_type = compute_type
        self.cpu_threads = max(1, min(8, int(cpu_threads)))
        self.compression_ratio_threshold = float(compression_ratio_threshold)
        self.log_prob_threshold = float(log_prob_threshold)
        self.no_speech_threshold = float(no_speech_threshold)
        self.initial_prompt = initial_prompt
        self._model: Any = None
        self._lock = threading.Lock()

    def _ensure_model(self) -> Any:
        with self._lock:
            if self._model is not None:
                return self._model
            from faster_whisper import WhisperModel  # type: ignore[import-not-found]

            self._model = WhisperModel(
                self.model_size,
                device=self.device,
                compute_type=self.compute_type,
                cpu_threads=self.cpu_threads,
            )
            return self._model

    def warmup(self) -> bool:
        """Preload model faster-whisper dan jalankan inferensi encoder (vad_filter=False)."""
        t0 = time.perf_counter()
        try:
            import numpy as np

            self._ensure_model()
            # 0.5 detik audio hening dengan vad_filter=False agar benar-benar melewati encoder/decoder
            # dan langsung mendeteksi error runtime (mis. CUDA/cublas hilang) saat startup.
            silent_f32 = np.zeros(8000, dtype=np.float32)
            self.transcribe(silent_f32, vad_filter=False)
            self.is_warmed_up = True
            logger.info(
                "Model Whisper '%s' siap (device=%s, compute_type=%s, preload + warm-up %.2fs).",
                self.model_size,
                self.device,
                self.compute_type,
                time.perf_counter() - t0,
            )
            return True
        except Exception as exc:
            logger.warning(
                "Preload/warm-up Whisper '%s' (device=%s, compute_type=%s) gagal: %s",
                self.model_size,
                self.device,
                self.compute_type,
                exc,
            )
            return False

    def transcribe(self, wav_bytes: bytes | Any, *, vad_filter: bool = True) -> SttResult:
        import numpy as np

        t0 = time.perf_counter()
        model = self._ensure_model()

        if isinstance(wav_bytes, (bytes, bytearray, memoryview)):
            audio_f32 = wav_bytes_to_16k_mono_float32(bytes(wav_bytes))
        else:
            audio_f32 = np.ascontiguousarray(
                np.asarray(wav_bytes, dtype=np.float32).reshape(-1),
                dtype=np.float32,
            )

        segments, _info = model.transcribe(
            audio_f32,
            language=self.language or None,
            initial_prompt=self.initial_prompt,
            vad_filter=vad_filter,
            beam_size=1,
            without_timestamps=True,
            condition_on_previous_text=False,
            compression_ratio_threshold=self.compression_ratio_threshold,
            log_prob_threshold=self.log_prob_threshold,
            no_speech_threshold=self.no_speech_threshold,
        )
        kept_texts: list[str] = []
        for seg in segments:
            seg_txt = str(getattr(seg, "text", "") or "").strip()
            if not seg_txt:
                continue
            if vad_filter:
                comp_ratio = float(getattr(seg, "compression_ratio", 1.0) or 1.0)
                avg_lp = float(getattr(seg, "avg_logprob", 0.0) or 0.0)
                no_sp = float(getattr(seg, "no_speech_prob", 0.0) or 0.0)
                if (
                    comp_ratio > max(2.0, self.compression_ratio_threshold + 0.2)
                    or avg_lp < min(-1.1, self.log_prob_threshold - 0.3)
                    or no_sp > 0.85
                ):
                    continue
            kept_texts.append(seg_txt)
        raw = " ".join(kept_texts).strip()

        normalized = normalize_f1_transcript(raw)
        return SttResult(
            text=normalized,
            raw_text=raw,
            language=self.language,
            latency_s=time.perf_counter() - t0,
            is_mock=False,
        )


def create_audio_recorder(*, mock: bool = False, sample_rate: int = 16000) -> BaseAudioRecorder:
    """Buat perekam audio mikrofon atau fallback ke MockAudioRecorder jika perangkat tidak ada."""
    if mock:
        return MockAudioRecorder(sample_rate=sample_rate)
    try:
        import sounddevice as sd  # type: ignore[import-not-found]

        try:
            sd.query_devices(kind="input")
        except Exception as exc:
            logger.warning("Mikrofon input tidak terdeteksi (%s); memakai MockAudioRecorder.", exc)
            return MockAudioRecorder(sample_rate=sample_rate)

        return SoundDeviceAudioRecorder(sample_rate=sample_rate)
    except ImportError:
        logger.warning("Paket sounddevice belum terpasang; memakai MockAudioRecorder.")
        return MockAudioRecorder(sample_rate=sample_rate)


def create_stt_engine(config: VoiceConfig, *, mock: bool | None = None) -> BaseSttEngine:
    """Buat mesin STT faster-whisper (cadangan offline) atau fallback ke MockSttEngine bila belum terpasang."""
    if (
        mock is True
        or config.stt_engine.strip().lower() == "mock"
        or config.stt_model.strip().lower() == "mock"
    ):
        return MockSttEngine(language=config.stt_language)
    try:
        import faster_whisper  # type: ignore[import-not-found] # noqa: F401

        return FasterWhisperStt(
            model_size=config.stt_model,
            language=config.stt_language,
            device=config.stt_device,
            compute_type=config.stt_compute_type,
            cpu_threads=config.stt_cpu_threads,
        )
    except ImportError:
        logger.warning("Paket faster-whisper belum terpasang; memakai MockSttEngine.")
        return MockSttEngine(language=config.stt_language)


__all__ = [
    "F1_INITIAL_PROMPT",
    "BaseAudioRecorder",
    "BaseSttEngine",
    "FasterWhisperStt",
    "MockAudioRecorder",
    "MockSttEngine",
    "SoundDeviceAudioRecorder",
    "SttResult",
    "create_audio_recorder",
    "create_stt_engine",
    "generate_f1_cockpit_noise",
    "mix_f1_cockpit_noise",
    "normalize_f1_transcript",
    "pcm16_to_wav_bytes",
    "strip_stt_hallucinations",
    "wav_bytes_to_16k_mono_float32",
]
