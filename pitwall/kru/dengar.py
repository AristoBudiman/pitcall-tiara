"""Pengenalan ucapan mengikuti bahasa kru, tetap mengerti istilah balap campuran. Modelnya Whisper yang sudah dipasang aplikasi telemetri."""
from __future__ import annotations

import re
import threading
from pathlib import Path

from app.bahasa import aktif
from app.voice.stt import BaseSttEngine, FasterWhisperStt, MockSttEngine, SttResult

AWALAN = {"en": ("F1 25 driver talking to the race engineer over team radio in English: what's the gap ahead, how are the tyres, box this lap, when do we pit, pit window, undercut, overcut, push, lift and coast, "
                 "ERS, DRS, Safety Car, VSC, softs, mediums, hards, inters, wets, tyre wear, brake temps, front wing, floor, fuel, rain, penalty, track limits, teammate, say again.")}
HAMPA = {"en": ("thanks for watching", "thank you for watching", "please subscribe", "like and subscribe", "see you in the next video", "see you next time", "subtitles by", "transcribed by")}


def sekali_jalan(m: FasterWhisperStt) -> None:
    """Whisper mengulang sampai enam kali bila ragu; saat balapan lebih baik cepat berkata "ulangi". Terukur memotong waktu terlama dari 8 menjadi 5 detik."""
    model = m._ensure_model()
    if not getattr(model, "sekali_jalan", False):
        asli = model.transcribe
        model.transcribe = lambda suara, **a: asli(suara, **{**a, "temperature": 0.0})
        model.sekali_jalan = True


class PendengarKru(BaseSttEngine):
    """Membungkus mesin yang ada. `tiruan` hanya untuk uji; tanpa mesin sungguhan, ucapannya dianggap tidak terdengar."""

    def __init__(self, mesin: BaseSttEngine, *, tiruan: bool = False) -> None:
        self.mesin, self._kunci = mesin, threading.Lock()
        self._tiruan = tiruan

    @property
    def belum_diunduh(self) -> bool:
        """Hanya di aplikasi terpasang: modelnya folder di data pemakai dan diunduh saat pemakai memintanya."""
        m = self.mesin
        return isinstance(m, FasterWhisperStt) and Path(m.model_size).is_absolute() and not (Path(m.model_size) / "model.bin").is_file()

    @property
    def bisa(self) -> bool:
        return self._tiruan or not isinstance(self.mesin, MockSttEngine) and not self.belum_diunduh

    @property
    def is_mock(self) -> bool:   # type: ignore[override]
        return self.mesin.is_mock

    @property
    def is_warmed_up(self) -> bool:   # type: ignore[override]
        return self.mesin.is_warmed_up

    def warmup(self) -> bool:
        if self.bisa and isinstance(self.mesin, FasterWhisperStt):
            try:
                sekali_jalan(self.mesin)
            except Exception:  # noqa: BLE001  modelnya belum terunduh; dicoba lagi saat dipakai
                return False
        return self.bisa and self.mesin.warmup()

    def transcribe(self, wav_bytes: bytes) -> SttResult:
        if not self.bisa:   # tiruan aplikasi lama menjawab dengan kalimat karangan; itu tidak boleh sampai ke pemakai
            return SttResult(text="", raw_text="", language="", latency_s=0.0, is_mock=True)
        b, m = aktif(), self.mesin
        if isinstance(m, FasterWhisperStt):
            sekali_jalan(m)
        if b not in AWALAN or not isinstance(m, FasterWhisperStt):
            return m.transcribe(wav_bytes)
        with self._kunci:
            lama = m.language, m.initial_prompt
            m.language, m.initial_prompt = b, AWALAN[b]
            try:
                r = m.transcribe(wav_bytes)
            finally:
                m.language, m.initial_prompt = lama
        teks = "" if any(x in re.sub(r"[^a-z ]", "", r.text.lower()) for x in HAMPA[b]) else r.text
        return SttResult(text=teks, raw_text=r.raw_text, language=b, latency_s=r.latency_s, is_mock=r.is_mock)
