"""Orkestrasi layanan suara Push-to-Talk: PTT -> Audio -> STT -> LLM -> VoiceQueue -> TTS + logging latensi."""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from typing import Any

from app import bahasa
from app.bahasa import asal, isi, u
from app.config import AppConfig
from app.engineer.llm import (
    RADIO_ERROR_REPLY,
    BaseEngineerLlm,
    EngineerReply,
    MockEngineerLlm,
    create_engineer_llm,
)
from app.engineer.tools import EngineerToolbox
from app.voice.ptt import BasePttController, create_ptt_controller, list_detected_joysticks
from app.voice.queue import VoicePriority, VoiceQueue
from app.voice.stt import BaseAudioRecorder, BaseSttEngine, create_audio_recorder, create_stt_engine
from app.voice.tts import BaseTtsEngine, create_tts_engine, wav_duration_seconds

logger = logging.getLogger(__name__)


def _with_cause(answer: str, reply: EngineerReply | None) -> str:
    """Tambahkan sebabnya bila jawabannya hanya "Radio bermasalah"."""
    if answer != RADIO_ERROR_REPLY:
        return answer
    if reply is None or not reply.cause:
        return u("jawab.radio", answer)
    return u("jawab.radio", f"{answer}. {reply.cause}", sebab=isi(reply.cause))


@dataclass(slots=True, frozen=True)
class VoiceLatencyMetrics:
    """Rincian latensi satu interaksi PTT (detik) dari tombol dilepas hingga suara mulai keluar."""

    stt_s: float
    llm_s: float
    tts_start_s: float
    total_s: float
    target_s: float
    within_target: bool
    tts_engine: str = "mock"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True, frozen=True)
class VoiceInteractionResult:
    """Hasil lengkap satu interaksi Race Engineer (PTT atau teks)."""

    transcript: str
    answer: str
    tool_calls: list[dict[str, Any]]
    latency: VoiceLatencyMetrics
    message_id: int
    created_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return {
            "transcript": self.transcript,
            "answer": self.answer,
            "tool_calls": self.tool_calls,
            "latency": self.latency.to_dict(),
            "message_id": self.message_id,
            "created_at": self.created_at,
            **asal(self.answer),
        }


class VoiceEngineerService:
    """Menyatukan PTT, perekam audio, STT, LLM Race Engineer, VoiceQueue, dan TTS."""

    def __init__(
        self,
        *,
        config: AppConfig,
        toolbox: EngineerToolbox,
        voice_queue: VoiceQueue,
        ptt: BasePttController | None = None,
        recorder: BaseAudioRecorder | None = None,
        stt: BaseSttEngine | None = None,
        llm: BaseEngineerLlm | None = None,
        tts: BaseTtsEngine | None = None,
        mock_all: bool | None = None,
        start_tts_worker: bool = True,
    ) -> None:
        self.config = config
        self.toolbox = toolbox
        self.voice_queue = voice_queue
        self.voice_queue.set_volume(config.voice.volume)

        self.tts: BaseTtsEngine = tts or create_tts_engine(
            config.voice,
            mock=mock_all,
            root_dir=config.root_dir,
        )
        self.recorder: BaseAudioRecorder = recorder or create_audio_recorder(mock=bool(mock_all))
        self.stt: BaseSttEngine = stt or create_stt_engine(config.voice, mock=mock_all)
        self.llm: BaseEngineerLlm = llm or create_engineer_llm(config, toolbox, mock=mock_all)
        self.ptt: BasePttController = ptt or create_ptt_controller(config.ptt, mock=mock_all)
        self.ptt.set_callbacks(on_press=self._on_ptt_press, on_release=self._on_ptt_release)

        self._start_tts_worker = start_tts_worker
        self._lock = threading.Lock()
        self._interactions: deque[VoiceInteractionResult] = deque(maxlen=30)
        self._started = False
        self._preload_thread: threading.Thread | None = None
        self._ptt_executor: ThreadPoolExecutor | None = None
        self._bahasa_giliran: str | None = None  # hanya terisi bila dijalankan bersama PitCall
        self._giliran = 0  # pertanyaan yang sudah dilepas tetapi belum selesai dijawab

    def preload_models(self) -> None:
        """Preload & warm-up mesin suara saat aplikasi start (Whisper di-skip bila stt_engine='gemini')."""
        stt_mode = self.config.voice.stt_engine.strip().lower()
        if stt_mode == "whisper" or self.stt.is_mock:
            try:
                self.stt.warmup()
            except Exception:
                logger.warning("Warm-up STT gagal saat startup", exc_info=True)
        try:
            self.tts.warmup()
        except Exception:
            logger.warning("Warm-up TTS gagal saat startup", exc_info=True)

    def start(self) -> None:
        if self._started:
            return
        self._ptt_executor = ThreadPoolExecutor(
            max_workers=1,
            thread_name_prefix="voice-ptt-worker",
        )
        if self._start_tts_worker:
            self.voice_queue.start_worker(self.tts)
        self.ptt.start()
        if self.stt.is_mock and self.tts.is_mock:
            self.preload_models()
        else:
            self._preload_thread = threading.Thread(
                target=self.preload_models,
                name="voice-preload",
                daemon=True,
            )
            self._preload_thread.start()
        self._started = True

    def stop(self) -> None:
        if not self._started:
            return
        try:
            self.ptt.stop()
        finally:
            executor = self._ptt_executor
            self._ptt_executor = None
            if executor is not None:
                executor.shutdown(wait=False, cancel_futures=True)
            if self._start_tts_worker:
                self.voice_queue.stop_worker()
            self.tts.set_radio_busy(False, source="engineer")
            self.voice_queue.set_engineer_busy(False)
            self._giliran = 0
            self._started = False

    def _on_ptt_press(self) -> None:
        self._bahasa_giliran = bahasa.aktif()
        self.voice_queue.set_engineer_busy(True)
        self.tts.set_radio_busy(True, source="engineer")
        try:
            self.recorder.start()
        except Exception:
            logger.exception("Gagal memulai perekaman audio saat PTT ditekan")

    def _on_ptt_release(self, _hold_duration_s: float = 0.0) -> None:
        # Rekaman dan bahasanya diambil sekarang juga: pertanyaan sebelumnya mungkin masih ditunggu jawabannya.
        try:
            wav: bytes | None = self.recorder.stop()
        except Exception:
            logger.exception("Gagal menghentikan perekaman audio saat PTT dilepas")
            wav = None
        kode, self._bahasa_giliran = self._bahasa_giliran, None
        t_release = time.perf_counter()
        executor = self._ptt_executor
        if executor is not None and self._start_tts_worker:
            self._mulai_giliran()
            try:
                executor.submit(self._safe_process_ptt_release, wav, kode, t_release)
                return
            except RuntimeError:
                self._selesai_giliran()
        self._mulai_giliran()
        self._safe_process_ptt_release(wav, kode, t_release)

    def _mulai_giliran(self) -> None:
        with self._lock:
            self._giliran += 1

    def _selesai_giliran(self) -> None:
        """Radio dianggap bebas hanya bila tidak ada pertanyaan lain yang menunggu dan tombolnya tidak sedang ditahan."""
        with self._lock:
            self._giliran = max(0, self._giliran - 1)
            if self._giliran:
                return
        if not self.ptt.is_pressed:
            self.tts.set_radio_busy(False, source="engineer")
            self.voice_queue.set_engineer_busy(False)

    def _tandai_sibuk(self) -> None:
        if not self.voice_queue.is_engineer_busy:  # menandai dua kali akan memotong peringatan yang sedang diucapkan
            self.voice_queue.set_engineer_busy(True)
        self.tts.set_radio_busy(True, source="engineer")

    def _safe_process_ptt_release(self, wav: bytes | None, kode: str | None, t_release: float) -> None:
        try:
            with bahasa.giliran(kode):
                self._process_ptt_release(wav, t_release)
        except Exception:
            logger.exception("Error tak terduga pada callback rilis PTT")

    def process_ptt_release(self) -> VoiceInteractionResult:
        """Alur penuh setelah PTT dilepas, dalam bahasa yang berlaku saat tombol ditekan."""
        kode, self._bahasa_giliran = self._bahasa_giliran, None
        self._mulai_giliran()
        with bahasa.giliran(kode):
            return self._process_ptt_release(None, time.perf_counter())

    def _process_ptt_release(self, wav: bytes | None, t_release: float) -> VoiceInteractionResult:
        """Jalankan alur penuh setelah PTT dilepas: Gemini Audio 1-call (utama) atau Whisper -> LLM."""
        self._tandai_sibuk()
        try:
            wav_bytes = wav if wav is not None else self.recorder.stop()
            min_dur_s = max(0.0, float(self.config.voice.min_ptt_duration_s))
            wav_dur = wav_duration_seconds(wav_bytes)
            if min_dur_s > 0.0 and wav_dur < min_dur_s:
                logger.info(
                    "[PTT] Diabaikan tanpa suara (durasi audio %.3fs < %.2fs)",
                    wav_dur,
                    min_dur_s,
                )
                elapsed = max(0.0, time.perf_counter() - t_release)
                target_s = float(self.config.voice.latency_target_s)
                metrics = VoiceLatencyMetrics(
                    stt_s=0.0,
                    llm_s=0.0,
                    tts_start_s=0.0,
                    total_s=round(elapsed, 4),
                    target_s=target_s,
                    within_target=True,
                    tts_engine="none",
                )
                return VoiceInteractionResult(
                    transcript="",
                    answer="",
                    tool_calls=[],
                    latency=metrics,
                    message_id=0,
                )

            stt_mode = self.config.voice.stt_engine.strip().lower()
            if stt_mode == "gemini" and not self.llm.is_mock:
                return self._respond_to_audio_gemini(
                    wav_bytes=wav_bytes,
                    t_start=t_release,
                )

            stt_res = self.stt.transcribe(wav_bytes)
            stt_s = time.perf_counter() - t_release
            transcript = stt_res.text.strip()
            logger.info('[STT] "%s" (%.3fs)', transcript, stt_s)

            return self._respond_to_transcript(
                transcript=transcript,
                t_start=t_release,
                stt_s=stt_s,
            )
        except Exception as exc:
            logger.exception("Gagal memproses rilis PTT")
            elapsed = max(0.0, time.perf_counter() - t_release)
            msg = self.voice_queue.enqueue(
                VoicePriority.ENGINEER,
                "engineer",
                u("jawab.radio", RADIO_ERROR_REPLY),
                metadata={"error": str(exc)},
            )
            target_s = float(self.config.voice.latency_target_s)
            tts_engine_used = str(
                getattr(self.tts, "last_engine_used", None)
                or getattr(self.tts, "active_engine_name", None)
                or ("mock" if self.tts.is_mock else "piper")
            )
            metrics = VoiceLatencyMetrics(
                stt_s=round(elapsed, 4),
                llm_s=0.0,
                tts_start_s=0.0,
                total_s=round(elapsed, 4),
                target_s=target_s,
                within_target=elapsed <= target_s,
                tts_engine=tts_engine_used,
            )
            result = VoiceInteractionResult(
                transcript="",
                answer=u("jawab.radio", RADIO_ERROR_REPLY),
                tool_calls=[],
                latency=metrics,
                message_id=msg.id,
            )
            with self._lock:
                self._interactions.append(result)
            return result
        finally:
            self._selesai_giliran()

    def ask_text(self, question: str) -> VoiceInteractionResult:
        """Ajukan pertanyaan teks langsung ke Race Engineer (untuk uji & API) dan kirim ke VoiceQueue."""
        t_start = time.perf_counter()
        self._mulai_giliran()
        self._tandai_sibuk()
        try:
            return self._respond_to_transcript(
                transcript=question.strip(),
                t_start=t_start,
                stt_s=0.0,
            )
        finally:
            self._selesai_giliran()

    def _respond_to_audio_gemini(
        self,
        *,
        wav_bytes: bytes,
        t_start: float,
    ) -> VoiceInteractionResult:
        """Kirim audio PTT langsung ke Gemini dalam 1 panggilan; fallback ke Whisper+Mock jika offline."""
        t_llm0 = time.perf_counter()
        streamed_msgs: list[Any] = []
        first_audio_event = threading.Event()
        first_audio_at: float | None = None
        first_enqueued_at: float | None = None

        def _mark_audio_start() -> None:
            nonlocal first_audio_at
            if first_audio_at is None:
                first_audio_at = time.perf_counter()
            first_audio_event.set()

        def _mark_audio_done() -> None:
            first_audio_event.set()

        def _on_stream_sentence(sentence: str) -> None:
            nonlocal first_enqueued_at
            if not sentence.strip():
                return
            is_first = not streamed_msgs
            if is_first:
                first_enqueued_at = time.perf_counter()
            m = self.voice_queue.enqueue(
                VoicePriority.ENGINEER,
                "engineer",
                sentence,
                metadata={"question": "(audio Gemini)", "streamed": True},
                on_audio_start=_mark_audio_start if is_first else None,
                on_audio_done=_mark_audio_done if is_first else None,
            )
            streamed_msgs.append(m)

        try:
            reply = self.llm.ask_audio(wav_bytes, on_sentence=_on_stream_sentence)
        except Exception as exc:
            logger.warning("Gemini ask_audio gagal: %s", exc)
            reply = None

        if reply is not None and reply.network_error and not streamed_msgs:
            logger.warning(
                "Gemini audio offline; beralih ke cadangan Whisper lokal + Engineer offline."
            )
            t_stt0 = time.perf_counter()
            stt_res = self.stt.transcribe(wav_bytes)
            stt_s = time.perf_counter() - t_stt0
            transcript = stt_res.text.strip()
            logger.info('[STT] "%s" (%.3fs, fallback-offline)', transcript, stt_s)
            offline_llm = MockEngineerLlm(
                self.toolbox,
                max_words=self.config.engineer.max_words,
            )
            return self._respond_to_transcript(
                transcript=transcript,
                t_start=t_start,
                stt_s=stt_s,
                llm_override=offline_llm,
                cause=reply.cause,
            )

        llm_s = time.perf_counter() - t_llm0
        answer = _with_cause((reply.answer if reply is not None else "") or RADIO_ERROR_REPLY, reply)
        tool_calls = reply.tool_calls if reply is not None else []
        wav_dur = wav_duration_seconds(wav_bytes)
        heard_transcript = ""
        if reply is not None:
            if reply.transcript.strip():
                heard_transcript = reply.transcript.strip()
            elif reply.question.strip() and reply.question.strip() != "(audio Gemini)":
                heard_transcript = reply.question.strip()
        log_transcript = heard_transcript or "(tidak terdengar)"
        logger.info('[STT] "%s" (0.000s, wav=%.2fs -> llm=%.3fs)', log_transcript, wav_dur, llm_s)

        if streamed_msgs:
            if heard_transcript:
                for sm in streamed_msgs:
                    if isinstance(getattr(sm, "metadata", None), dict):
                        sm.metadata["question"] = heard_transcript
            msg = streamed_msgs[0]
        else:
            first_enqueued_at = time.perf_counter()
            msg = self.voice_queue.enqueue(
                VoicePriority.ENGINEER,
                "engineer",
                answer,
                metadata={
                    "question": heard_transcript or "(tidak terdengar)",
                    "tool_calls": [c.get("name") for c in tool_calls],
                },
                on_audio_start=_mark_audio_start,
                on_audio_done=_mark_audio_done,
            )

        if self._start_tts_worker:
            wait_timeout = max(5.0, float(self.config.voice.edge_timeout_s) + 5.0)
            first_audio_event.wait(timeout=wait_timeout)
            audio_t = first_audio_at if first_audio_at is not None else time.perf_counter()
            tts_start_s = max(0.0, audio_t - (first_enqueued_at or t_llm0))
            total_s = max(0.0, audio_t - t_start)
        else:
            now_t = time.perf_counter()
            tts_start_s = max(0.0, now_t - (first_enqueued_at or t_llm0))
            total_s = max(0.0, now_t - t_start)

        target_s = float(self.config.voice.latency_target_s)
        within = total_s <= target_s
        tts_engine_used = str(
            getattr(self.tts, "last_engine_used", None)
            or getattr(self.tts, "active_engine_name", None)
            or ("mock" if self.tts.is_mock else "piper")
        )
        metrics = VoiceLatencyMetrics(
            stt_s=0.0,
            llm_s=round(llm_s, 4),
            tts_start_s=round(tts_start_s, 4),
            total_s=round(total_s, 4),
            target_s=target_s,
            within_target=within,
            tts_engine=tts_engine_used,
        )
        log_msg = (
            "[VOICE LATENCY] stt=%.3fs llm=%.3fs tts_start=%.3fs total=%.3fs tts=%s (target=%.2fs)"
        )
        if within:
            logger.info(
                log_msg,
                metrics.stt_s,
                metrics.llm_s,
                metrics.tts_start_s,
                metrics.total_s,
                metrics.tts_engine,
                target_s,
            )
        else:
            logger.warning(
                "Latensi suara melebihi target! " + log_msg,
                metrics.stt_s,
                metrics.llm_s,
                metrics.tts_start_s,
                metrics.total_s,
                metrics.tts_engine,
                target_s,
            )
        result = VoiceInteractionResult(
            transcript=heard_transcript,
            answer=answer,
            tool_calls=tool_calls,
            latency=metrics,
            message_id=msg.id,
        )
        with self._lock:
            self._interactions.append(result)
        return result

    def _respond_to_transcript(
        self,
        *,
        transcript: str,
        t_start: float,
        stt_s: float,
        llm_override: BaseEngineerLlm | None = None,
        cause: str = "",
    ) -> VoiceInteractionResult:
        active_llm = llm_override or self.llm
        t_llm0 = time.perf_counter()
        streamed_msgs: list[Any] = []
        first_audio_event = threading.Event()
        first_audio_at: float | None = None
        first_enqueued_at: float | None = None

        def _mark_audio_start() -> None:
            nonlocal first_audio_at
            if first_audio_at is None:
                first_audio_at = time.perf_counter()
            first_audio_event.set()

        def _mark_audio_done() -> None:
            first_audio_event.set()

        def _on_stream_sentence(sentence: str) -> None:
            nonlocal first_enqueued_at
            if not sentence.strip():
                return
            is_first = not streamed_msgs
            if is_first:
                first_enqueued_at = time.perf_counter()
            m = self.voice_queue.enqueue(
                VoicePriority.ENGINEER,
                "engineer",
                sentence,
                metadata={"question": transcript, "streamed": True},
                on_audio_start=_mark_audio_start if is_first else None,
                on_audio_done=_mark_audio_done if is_first else None,
            )
            streamed_msgs.append(m)

        if not transcript:
            answer = u("jawab.tak_jelas", "Ulangi pesan, suara tidak jelas.")
            tool_calls: list[dict[str, Any]] = []
        else:
            try:
                reply = active_llm.ask(transcript, on_sentence=_on_stream_sentence)
                answer = _with_cause(reply.answer or RADIO_ERROR_REPLY, reply)
                tool_calls = reply.tool_calls
            except Exception as exc:
                logger.warning("Race Engineer gagal menjawab: %s", exc)
                answer = u("jawab.radio", RADIO_ERROR_REPLY)
                tool_calls = []
        if cause:  # jawaban offline: sebutkan dulu mengapa bukan Gemini yang menjawab
            answer = u("jawab.dengan_sebab", f"{cause} {answer}", sebab=isi(cause), jawab=isi(answer))
        llm_s = time.perf_counter() - t_llm0

        if streamed_msgs:
            msg = streamed_msgs[0]
        else:
            first_enqueued_at = time.perf_counter()
            msg = self.voice_queue.enqueue(
                VoicePriority.ENGINEER,
                "engineer",
                answer,
                metadata={"question": transcript, "tool_calls": [c.get("name") for c in tool_calls]},
                on_audio_start=_mark_audio_start,
                on_audio_done=_mark_audio_done,
            )

        if self._start_tts_worker:
            wait_timeout = max(5.0, float(self.config.voice.edge_timeout_s) + 5.0)
            first_audio_event.wait(timeout=wait_timeout)
            audio_t = first_audio_at if first_audio_at is not None else time.perf_counter()
            tts_start_s = max(0.0, audio_t - (first_enqueued_at or t_llm0))
            total_s = max(0.0, audio_t - t_start)
        else:
            now_t = time.perf_counter()
            tts_start_s = max(0.0, now_t - (first_enqueued_at or t_llm0))
            total_s = max(0.0, now_t - t_start)
        target_s = float(self.config.voice.latency_target_s)
        within = total_s <= target_s
        tts_engine_used = str(
            getattr(self.tts, "last_engine_used", None)
            or getattr(self.tts, "active_engine_name", None)
            or ("mock" if self.tts.is_mock else "piper")
        )

        metrics = VoiceLatencyMetrics(
            stt_s=round(stt_s, 4),
            llm_s=round(llm_s, 4),
            tts_start_s=round(tts_start_s, 4),
            total_s=round(total_s, 4),
            target_s=target_s,
            within_target=within,
            tts_engine=tts_engine_used,
        )

        log_msg = (
            "[VOICE LATENCY] stt=%.3fs llm=%.3fs tts_start=%.3fs total=%.3fs tts=%s (target=%.2fs)"
        )
        if within:
            logger.info(
                log_msg,
                metrics.stt_s,
                metrics.llm_s,
                metrics.tts_start_s,
                metrics.total_s,
                metrics.tts_engine,
                target_s,
            )
        else:
            logger.warning(
                "Latensi suara melebihi target! " + log_msg,
                metrics.stt_s,
                metrics.llm_s,
                metrics.tts_start_s,
                metrics.total_s,
                metrics.tts_engine,
                target_s,
            )

        result = VoiceInteractionResult(
            transcript=transcript,
            answer=answer,
            tool_calls=tool_calls,
            latency=metrics,
            message_id=msg.id,
        )
        with self._lock:
            self._interactions.append(result)
        return result

    def recent_interactions(self, limit: int = 10) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._interactions)[-max(1, limit) :][::-1]
        return [item.to_dict() for item in items]

    def device_warnings(self) -> list[dict[str, str]]:
        """Daftar peringatan perangkat/konfigurasi suara yang tidak tersedia (dashboard & pelatih tetap aktif)."""
        warnings: list[dict[str, str]] = []
        if self.recorder.is_mock:
            warnings.append(
                {
                    "component": "microphone",
                    "severity": "warning",
                    "message": (
                        "Mikrofon tidak terdeteksi atau paket sounddevice belum terpasang. "
                        "PTT audio berjalan dalam mode mock; dashboard & pelatih tetap aktif."
                    ),
                }
            )
        if (
            self.config.ptt.device.strip().lower() == "joystick"
            and self.ptt.mode != "joystick"
        ):
            warnings.append(
                {
                    "component": "wheel",
                    "severity": "warning",
                    "message": (
                        f"Setir '{self.config.ptt.joystick_name_contains}' tidak terdeteksi. "
                        f"PTT otomatis memakai fallback {self.ptt.mode} "
                        f"(tombol '{self.config.ptt.keyboard_key}')."
                    ),
                }
            )
        tts_cfg = self.config.voice.tts_engine.strip().lower()
        if tts_cfg == "piper" and self.tts.is_mock:
            warnings.append(
                {
                    "component": "piper",
                    "severity": "warning",
                    "message": (
                        "File suara Piper (.onnx) atau binary piper belum tersedia. "
                        "Suara TTS berjalan dalam mode mock (teks tetap tampil di dashboard)."
                    ),
                }
            )
        elif tts_cfg == "windows" and getattr(self.tts, "tersedia", True) is False:
            warnings.append(
                {
                    "component": "suara",
                    "severity": "warning",
                    "message": "Suara bahasa Indonesia belum ada di Windows. Radio tampil sebagai teks.",
                }
            )
        elif tts_cfg == "edge":
            piper_path = self.config.piper_voice_path()
            if piper_path is None or not piper_path.is_file():
                warnings.append(
                    {
                        "component": "piper",
                        "severity": "warning",
                        "message": (
                            "Cadangan offline Piper (.onnx) belum dikonfigurasi. "
                            "Jika internet terputus, failover TTS akan memakai mode mock."
                        ),
                    }
                )
        if (
            self.config.voice.stt_engine.strip().lower() == "whisper"
            and self.config.voice.stt_model.strip().lower() != "mock"
            and self.stt.is_mock
        ):
            warnings.append(
                {
                    "component": "whisper",
                    "severity": "warning",
                    "message": (
                        "Paket faster-whisper belum terpasang. "
                        "STT berjalan dalam mode mock."
                    ),
                }
            )
        if not self.config.gemini_api_key.strip():
            warnings.append(
                {
                    "component": "gemini_api_key",
                    "severity": "warning",
                    "message": (
                        "GEMINI_API_KEY belum diisi di .env. "
                        "Race Engineer berjalan dalam mode mock lokal; dashboard & pelatih tetap aktif."
                    ),
                }
            )
        elif self.llm.is_mock:
            warnings.append(
                {
                    "component": "gemini_sdk",
                    "severity": "warning",
                    "message": (
                        "Paket google-genai belum terpasang. "
                        "Race Engineer berjalan dalam mode mock lokal."
                    ),
                }
            )
        return warnings

    def status_snapshot(self) -> dict[str, Any]:
        with self._lock:
            last = self._interactions[-1].to_dict() if self._interactions else None
        if self.ptt.is_mock:
            detected_joysticks: list[str] = []
        elif hasattr(self.ptt, "detected_joysticks"):
            detected_joysticks = list(getattr(self.ptt, "detected_joysticks"))
        else:
            detected_joysticks = list_detected_joysticks()
        return {
            "started": self._started,
            "volume": self.voice_queue.volume,
            "ptt_mode": self.ptt.mode,
            "ptt_pressed": self.ptt.is_pressed,
            "ptt_device_name": str(getattr(self.ptt, "device_name", "") or ""),
            "detected_joysticks": detected_joysticks,
            "stt_engine": self.config.voice.stt_engine,
            "mocks": {
                "ptt": self.ptt.is_mock,
                "recorder": self.recorder.is_mock,
                "stt": self.stt.is_mock,
                "llm": self.llm.is_mock,
                "tts": self.tts.is_mock,
            },
            "preloaded": {
                "stt": bool(getattr(self.stt, "is_warmed_up", False)),
                "tts": bool(getattr(self.tts, "is_warmed_up", False)),
            },
            "tts_status": (
                self.tts.tts_status()
                if hasattr(self.tts, "tts_status")
                else {
                    "engine": "mock" if self.tts.is_mock else "piper",
                    "last_engine_used": "mock" if self.tts.is_mock else "piper",
                    "failover_active": False,
                    "failover_count": 0,
                    "last_failover_reason": "",
                    "fallback_engine": None,
                    "cache_entries": 0,
                }
            ),
            "warnings": self.device_warnings(),
            "latency_target_s": self.config.voice.latency_target_s,
            "last_interaction": last,
            "recent_interactions": self.recent_interactions(10),
            "voice_queue": self.voice_queue.recent(15),
        }


__all__ = [
    "VoiceEngineerService",
    "VoiceInteractionResult",
    "VoiceLatencyMetrics",
]
