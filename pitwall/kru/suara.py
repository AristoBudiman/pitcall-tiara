"""Satu mesin suara untuk tiap bahasa. Kalimat dibacakan oleh suara bahasanya sendiri, atau tidak dibacakan sama sekali.

Suara Indonesia adalah mesin aplikasi telemetri: suara bawaan Windows. Suara Inggris: Piper di pitwall/suara.
Bila paket edge-tts kebetulan terpasang dan dipilih di config.toml, Edge dipakai untuk kedua bahasa dengan Piper sebagai cadangan.
Cache Inggris di pitwall/suara/cache; kunci cache memuat nama suara, jadi kalimat antarsuara tidak tertukar.

Saat Edge dipakai, ia dan Piper dijalankan bersamaan lewat `Gesit`: siapa pun yang siap dalam 0,7 detik yang bicara. Alasannya terukur: server
Microsoft butuh 1,8 sampai 2,5 detik untuk kalimat yang belum pernah dibacakan, terlepas dari beban CPU, sedangkan Piper yang modelnya sudah
di memori butuh 0,1 detik. Dulu tiap kalimat menunggu dua percobaan Edge (4,5 detik) lalu memulai proses Piper baru (3,5 detik saat game berjalan).
"""
from __future__ import annotations

import atexit
import json
import logging
import os
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any

from app.config import AppConfig, VoiceConfig
from app.voice.tts import BaseTtsEngine, EdgeTtsEngine, MockTtsEngine, PiperTtsEngine, _normalize_phrase_key, _resolve_piper_executable, _SHARED_TTS_LOOP, _WarmupYielded, _play_wav_bytes, _safe_aclose_aiter, make_silent_wav

from app.voice.tts_windows import WindowsTtsEngine

from .keadaan import PITWALL, susun, ucapkan

logger = logging.getLogger(__name__)
FOLDER = PITWALL / "suara"
# suara Edge per bahasa; yang pertama bawaannya. Indonesia mengikuti config aplikasi telemetri.
PILIHAN: dict[str, tuple[str, ...]] = {b: tuple(x["id"] for x in isi) for b, isi in json.loads((PITWALL / "bahasa" / "suara.json").read_text(encoding="utf-8")).items()}
PIPER: dict[str, str] = {"en": "en_GB-northern_english_male-medium.onnx"}
TETAP = ("jawab.radio", "jawab.tak_jelas", "jawab.tak_tahu", "jawab.copy", "jawab.diam", "jawab.bicara", "peringatan.red_flag", "peringatan.sc", "peringatan.vsc", "peringatan.sc_masuk", "peringatan.kuning",
         "peringatan.mesin", "peringatan.drs_rusak", "peringatan.ers_rusak")


BATAS_EDGE = .7         # detik sampai bunyi pertama; lewat dari ini Piper yang bicara. Membuka keluaran suara Windows menambah 0,3 sampai 0,5 detik
SATU_JAWABAN = 2.0      # detik jeda antarkalimat yang masih dianggap satu jawaban, jadi suaranya tidak berganti
KEMBALI = .6            # Edge dipakai lagi setelah dua percobaan di latar secepat ini
JEDA_COBA = (45.0, 600.0)


class PiperLangsung(PiperTtsEngine):
    """Piper sebagai proses terpisah yang tetap menyala, jadi modelnya dimuat sekali. Bila prosesnya tidak bisa dipakai, kembali ke piper.exe.

    Terpisah karena Piper berlisensi GPL-3.0: PitCall hanya bertukar teks dan WAV dengannya (pitwall/piper/pekerja.py)."""

    UTAS = 4   # cukup untuk 0,1 detik per kalimat tanpa merebut semua inti dari game
    PEKERJA = PITWALL / "piper" / "pekerja.py"
    BATAS_MUAT, BATAS_KALIMAT = 40.0, 15.0

    def __init__(self, model_path: str | Path, *, executable: str = "piper") -> None:
        super().__init__(model_path, executable=executable)
        self._muat = threading.Lock()
        self._proses: subprocess.Popen[bytes] | None = None
        self._gagal = 0

    @classmethod
    def dari(cls, m: BaseTtsEngine | None) -> BaseTtsEngine | None:
        return cls(m.model_path, executable=m.executable) if type(m) is PiperTtsEngine else m

    @staticmethod
    def _baca(p: subprocess.Popen[bytes], batas: float) -> bytes:
        """Satu balasan. Proses yang macet dimatikan, supaya pembacaannya ikut selesai."""
        assert p.stdout is not None
        jaga = threading.Timer(batas, p.kill)
        jaga.daemon = True
        jaga.start()
        try:
            k = p.stdout.read(4)
            n = int.from_bytes(k, "little") if len(k) == 4 else -1
            isi = p.stdout.read(n) if n > 0 else b""
        finally:
            jaga.cancel()
        if n < 0 or len(isi) != n:
            raise OSError("proses Piper berhenti")
        return isi

    def _hidup(self) -> subprocess.Popen[bytes] | None:
        if self._proses is not None and self._proses.poll() is None:
            return self._proses
        if self._gagal >= 3:
            return None
        t = time.perf_counter()
        p = subprocess.Popen([sys.executable, str(self.PEKERJA), str(self.model_path), str(self.UTAS)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             env={**os.environ, "PYTHONUTF8": "1"}, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            self._baca(p, self.BATAS_MUAT)
        except OSError:
            p.kill()
            raise
        self._proses = p
        atexit.register(p.kill)
        logger.info("Piper %s dimuat (%.1f detik)", self.model_path.name, time.perf_counter() - t)
        return p

    def synthesize(self, text: str) -> bytes:
        teks = text.strip()
        if not teks:
            return super().synthesize(text)
        with self._muat:   # satu kalimat dalam satu waktu
            try:
                if (p := self._hidup()) is not None:
                    assert p.stdin is not None
                    p.stdin.write(json.dumps({"teks": teks}).encode() + b"\n")
                    p.stdin.flush()
                    isi = self._baca(p, self.BATAS_KALIMAT)
                    self._gagal = 0
                    return isi or make_silent_wav(20)
            except OSError as e:
                self._gagal += 1
                self._proses = None
                logger.warning("Proses Piper gagal (%s); memakai piper.exe untuk kalimat ini", e)
        return super().synthesize(text)


class Gesit(BaseTtsEngine):
    """Edge yang tidak pernah ditunggu lama. Setelah dua kali lambat, Piper langsung bicara dan Edge dicoba lagi di latar belakang."""

    is_mock = False
    engine_name = "edge"

    def __init__(self, edge: EdgeTtsEngine, piper: BaseTtsEngine, *, jam: Callable[[], float] = time.monotonic, coba_latar: bool = True) -> None:
        self.edge, self.piper, self._jam, self._coba_latar = edge, piper, jam, coba_latar
        self.mode, self._lambat, self._kunci, self._selesai = "edge", 0, "", -1e9
        self._regu = ThreadPoolExecutor(1, thread_name_prefix="piper-siap")
        self._latar: threading.Thread | None = None
        self._terpakai, self._bicara_sejak = "edge", False
        self.awal: list[float] = []   # detik sampai bunyi pertama, untuk status dan uji

    @property
    def fallback_engine(self) -> BaseTtsEngine:
        return self.piper

    @property
    def voice(self) -> str:
        return self.edge.voice

    @property
    def active_engine_name(self) -> str:
        return self.piper.active_engine_name if self.mode == "piper" else "edge"

    @property
    def last_engine_used(self) -> str:
        return self._terpakai

    @property
    def is_speaking(self) -> bool:
        return self.edge.is_speaking or self.piper.is_speaking

    def warmup(self) -> bool:
        self.is_warmed_up = self.edge.warmup()   # cadangannya ikut dihangatkan di dalamnya
        return self.is_warmed_up

    def set_radio_busy(self, busy: bool, *, source: str = "radio") -> None:
        self.edge.set_radio_busy(busy, source=source)
        self.piper.set_radio_busy(busy, source=source)

    def synthesize(self, text: str) -> bytes:
        return self.piper.synthesize(text) if self.mode == "piper" else self.edge.synthesize(text)

    def log_session_stats(self, *, reason: str = "sesi") -> None:
        self.edge.log_session_stats(reason=reason)

    def tts_status(self) -> dict[str, Any]:
        a = sorted(self.awal[-20:])
        return {**self.edge.tts_status(), "engine": self.active_engine_name, "last_engine_used": self._terpakai, "failover_active": self.mode == "piper", "awal_median_s": round(a[len(a) // 2], 2) if a else None}

    def stop(self) -> None:
        self.edge.stop()
        self.piper.stop()

    # ---------- bicara ----------
    def speak(self, text: str, *, volume: float = 1.0, on_audio_start: Callable[[], None] | None = None) -> float:
        teks = text.strip()
        if not teks:
            return 0.0
        t0, sambungan = time.perf_counter(), self._jam() - self._selesai < SATU_JAWABAN
        pakai = self._kunci if sambungan and self._kunci else self.mode
        mulai: list[float] = []

        def awal() -> None:
            if not mulai:
                mulai.append(time.perf_counter() - t0)
                self.awal = [*self.awal[-49:], mulai[0]]
                if on_audio_start is not None:
                    on_audio_start()
        self.edge._stop_event.clear()
        try:
            if pakai == "piper":
                self._terpakai = self._kunci = "piper"
                self.piper.speak(text, volume=volume, on_audio_start=awal)
            else:
                self._kunci = "edge"
                self._lomba(text, volume, awal, mulai, sabar=sambungan)
            return time.perf_counter() - t0
        finally:
            self._selesai = self._jam()

    def _lomba(self, text: str, volume: float, awal: Callable[[], None], mulai: list[float], *, sabar: bool) -> None:
        e = self.edge
        c = e._cache_path_for(text.strip())
        if c is not None and c.is_file() and c.stat().st_size > 44:
            e.speak(text, volume=volume, on_audio_start=awal)
            self._terpakai = "edge-cache"
            return
        # Piper menyiapkan kalimat yang sama sementara Edge ditunggu, jadi pergantiannya tidak menambah jeda
        siap: Future[bytes] = self._regu.submit(self.piper.synthesize, text)
        e.set_radio_busy(True, source="speak")
        with e._lock:
            e._speaking, e._last_engine_used = True, "edge"
            e._edge_attempts += 1
        try:
            _, wav = e._stream_and_play(text.strip(), volume=volume, on_audio_start=awal, timeout_override_s=max(e.timeout_s, 3.0) if sabar else BATAS_EDGE)
            self._terpakai = "edge"
            with e._lock:
                e._edge_successes += 1
            self._catat(bool(mulai) and mulai[0] > BATAS_EDGE + .2)
            if c is not None and wav is not None:
                e._write_cache_wav(c, wav)
        except (KeyboardInterrupt, SystemExit):
            raise
        except BaseException as g:  # noqa: BLE001
            with e._lock:
                e._edge_failures += 1
            if e._stop_event.is_set() or mulai:   # dihentikan, atau terputus di tengah: kalimatnya tidak diulang dengan suara lain
                logger.info("Edge berhenti di tengah kalimat: %s", type(g).__name__) if mulai else None
                return
            with e._lock:
                e._speaking = False
                e._failover_count += 1
                e._last_failover_reason = str(g) or type(g).__name__
            self._catat(True)
            self._terpakai = self._kunci = "piper"
            self._putar(siap, volume, awal)
        finally:
            with e._lock:
                e._speaking = False
            e.set_radio_busy(False, source="speak")

    def _putar(self, siap: Future[bytes], volume: float, awal: Callable[[], None]) -> None:
        p = self.piper
        wav = siap.result(20)
        if not isinstance(p, PiperTtsEngine):   # tiruan saat uji
            awal()
            return
        p._stop_event.clear()
        with p._lock:
            p._speaking = True
        try:
            _play_wav_bytes(wav, volume=volume, stop_event=p._stop_event, on_audio_start=awal)
        finally:
            with p._lock:
                p._speaking = False

    # ---------- pilihan mesin ----------
    def _catat(self, lambat: bool) -> None:
        self._lambat = self._lambat + 1 if lambat else 0
        if self._lambat >= 2 and self.mode == "edge":
            self.mode = "piper"
            logger.warning("Edge dua kali tidak bersuara dalam %.1f detik (%s); Piper dipakai mulai kalimat berikutnya, Edge dicoba lagi di latar belakang.", BATAS_EDGE, self.edge._last_failover_reason or "lambat")
            if self._coba_latar and (self._latar is None or not self._latar.is_alive()):
                self._latar = threading.Thread(target=self._pantau, name="edge-coba", daemon=True)
                self._latar.start()

    def _pantau(self) -> None:
        jeda, cepat, terakhir = JEDA_COBA[0], 0, -1.0
        while self.mode == "piper":
            time.sleep(jeda)
            if self._selesai == terakhir:   # tidak ada yang bicara sejak percobaan terakhir: tidak perlu memakai internet
                continue
            terakhir = self._selesai
            d = self.ukur_edge()
            cepat = cepat + 1 if d is not None and d <= KEMBALI else 0
            jeda = 5.0 if cepat == 1 else min(JEDA_COBA[1], jeda * 2)
            if cepat >= 2:
                self.mode, self._lambat = "edge", 0
                logger.info("Edge kembali cepat (%.1f detik); dipakai lagi.", d)

    def ukur_edge(self) -> float | None:
        """Detik sampai bunyi pertama untuk kalimat yang belum pernah dibacakan (yang pernah dijawab server dari ingatannya). None bila gagal."""
        async def coba() -> float:
            t = time.perf_counter()
            a = self.edge._make_communicate(f"Cek suara {time.time_ns() % 10**7}.").stream().__aiter__()
            try:
                while True:
                    m = await a.__anext__()
                    if m.get("type") == "audio" and m.get("data"):
                        return time.perf_counter() - t
            finally:
                await _safe_aclose_aiter(a)
        try:
            return float(_SHARED_TTS_LOOP.run(coba()))
        except Exception:  # noqa: BLE001
            return None


def gesitkan(m: BaseTtsEngine) -> BaseTtsEngine:
    """Bungkus mesin aplikasi telemetri: Piper dimuat sekali, dan Edge tidak pernah ditunggu lebih dari batasnya."""
    if isinstance(m, EdgeTtsEngine):
        p = m.fallback_engine = PiperLangsung.dari(m.fallback_engine)
        return Gesit(m, p) if isinstance(p, PiperTtsEngine) else m
    return PiperLangsung.dari(m) or m


class BelumTerpasang(BaseTtsEngine):
    """Pengganti mesin yang tidak ada: diam, dan mengatakannya di status. Tidak pernah meminjam suara bahasa lain."""

    is_mock = True
    engine_name = "belum-terpasang"

    @property
    def is_speaking(self) -> bool:
        return False

    def synthesize(self, text: str) -> bytes:
        return make_silent_wav(20)

    def speak(self, text: str, *, volume: float = 1.0, on_audio_start: Callable[[], None] | None = None) -> float:
        logger.warning("Suara untuk bahasa ini belum terpasang; hanya tampil sebagai teks: %s", text)
        return 0.0

    def stop(self) -> None:
        return None


class EdgeBahasa(EdgeTtsEngine):
    """Edge dengan frasa tetap bahasanya sendiri."""

    def __init__(self, frasa: tuple[str, ...], **a: Any) -> None:
        super().__init__(**a)
        self.frasa, self._kunci_frasa = frasa, {_normalize_phrase_key(x) for x in frasa}

    def _cache_path_for(self, text: str) -> Path | None:
        if _normalize_phrase_key(text) not in self._kunci_frasa:
            return None
        semua, self.cache_all = self.cache_all, True
        try:
            return super()._cache_path_for(text)
        finally:
            self.cache_all = semua

    def warmup(self) -> bool:
        if self.fallback_engine is not None:
            self.fallback_engine.warmup()
        self._warmup_local.active, baru = True, 0
        try:
            for x in self.frasa:
                f = self._cache_path_for(x)
                if f is not None and f.is_file() and f.stat().st_size > 44:
                    continue
                for _ in range(4):
                    self._wait_for_radio_idle()
                    try:
                        self.synthesize(x)
                        baru += 1
                        break
                    except _WarmupYielded:   # ada yang bicara lewat radio; beri jalan lalu ulangi
                        continue
        except Exception as e:  # noqa: BLE001
            logger.warning("Frasa tetap suara %s belum tersimpan (mungkin tanpa internet): %s", self.voice, type(e).__name__)
            return False
        finally:
            self._warmup_local.active, self.is_warmed_up = False, True
        logger.info("Suara %s siap, %d frasa baru disimpan.", self.voice, baru)
        return True


def piper(bahasa: str, cfg: VoiceConfig, folder: Path = FOLDER) -> BaseTtsEngine:
    f, exe = folder / PIPER.get(bahasa, "-"), _resolve_piper_executable(cfg.piper_executable)
    return PiperLangsung(f, executable=exe) if f.is_file() and exe else BelumTerpasang()


def buat(bahasa: str, cfg: AppConfig, suara: str = "", folder: Path = FOLDER) -> BaseTtsEngine:
    """Mesin untuk bahasa selain Indonesia: Piper, atau Edge bila itu yang dipilih dan paketnya ada."""
    v = cfg.voice
    cadangan = piper(bahasa, v, folder)
    if v.tts_engine in ("piper", "windows") or bahasa not in PILIHAN:
        return cadangan
    try:
        import av  # noqa: F401
        import edge_tts  # noqa: F401
    except ImportError:
        return cadangan
    pilih = suara if suara in PILIHAN[bahasa] else PILIHAN[bahasa][0]
    return gesitkan(EdgeBahasa(tuple(ucapkan(bahasa, {"k": k}) for k in TETAP), voice=pilih, rate="+8%", timeout_s=v.edge_timeout_s, fallback_engine=cadangan, cache_dir=Path(os.environ.get("PITWALL_CACHE_SUARA") or folder / "cache")))


class SuaraKru(BaseTtsEngine):
    engine_name = "kru"

    def __init__(self, utama: BaseTtsEngine, cfg: AppConfig, kini: Callable[[], str], *, tiruan: bool = False, folder: Path = FOLDER) -> None:
        self.cfg, self._kini, self._folder = cfg, kini, folder
        self._mesin: dict[str, BaseTtsEngine] = {susun.UTAMA: utama if tiruan else gesitkan(utama)}
        self._pilih: dict[str, str] = {}
        self._tiruan = tiruan
        self._sibuk: set[str] = set()
        self._bicara: BaseTtsEngine | None = None

    # ---------- memilih mesin ----------
    def mesin(self, bahasa: str) -> BaseTtsEngine:
        if bahasa not in self._mesin:
            self._mesin[bahasa] = MockTtsEngine() if self._tiruan else buat(bahasa, self.cfg, self._pilih.get(bahasa, ""), self._folder)
            for s in self._sibuk:
                self._mesin[bahasa].set_radio_busy(True, source=s)
        return self._mesin[bahasa]

    def _untuk(self, teks: str) -> BaseTtsEngine:
        return self.mesin(getattr(teks, "bahasa", "") or self._kini())

    def pakai_suara(self, bahasa: str, suara: str) -> bool:
        """Ganti suara bahasa itu mulai kalimat berikutnya; kalimat yang sedang dibacakan diselesaikan suara lama."""
        if bahasa not in PILIHAN or suara not in PILIHAN[bahasa] or self._pilih.get(bahasa, PILIHAN[bahasa][0]) == suara:
            return False
        self._pilih[bahasa] = suara
        self._mesin.pop(bahasa, None)
        return True

    @property
    def _aktif(self) -> BaseTtsEngine:
        return self.mesin(self._kini())

    # ---------- kontrak mesin suara ----------
    @property
    def is_mock(self) -> bool:   # type: ignore[override]
        return self._aktif.is_mock

    @property
    def active_engine_name(self) -> str:
        return self._aktif.active_engine_name

    @property
    def last_engine_used(self) -> str:
        return (self._bicara or self._aktif).last_engine_used

    @property
    def is_speaking(self) -> bool:
        return any(m.is_speaking for m in list(self._mesin.values()))

    def warmup(self) -> bool:
        self.is_warmed_up = self._aktif.warmup()
        return self.is_warmed_up

    def set_radio_busy(self, busy: bool, *, source: str = "radio") -> None:
        (self._sibuk.add if busy else self._sibuk.discard)(source)
        for m in list(self._mesin.values()):
            m.set_radio_busy(busy, source=source)

    def synthesize(self, text: str) -> bytes:
        return self._untuk(text).synthesize(text)

    def speak(self, text: str, *, volume: float = 1.0, on_audio_start: Callable[[], None] | None = None) -> float:
        m = self._bicara = self._untuk(text)
        t = time.perf_counter()
        m.speak(text, volume=volume, on_audio_start=on_audio_start)
        return time.perf_counter() - t

    def stop(self) -> None:
        for m in list(self._mesin.values()):
            m.stop()

    def log_session_stats(self, *, reason: str = "sesi") -> None:
        for m in list(self._mesin.values()):
            if callable(f := getattr(m, "log_session_stats", None)):
                f(reason=reason)

    def tts_status(self) -> dict[str, Any]:
        return {**self._aktif.tts_status(), "bahasa": self._kini(), "cadangan_terpasang": self.cadangan_terpasang(), "edge": isinstance(self._aktif, Gesit | EdgeTtsEngine), "suara_kosong": self.suara_windows()["ada"] is False}

    def suara_windows(self, periksa: bool = False) -> dict[str, Any]:
        """Suara Windows untuk bahasa kru. ada: None bila bahasa ini tidak memakai suara Windows."""
        m = self._aktif
        if not isinstance(m, WindowsTtsEngine):
            return {"bahasa": self._kini(), "ada": None, "nama": ""}
        return {"bahasa": self._kini(), "ada": m.periksa() if periksa else m.tersedia, "nama": m.nama}

    def cadangan_terpasang(self) -> bool:
        """Apakah kru masih bersuara dalam bahasa ini bila internet putus."""
        m = self._aktif
        c = getattr(m, "fallback_engine", None) or m
        return isinstance(c, PiperTtsEngine) or isinstance(c, WindowsTtsEngine) and c.tersedia or self._tiruan
