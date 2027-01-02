"""Memilih siapa yang menjawab: Gemini bila ada key dan sedang bisa, selain itu jawaban lokal. Pemakai tidak pernah menunggu lama atau mendapat jawaban tiruan.

Tanpa key, modul Gemini tidak dibuat, jadi tidak ada satu sambungan pun ke Google.
"""
from __future__ import annotations

import contextvars
import logging
import threading
import time
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from app.bahasa import aktif, isi, u
from app.engineer.llm import BaseEngineerLlm, EngineerReply

from .dengar import PendengarKru
from .keadaan import aksi_rencana, periksa
from .lokal import JawabLokal

logger = logging.getLogger(__name__)
TUNGGU_AWAL = 4.5      # detik sampai kalimat pertama; lewat dari ini jawaban lokal yang bicara. Cukup untuk satu model macet dan satu cadangan
TUNGGU_SENDIRI = 8.0   # bila ucapan hanya bisa dikenali Gemini, tidak ada yang bisa menggantikannya, jadi ditunggu lebih lama
ISTIRAHAT = {"kuota": 120.0, "kunci": 600.0, "sertifikat": 600.0, "internet": 20.0, "penuh": 20.0, "lama": 10.0}
ULANG_SEBAB = 120.0    # sebab yang sama tidak diucapkan lagi di setiap jawaban


class OtakKru(BaseEngineerLlm):
    is_mock = False

    def __init__(self, lokal: JawabLokal, dengar: PendengarKru, *, gemini: Callable[[str], BaseEngineerLlm] | None = None, key: str = "", habis: Callable[[], bool] = lambda: False, tunggu: float = TUNGGU_AWAL, tunggu_sendiri: float = TUNGGU_SENDIRI, jam: Callable[[], float] = time.monotonic,
                 mikrofon: Callable[[], bool] = lambda: True) -> None:
        self.lokal, self.dengar, self._buat, self._habis, self._tunggu, self._tunggu_sendiri, self._jam, self._mikrofon = lokal, dengar, gemini, habis, tunggu, tunggu_sendiri, jam, mikrofon
        self.gemini: BaseEngineerLlm | None = None
        self._istirahat, self._sebab_istirahat = 0.0, ""
        self._sebab_diucap: tuple[str, float] = ("", -1e9)
        self.pakai_key(key)

    def pakai_key(self, key: str) -> None:
        """Pasang, ganti, atau cabut key saat berjalan. Giliran yang sedang dijawab selesai dengan key lamanya."""
        self.gemini = self._buat(key) if key and self._buat else None
        self._istirahat, self._sebab_istirahat = 0.0, ""

    @property
    def ada_gemini(self) -> bool:
        return self.gemini is not None

    @property
    def halangan(self) -> str:
        """Sebab Gemini sedang tidak dipakai walaupun key-nya ada; kosong bila lancar."""
        return "" if self.gemini is None else "batas" if self._habis() else self._sebab_istirahat if self._jam() < self._istirahat else ""

    def _layak(self, kalimat: str) -> bool:
        """Satu bahasa, satu arti, dan tidak melawan rencana di layar. Yang tidak lolos tidak pernah diucapkan."""
        k = getattr(self.lokal, "keadaan", None)
        sebab = periksa.campur(kalimat, aktif() or "id") or periksa.janggal(kalimat, aksi_rencana(k.rencana()) if k else "")
        if sebab:
            logger.warning("Kalimat Gemini tidak diucapkan (%s): %s", sebab, kalimat)
        return not sebab

    # ---------- Gemini dengan batas waktu ----------
    def _coba(self, kerja: Callable[[BaseEngineerLlm, Callable[[str], None]], EngineerReply], on_sentence: Callable[[str], None] | None, *, sendiri: bool = False) -> tuple[EngineerReply | None, str]:
        """(jawaban, "") bila Gemini yang menjawab; (None, nama sebab) bila harus lokal. sendiri: tidak ada pengganti, jadi gangguan sesaat langsung dicoba lagi."""
        g = self.gemini
        if g is None:
            return None, ""
        if self._habis():
            return None, "batas"
        if self._jam() < self._istirahat and not (sendiri and self._sebab_istirahat in ("lama", "penuh", "internet", "")):
            return None, self._sebab_istirahat
        kunci, mulai, selesai, kotak = threading.Lock(), threading.Event(), threading.Event(), {"batal": False}
        hasil: list[Any] = []
        ucap: list[str] = []

        def kalimat(s: str) -> None:
            with kunci:
                if kotak["batal"]:
                    return
                if not self._layak(s):
                    if not mulai.is_set():   # belum ada yang terucap: jawaban lokal yang bicara
                        kotak["batal"] = kotak["tolak"] = True
                        selesai.set()
                    kotak["buang"] = True
                    return
                mulai.set()
                ucap.append(s)
                if on_sentence:
                    on_sentence(s)

        def jalan() -> None:
            try:
                hasil.append(kerja(g, kalimat))
            except Exception as e:  # noqa: BLE001
                logger.warning("Gemini gagal: %s", type(e).__name__)
            finally:
                selesai.set()
        threading.Thread(target=contextvars.copy_context().run, args=(jalan,), name="gemini-kru", daemon=True).start()
        batas = time.perf_counter() + (self._tunggu_sendiri if sendiri else self._tunggu)
        while not mulai.is_set() and not selesai.is_set() and (sisa := batas - time.perf_counter()) > 0:
            selesai.wait(min(sisa, .02))
        if mulai.is_set():
            selesai.wait(20)
        with kunci:
            if not selesai.is_set() and not mulai.is_set():
                kotak["batal"] = True
        r: EngineerReply | None = hasil[0] if hasil else None
        if kotak.get("tolak") or r is not None and r.model_used and not mulai.is_set() and not self._layak(r.answer):
            return None, ""
        if r is not None and r.model_used:
            self._istirahat, self._sebab_istirahat = 0.0, ""
            return (replace(r, answer=" ".join(ucap)) if kotak.get("buang") else r), ""
        if mulai.is_set():   # sebagian sudah terucap: jangan ditimpa jawaban kedua
            return r, ""
        sebab = (getattr(r.cause, "pesan", None) or {}).get("k", "").rsplit(".", 1)[-1] if r is not None and r.cause else "lama" if not selesai.is_set() else ""
        self._istirahat, self._sebab_istirahat = self._jam() + ISTIRAHAT.get(sebab, 10.0), sebab
        return None, sebab

    def _lokal(self, tanya: str, sebab: str) -> EngineerReply:
        r = self.lokal.ask(tanya)
        if not sebab:
            return r
        lama, kapan = self._sebab_diucap
        if sebab == lama and self._jam() - kapan < ULANG_SEBAB:
            return r
        self._sebab_diucap = (sebab, self._jam())
        s = u(f"jawab.sebab.{sebab}", "")
        return EngineerReply(question=r.question, answer=u("jawab.dengan_sebab", "", sebab=isi(s), jawab=isi(r.answer)), tool_calls=r.tool_calls, latency_s=r.latency_s, model_used="lokal", transcript=r.transcript)

    def _tak_terjawab(self, sebab: str) -> str:
        """Key terpasang, Gemini gagal, dan laptop tidak bisa mengenali ucapan: katakan sebabnya. Pengenal ucapan ditawarkan sekali, tidak di setiap jawaban."""
        s, (lama, kapan) = u(f"jawab.sebab.{sebab}", ""), self._sebab_diucap
        if sebab == lama and self._jam() - kapan < ULANG_SEBAB:
            return s
        self._sebab_diucap = (sebab, self._jam())
        return u("jawab.tawar_pengenal", "", sebab=isi(s)) if getattr(self.dengar, "belum_diunduh", False) else s

    def _cepat(self, tanya: str) -> bool:
        """Perintah singkat dijawab di laptop walaupun ada key: tidak perlu AI dan tidak memakan jatah."""
        m = self.lokal.maksud(tanya)
        return m is not None and m.kunci in ("ulangi", "diam", "bicara", "copy")

    # ---------- kontrak ----------
    def ask(self, question: str, *, on_sentence: Callable[[str], None] | None = None) -> EngineerReply:
        if not question.strip() or self._cepat(question):
            return self._lokal(question, "")
        r, sebab = self._coba(lambda g, k: g.ask(question, on_sentence=k), on_sentence)
        return r if r is not None else self._lokal(question, sebab)

    def ask_audio(self, wav_bytes: bytes, *, on_sentence: Callable[[str], None] | None = None) -> EngineerReply:
        if not self._mikrofon():
            return EngineerReply(question="", answer=u("jawab.mikrofon", ""), model_used="lokal")
        r, sebab = self._coba(lambda g, k: g.ask_audio(wav_bytes, on_sentence=k), on_sentence, sendiri=not self.dengar.bisa)
        if r is not None:
            return r
        if not self.dengar.bisa and self.ada_gemini:
            return EngineerReply(question="", answer=self._tak_terjawab(sebab or "lain"), model_used="lokal")
        if not self.dengar.bisa:
            return EngineerReply(question="", answer=u("jawab.tak_bisa_dengar" if not getattr(self.dengar, "belum_diunduh", False) else "jawab.belum_diunduh", ""), model_used="lokal")
        teks = self.dengar.transcribe(wav_bytes).text.strip()
        r = self._lokal(teks, sebab)
        return EngineerReply(question=teks, answer=r.answer, tool_calls=r.tool_calls, latency_s=r.latency_s, model_used="lokal", transcript=teks)
