"""Antrean suara berprioritas dengan dukungan worker TTS dan interupsi."""

from __future__ import annotations

import heapq
import logging
import threading
import time
from collections import deque
from dataclasses import asdict, dataclass, field
from enum import IntEnum
from typing import TYPE_CHECKING, Any, Callable

from app.bahasa import asal, bawa

if TYPE_CHECKING:
    from app.voice.tts import BaseTtsEngine

logger = logging.getLogger(__name__)


class VoicePriority(IntEnum):
    """Prioritas antrean suara: semakin kecil angkanya, semakin tinggi prioritasnya."""

    ENGINEER = 1
    CRITICAL = 2
    UPDATE = 3
    COACH = 4
    INFO = 5


@dataclass(slots=True)
class VoiceMessage:
    """Satu pesan suara/teks yang masuk ke antrean."""

    id: int
    priority: VoicePriority
    source: str
    text: str
    created_at: float
    metadata: dict[str, Any] = field(default_factory=dict)
    on_audio_start: Callable[[], None] | None = field(default=None, repr=False, compare=False)
    on_audio_done: Callable[[], None] | None = field(default=None, repr=False, compare=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "priority": int(self.priority),
            "priority_name": self.priority.name,
            "source": self.source,
            "text": self.text,
            "created_at": self.created_at,
            "metadata": dict(self.metadata),
            **asal(self.text),
        }


def _normalize_dedup_text(text: str) -> str:
    return " ".join(text.strip().lower().split()).rstrip(".!,?")


def _message_category_key(
    priority: VoicePriority,
    source: str,
    metadata: dict[str, Any] | None = None,
) -> str | None:
    """Kunci kategori untuk mencegah antrean ganda pesan sejenis (None untuk jawaban streaming engineer)."""
    src = source.strip().lower()
    if src == "engineer":
        return None
    meta = metadata or {}
    explicit_cat = meta.get("dedup_key")
    if explicit_cat:
        return str(explicit_cat)
    if src.startswith("auto:"):
        return src
    rule = meta.get("rule")
    if rule:
        return f"auto:{rule}"
    if src == "coach":
        corner = meta.get("corner_number")
        return f"coach:{corner}" if corner is not None else "coach"
    return f"{int(priority)}:{src}"


class VoiceQueue:
    """Antrean prioritas thread-safe dengan deduplikasi, TTL pesan basi, worker TTS, dan interupsi."""

    def __init__(
        self,
        *,
        history_maxlen: int = 100,
        volume: float = 1.0,
        dedup_window_s: float = 1.5,
        info_ttl_s: float = 10.0,
        critical_ttl_s: float = 25.0,
    ) -> None:
        self._lock = threading.RLock()
        self._cond = threading.Condition(self._lock)
        self._heap: list[tuple[int, int, VoiceMessage]] = []
        self._seq: int = 0
        self._history: deque[VoiceMessage] = deque(maxlen=history_maxlen)
        self._spoken_history: deque[VoiceMessage] = deque(maxlen=history_maxlen)
        self._volume: float = max(0.0, min(1.0, float(volume)))
        self._dedup_window_s: float = max(0.0, float(dedup_window_s))
        self._info_ttl_s: float = max(1.0, float(info_ttl_s))
        self._critical_ttl_s: float = max(1.0, float(critical_ttl_s))
        self._recent_enqueued_at: dict[tuple[str, str], tuple[float, VoiceMessage]] = {}
        self._last_interrupted_msg_id: int | None = None
        self.dedup_dropped_count: int = 0
        self.expired_dropped_count: int = 0

        self._engineer_busy_flag: bool = False
        self._currently_speaking: VoiceMessage | None = None
        self._tts: BaseTtsEngine | None = None
        self._worker_stop = threading.Event()
        self._worker_thread: threading.Thread | None = None

    @property
    def volume(self) -> float:
        with self._lock:
            return self._volume

    def set_volume(self, volume: float) -> float:
        with self._lock:
            self._volume = max(0.0, min(1.0, float(volume)))
            return self._volume

    @property
    def is_engineer_speaking(self) -> bool:
        with self._lock:
            if self._engineer_busy_flag:
                return True
            cur = self._currently_speaking
            return cur is not None and cur.priority == VoicePriority.ENGINEER

    @is_engineer_speaking.setter
    def is_engineer_speaking(self, value: bool) -> None:
        with self._lock:
            self._engineer_busy_flag = bool(value)

    def set_engineer_busy(self, busy: bool) -> None:
        """Tandai engineer sedang aktif (PTT ditekan / LLM memproses) & interupsi pesan lebih rendah."""
        with self._lock:
            self._engineer_busy_flag = bool(busy)
            if busy and self._tts is not None:
                cur = self._currently_speaking
                if cur is not None and cur.priority > VoicePriority.ENGINEER:
                    self._tts.stop()

    @property
    def is_engineer_busy(self) -> bool:
        """True sejak PTT ditekan sampai semua pertanyaan selesai dijawab."""
        with self._lock:
            return self._engineer_busy_flag

    @property
    def currently_speaking(self) -> VoiceMessage | None:
        with self._lock:
            return self._currently_speaking

    @property
    def is_update_busy(self) -> bool:
        """True jika kabar otomatis engineer (UPDATE) sedang diputar atau menunggu di antrean."""
        with self._lock:
            cur = self._currently_speaking
            if cur is not None and cur.priority == VoicePriority.UPDATE:
                return True
            return any(msg.priority == VoicePriority.UPDATE for _, _, msg in self._heap)

    @property
    def is_coach_busy(self) -> bool:
        """True jika aba-aba pelatih (COACH) sedang diputar atau menunggu di antrean."""
        with self._lock:
            cur = self._currently_speaking
            if cur is not None and cur.priority == VoicePriority.COACH:
                return True
            return any(msg.priority == VoicePriority.COACH for _, _, msg in self._heap)

    def enqueue(
        self,
        priority: VoicePriority,
        source: str,
        text: str,
        *,
        metadata: dict[str, Any] | None = None,
        on_audio_start: Callable[[], None] | None = None,
        on_audio_done: Callable[[], None] | None = None,
    ) -> VoiceMessage:
        """Masukkan pesan ke antrean prioritas dengan deduplikasi pesan identik & kategori sama."""
        cleaned = bawa(text, " ".join(text.strip().split()))
        norm_txt = _normalize_dedup_text(cleaned)
        cat_key = _message_category_key(priority, source, metadata)
        now_wall = time.time()
        now_mono = time.monotonic()
        tts_to_interrupt: BaseTtsEngine | None = None

        with self._cond:
            cur = self._currently_speaking

            # 1. Cegah duplikasi terhadap pesan yang sedang diputar saat ini
            if cur is not None:
                cur_norm = _normalize_dedup_text(cur.text)
                cur_cat = _message_category_key(cur.priority, cur.source, cur.metadata)
                if cur_norm == norm_txt and (cur.source == source or cur.priority == priority):
                    self.dedup_dropped_count += 1
                    return cur
                if (
                    cat_key is not None
                    and cur_cat == cat_key
                    and int(priority) >= int(cur.priority)
                ):
                    self.dedup_dropped_count += 1
                    return cur

            # 2. Cegah antre ganda pesan identik atau kategori yang sama di dalam heap
            for _prio, _seq, pending_msg in self._heap:
                p_norm = _normalize_dedup_text(pending_msg.text)
                if p_norm == norm_txt and (
                    pending_msg.source == source or pending_msg.priority == priority
                ):
                    self.dedup_dropped_count += 1
                    return pending_msg
                if cat_key is not None:
                    p_cat = _message_category_key(
                        pending_msg.priority,
                        pending_msg.source,
                        pending_msg.metadata,
                    )
                    if p_cat == cat_key:
                        # Perbarui teks & waktu ke nilai terbaru di tempat tanpa menambah item antrean baru
                        pending_msg.text = cleaned
                        pending_msg.created_at = now_wall
                        if metadata:
                            pending_msg.metadata = dict(metadata)
                        self.dedup_dropped_count += 1
                        return pending_msg

            # 3. Cegah burst identik beruntun dalam jendela singkat (mis. <1,5s untuk sumber non-engineer)
            dedup_pair = (source.strip().lower(), norm_txt)
            if self._dedup_window_s > 0.0 and dedup_pair[0] != "engineer":
                prev_entry = self._recent_enqueued_at.get(dedup_pair)
                if prev_entry is not None and (now_mono - prev_entry[0]) < self._dedup_window_s:
                    self.dedup_dropped_count += 1
                    return prev_entry[1]

            self._seq += 1
            msg = VoiceMessage(
                id=self._seq,
                priority=priority,
                source=source,
                text=cleaned,
                created_at=now_wall,
                metadata=dict(metadata) if metadata else {},
                on_audio_start=on_audio_start,
                on_audio_done=on_audio_done,
            )
            heapq.heappush(self._heap, (int(priority), self._seq, msg))
            self._history.append(msg)
            self._recent_enqueued_at[dedup_pair] = (now_mono, msg)
            if len(self._recent_enqueued_at) > 128:
                cutoff = now_mono - max(5.0, self._dedup_window_s * 2.0)
                self._recent_enqueued_at = {
                    k: v for k, v in self._recent_enqueued_at.items() if v[0] >= cutoff
                }

            if (
                self._tts is not None
                and cur is not None
                and int(priority) < int(cur.priority)
                and cur.priority != VoicePriority.CRITICAL  # peringatan genting diselesaikan dulu; hanya tombol bicara yang memotongnya
                and self._last_interrupted_msg_id != cur.id
            ):
                self._last_interrupted_msg_id = cur.id
                tts_to_interrupt = self._tts
            self._cond.notify_all()

        if tts_to_interrupt is not None:
            logger.info(
                "Interupsi pesan %s (%s) oleh %s (%s)",
                cur.priority.name if cur else "?",
                cur.source if cur else "?",
                priority.name,
                source,
            )
            tts_to_interrupt.stop()

        logger.info("[VOICE %s/%s] %s", priority.name, source, cleaned)
        return msg

    def pop_next(self) -> VoiceMessage | None:
        """Ambil pesan berprioritas tertinggi berikutnya, atau None jika kosong."""
        with self._lock:
            if not self._heap:
                return None
            _, _, msg = heapq.heappop(self._heap)
            return msg

    def pending_count(self) -> int:
        with self._lock:
            return len(self._heap)

    def recent(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._history)[-max(1, limit) :][::-1]
        return [m.to_dict() for m in items]

    def recent_spoken(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._spoken_history)[-max(1, limit) :][::-1]
        return [m.to_dict() for m in items]

    def clear_pending(self) -> None:
        with self._cond:
            self._heap.clear()
            self._recent_enqueued_at.clear()
            self._cond.notify_all()

    def reset_dedup(self) -> None:
        """Bersihkan cache deduplikasi waktu singkat (mis. saat sesi balapan baru dimulai)."""
        with self._cond:
            self._recent_enqueued_at.clear()

    def start_worker(self, tts: BaseTtsEngine) -> None:
        """Mulai thread pekerja latar yang memutar pesan antrean melalui mesin TTS."""
        with self._cond:
            if self._worker_thread is not None and self._worker_thread.is_alive():
                self._tts = tts
                self._cond.notify_all()
                return
            self._tts = tts
            self._worker_stop.clear()
            self._worker_thread = threading.Thread(
                target=self._worker_loop,
                name="voice-queue-worker",
                daemon=True,
            )
            self._worker_thread.start()

    def stop_worker(self, *, timeout_s: float = 2.0) -> None:
        """Hentikan worker TTS dan batalkan pemutaran aktif."""
        with self._cond:
            self._worker_stop.set()
            tts = self._tts
            thread = self._worker_thread
            self._cond.notify_all()

        if tts is not None:
            tts.stop()
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout_s)
        with self._cond:
            self._worker_thread = None
            self._currently_speaking = None

    def _is_expired_for_playback(self, msg: VoiceMessage, now_wall: float) -> bool:
        """Buang pesan auto-radio/pelatih yang sudah basi di antrean agar tidak terucap beberapa lap kemudian."""
        if msg.priority == VoicePriority.ENGINEER or msg.source.strip().lower() == "engineer":
            return False
        age_s = max(0.0, now_wall - msg.created_at)
        if msg.priority in (VoicePriority.INFO, VoicePriority.COACH, VoicePriority.UPDATE):
            return age_s > self._info_ttl_s
        if msg.priority == VoicePriority.CRITICAL and msg.source.startswith("auto:"):
            return age_s > self._critical_ttl_s
        return False

    def _worker_loop(self) -> None:
        while not self._worker_stop.is_set():
            with self._cond:
                msg: VoiceMessage | None = None
                while not self._worker_stop.is_set():
                    while not self._heap and not self._worker_stop.is_set():
                        self._cond.wait(timeout=0.2)
                    if self._worker_stop.is_set():
                        break
                    _, _, cand = heapq.heappop(self._heap)
                    if self._is_expired_for_playback(cand, time.time()):
                        self.expired_dropped_count += 1
                        logger.info(
                            "Melewati pesan basi %s (%s): %s",
                            cand.priority.name,
                            cand.source,
                            cand.text,
                        )
                        if cand.on_audio_done is not None:
                            cand.on_audio_done()
                        continue
                    msg = cand
                    break
                if self._worker_stop.is_set() or msg is None:
                    break
                self._currently_speaking = msg
                tts = self._tts
                vol = self._volume

            if tts is not None and msg.text:
                try:
                    if msg.on_audio_start is not None:
                        try:
                            tts.speak(msg.text, volume=vol, on_audio_start=msg.on_audio_start)
                        except TypeError:
                            msg.on_audio_start()
                            tts.speak(msg.text, volume=vol)
                    else:
                        tts.speak(msg.text, volume=vol)
                except Exception:
                    logger.exception("Gagal memutar TTS untuk pesan #%d", msg.id)
                finally:
                    if msg.on_audio_done is not None:
                        msg.on_audio_done()
            elif msg.on_audio_done is not None:
                msg.on_audio_done()

            with self._cond:
                self._spoken_history.append(msg)
                self._currently_speaking = None
                self._cond.notify_all()


__all__ = ["VoiceMessage", "VoicePriority", "VoiceQueue"]
