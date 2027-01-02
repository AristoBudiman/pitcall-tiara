"""Memilih siapa yang menjawab: Gemini bila ada key, dan jawaban lokal hanya bila Gemini benar-benar gagal. Gemini yang lambat ditunggu, dan kru mengatakan bahwa ia sedang mencari.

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
from .gemini import BATAS_JAWAB
from .keadaan import aksi_rencana, periksa
from .lokal import JawabLokal

logger = logging.getLogger(__name__)
TUNGGU = BATAS_JAWAB + 1.0   # detik sampai kalimat pertama; sedikit lebih lama dari batas Gemini sendiri, supaya sebab gagalnya sempat diketahui
SELESAIKAN = BATAS_JAWAB     # detik untuk menyelesaikan jawaban yang sudah mulai terucap
SEBENTAR = 3.0               # detik diam sebelum kru berkata bahwa ia sedang mencari
ISTIRAHAT = {"kuota": 60.0, "kunci": 600.0, "sertifikat": 600.0}   # hanya penolakan yang pasti terulang; lambat, penuh, dan putus selalu dicoba lagi
ULANG_SEBAB = 120.0    # sebab yang sama tidak diucapkan lagi di setiap jawaban


class OtakKru(BaseEngineerLlm):
    is_mock = False

    def __init__(self, lokal: JawabLokal, dengar: PendengarKru, *, gemini: Callable[[str], BaseEngineerLlm] | None = None, key: str = "", habis: Callable[[], bool] = lambda: False, tunggu: float = TUNGGU, jam: Callable[[], float] = time.monotonic,
                 mikrofon: Callable[[], bool] = lambda: True, sebentar: Callable[[], bool] = lambda: True, jeda_sebentar: float = SEBENTAR) -> None:
        """sebentar: mengucapkan "sebentar, kucek dulu"; menjawab False bila belum bisa karena ada yang sedang bicara."""
        self.lokal, self.dengar, self._buat, self._habis, self._tunggu, self._jam, self._mikrofon, self._sebentar, self._jeda_sebentar = lokal, dengar, gemini, habis, tunggu, jam, mikrofon, sebentar, jeda_sebentar
        self.gemini: BaseEngineerLlm | None = None
        self.mencari = False   # Gemini belum menjawab dan sudah cukup lama ditunggu; tampil di layar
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

    # ---------- menunggu Gemini ----------
    def _coba(self, kerja: Callable[[BaseEngineerLlm, Callable[[str], None]], EngineerReply], on_sentence: Callable[[str], None] | None) -> tuple[EngineerReply | None, str]:
        """(jawaban, "") bila Gemini yang menjawab; (None, nama sebab) bila Gemini gagal. Sebab kosong: tidak ada key."""
        g = self.gemini
        if g is None:
            return None, ""
        if self._habis():
            return None, "batas"
        if self._jam() < self._istirahat:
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
        t0, sudah = time.perf_counter(), False
        while not mulai.is_set() and not selesai.is_set() and (lewat := time.perf_counter() - t0) < self._tunggu:
            if not sudah and lewat >= self._jeda_sebentar:
                self.mencari = True
                sudah = self._sebentar()
            selesai.wait(.02)
        self.mencari = False
        if mulai.is_set():
            selesai.wait(SELESAIKAN)
        with kunci:
            if not selesai.is_set() and not mulai.is_set():
                kotak["batal"] = True
        r: EngineerReply | None = hasil[0] if hasil else None
        if kotak.get("tolak") or r is not None and r.model_used and not mulai.is_set() and not self._layak(r.answer):
            return None, "lain"
        if r is not None and r.model_used:
            self._istirahat, self._sebab_istirahat = 0.0, ""
            return (replace(r, answer=" ".join(ucap)) if kotak.get("buang") else r), ""
        if mulai.is_set():   # sebagian sudah terucap: jangan ditimpa jawaban kedua
            return r, ""
        sebab = (getattr(r.cause, "pesan", None) or {}).get("k", "").rsplit(".", 1)[-1] if r is not None and r.cause else "lama" if not selesai.is_set() else ""
        self._istirahat, self._sebab_istirahat = self._jam() + ISTIRAHAT.get(sebab, 0.0), sebab
        return None, sebab or "lain"

    def _lokal(self, tanya: str, sebab: str) -> EngineerReply:
        r = self.lokal.ask(tanya)
        if not sebab:
            return r
        if (getattr(r.answer, "pesan", None) or {}).get("k") == "jawab.tak_tahu":   # pertanyaannya wajar, hanya Gemini yang gagal: jangan disebut di luar data
            self._sebab_diucap = (sebab, self._jam())
            return replace(r, answer=u("jawab.tanya_lagi", "", sebab=isi(u(f"jawab.sebab.{sebab}", ""))))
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
        """Perintah singkat dijawab di laptop walaupun ada key: tidak perlu AI dan tidak memakan jatah. Tanpa sesi yang berjalan, tidak ada data yang bisa ditanyakan ke Gemini."""
        if self.lokal.tanpa_sesi():
            return True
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
        kosong = self.lokal.tanpa_sesi() if self.ada_gemini else None
        if kosong and not self.dengar.bisa:
            return EngineerReply(question="", answer=kosong, model_used="lokal")
        r, sebab = (None, "") if kosong else self._coba(lambda g, k: g.ask_audio(wav_bytes, on_sentence=k), on_sentence)
        if r is not None:
            return r
        if not self.dengar.bisa and self.ada_gemini:
            return EngineerReply(question="", answer=self._tak_terjawab(sebab or "lain"), model_used="lokal")
        if not self.dengar.bisa:
            return EngineerReply(question="", answer=u("jawab.tak_bisa_dengar" if not getattr(self.dengar, "belum_diunduh", False) else "jawab.belum_diunduh", ""), model_used="lokal")
        teks = self.dengar.transcribe(wav_bytes).text.strip()
        r = self._lokal(teks, sebab)
        return EngineerReply(question=teks, answer=r.answer, tool_calls=r.tool_calls, latency_s=r.latency_s, model_used="lokal", transcript=teks)
