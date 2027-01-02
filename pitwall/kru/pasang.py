"""Memasang bagian PitCall ke aplikasi telemetri yang sudah dibangun, sebelum layanan suaranya dinyalakan."""
from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Any

from app import bahasa as pintu
from app.config import save_config
from app.engineer.llm import BaseEngineerLlm
from app.voice.ptt import create_ptt_controller
from app.voice.queue import VoicePriority

from .dengar import PendengarKru
from .gemini import GeminiKru
from .keadaan import PITWALL, Keadaan, muat, ucapkan
from .lokal import JawabLokal
from .otak import OtakKru
from .setir import cari_terpisah
from .suara import SuaraKru

logger = logging.getLogger(__name__)
brankas, pemakaian, ai = (muat(f"pitwall_{x}", PITWALL / "kunci" / f"{x}.py") for x in ("brankas", "pemakaian", "ai"))


class Kru:
    def __init__(self, app: Any) -> None:
        st = app.state
        self.svc, self.antre, self.cfg, self._berkas = st.voice_service, st.voice_queue, st.config, getattr(st, "config_path", None)
        self._setir = threading.Lock()
        self.keadaan, self.pakai = Keadaan(), pemakaian.Pemakaian("suara")
        pintu.pasang(lambda: self.keadaan.bahasa, ucapkan)
        tiruan = self.svc.tts.is_mock and self.svc.recorder.is_mock and self.svc.ptt.is_mock   # peluncur uji: tanpa perangkat sama sekali
        dengar = PendengarKru(self.svc.stt, tiruan=tiruan)
        lokal = JawabLokal(self.svc.toolbox, self.keadaan, terakhir=self._terakhir, tenang=self._tenang)
        self.otak = OtakKru(lokal, dengar, gemini=self._gemini, key=self._key(), habis=self.pakai.habis, mikrofon=lambda: tiruan or not self.svc.recorder.is_mock, sebentar=self._sebentar)
        self.suara = SuaraKru(self.svc.tts, self.cfg, lambda: self.keadaan.bahasa, tiruan=tiruan)
        self.svc.tts, self.svc.stt, self.svc.llm = self.suara, dengar, self.otak
        self._perangkat, self.svc.device_warnings = self.svc.device_warnings, self.perangkat
        self.svc.ptt.set_callbacks(on_press=self._tekan, on_release=self.svc._on_ptt_release)
        status = self.svc.status_snapshot
        self.svc.status_snapshot = lambda: {**status(), "jawaban_lokal": not self.otak.ada_gemini, "kru": self._sedang(), "tenang": self.keadaan.tenang}
        siapkan = self.svc.preload_models

        def panaskan() -> None:
            siapkan()
            self._panaskan_gemini()
            if not self.otak.ada_gemini and self.cfg.voice.stt_engine != "whisper":   # tanpa Gemini, Whisper dipakai sejak pertanyaan pertama
                dengar.warmup()
        self.svc.preload_models = panaskan
        basi = self.antre._is_expired_for_playback
        self.antre._is_expired_for_playback = lambda m, t: basi(m, t) or self.keadaan.tenang and m.priority in (VoicePriority.UPDATE, VoicePriority.COACH, VoicePriority.INFO)

    def _sedang(self) -> str | None:
        """Yang sedang dilakukan kru setelah tombol bicara: dengar, jawab (sejak dilepas sampai bunyinya keluar), cari (Gemini masih ditunggu), atau bicara."""
        if self.svc.ptt.is_pressed:
            return "dengar"
        m = self.antre.currently_speaking
        return "cari" if self.otak.mencari else "jawab" if self.antre._engineer_busy_flag else "bicara" if m is not None and m.priority == VoicePriority.ENGINEER else None

    def _tekan(self) -> None:
        self.svc._on_ptt_press()
        if isinstance(g := self.otak.gemini, GeminiKru) and self.otak.lokal.tanpa_sesi() is None:
            g.siapkan()

    def _sebentar(self) -> bool:
        """Diucapkan sekali selama Gemini mencari. Tidak memotong siapa pun: bila ada yang sedang bicara, ditunda."""
        if self.antre.currently_speaking is not None or self.antre.pending_count():
            return False
        self.antre.enqueue(VoicePriority.ENGINEER, "engineer", pintu.u("jawab.sebentar", ""), metadata={"sela": True})
        return True

    # ---------- key ----------
    def _key(self) -> str:
        """Key yang dimasukkan lewat aplikasi didahulukan; selain itu key pemakai di .env seperti biasa."""
        k = brankas.baca() or self.cfg.gemini_api_key.strip()
        ai.rahasiakan(k)
        return k

    def _gemini(self, key: str) -> BaseEngineerLlm | None:
        try:
            import google.genai  # noqa: F401
        except ImportError:
            logger.warning("Paket google-genai belum terpasang; kru memakai jawaban lokal")
            return None
        e = self.cfg.engineer
        return GeminiKru(self.keadaan, self.pakai.catat, api_key=key, model=e.model, fallback_models=e.fallback_models, toolbox=self.svc.toolbox, max_words=e.max_words, max_output_tokens=e.max_output_tokens, thinking_level=e.thinking_level, timeout_s=e.timeout_s)

    def _panaskan_gemini(self) -> None:
        if isinstance(g := self.otak.gemini, GeminiKru):
            g.panaskan()

    def key_berganti(self) -> bool:
        self.otak.pakai_key(self._key())
        if not self.otak.ada_gemini:
            threading.Thread(target=self.otak.dengar.warmup, name="kru-dengar", daemon=True).start()
        else:
            threading.Thread(target=self._panaskan_gemini, name="kru-gemini", daemon=True).start()
        return self.otak.ada_gemini

    # ---------- bahasa dan suara ----------
    def pakai_bahasa(self, kode: str, suara: str = "") -> bool:
        ganti = self.keadaan.pakai_bahasa(kode)
        if suara and self.suara.pakai_suara(kode, suara):
            ganti = True
        if ganti:   # frasa tetapnya disimpan di latar supaya kalimat pertama tidak lambat
            threading.Thread(target=self.suara.warmup, name="kru-suara", daemon=True).start()
        return ganti

    def ucapkan(self, pesan: dict[str, Any]) -> str:
        return ucapkan(self.keadaan.bahasa, pesan)

    def _terakhir(self) -> str | None:
        """Ucapan terakhir yang benar-benar dibacakan, untuk "ulangi"."""
        with self.antre._lock:
            for m in reversed(self.antre._spoken_history):
                if (getattr(m.text, "pesan", None) or {}).get("k") not in ("jawab.kosong_ulang", "jawab.tak_jelas", "jawab.sebentar"):
                    return m.text
        return None

    def _tenang(self, diam: bool) -> None:
        self.keadaan.tenang = diam

    # ---------- tombol radio ----------
    def cari_setir(self) -> dict[str, Any]:
        """Tunggu satu tombol setir ditekan, simpan sebagai tombol radio, dan langsung pakai. Tidak ada yang berubah bila tidak ada yang ditekan."""
        if not self._setir.acquire(blocking=False):
            return {"nama": None, "tombol": None, "perangkat": [], "sibuk": True}
        try:
            x = cari_terpisah()
            if x.get("nama") is None or x.get("tombol") is None:
                return x
            p = self.cfg.ptt
            p.device, p.joystick_name_contains, p.joystick_button = "joystick", str(x["nama"]).strip(), int(x["tombol"])
            save_config(self.cfg, Path(self._berkas) if self._berkas else None)
            self.pakai_tombol()
            return x
        finally:
            self._setir.release()

    def pakai_tombol(self) -> None:
        """Pasang ulang pemantau tombol menurut setelan sekarang, tanpa memulai ulang aplikasi."""
        self.svc.ptt.stop()
        self.svc.ptt = create_ptt_controller(self.cfg.ptt)
        self.svc.ptt.set_callbacks(on_press=self._tekan, on_release=self.svc._on_ptt_release)
        self.svc.ptt.start()

    # ---------- keadaan perangkat, tanpa menyebut mode tiruan ----------
    def perangkat(self) -> list[dict[str, Any]]:
        v, out = self.cfg.voice, []

        def tambah(bagian: str, kunci: str, **n: Any) -> None:
            t = pintu.u(f"alat.{kunci}", "", **n)
            out.append({"component": bagian, "severity": "warning", "message": str(t), "pesan": getattr(t, "pesan", None)})
        ada = {w["component"] for w in self._perangkat()}
        if "microphone" in ada:
            tambah("microphone", "mikrofon")
        if "wheel" in ada:
            nama, tombol = self.cfg.ptt.joystick_name_contains, self.cfg.ptt.keyboard_key.upper()
            tambah("wheel", "setir", nama=nama, tombol=tombol) if nama else tambah("wheel", "setir_belum", tombol=tombol)
        if v.tts_engine != "mock" and not self.suara.cadangan_terpasang():
            windows = v.tts_engine == "windows" and self.keadaan.bahasa == "id"
            tambah("suara", "suara_windows") if windows else tambah("piper", "piper_cadangan" if v.tts_engine == "edge" else "piper")
        if v.stt_engine != "mock" and not self.otak.dengar.bisa:
            tambah("whisper", "whisper_unduh" if self.otak.dengar.belum_diunduh else "whisper")
        return out


def pasang(app: Any) -> Kru:
    app.state.pitwall_kru = Kru(app)
    return app.state.pitwall_kru
