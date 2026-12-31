"""Inti pit wall: menerima snapshot dari sumber mana pun, menghitung, mendeteksi kejadian, merapatkan, dan menyiarkan."""
from __future__ import annotations

import asyncio
import json
import logging
import random
import time
from collections.abc import Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import httpx

from .arti import Arti
from .bahasa import Bahasa, adalah_pesan, pesan
from .beda import SAMA, beda
from .gemini import Kelebihan, Penulis
from .hitung import Pengukur
from .kebenaran import SEGAR, salah_sekarang
from .kejadian import MesinKejadian
from .kunci import Pemakaian
from .lintas import Lintas
from .kuota import Kuota
from .panggung import Panggung
from .rapat import fakta, naskah_aturan, periksa_naskah, perintah
from .rekam import Perekam, pulihkan
from .rekaman import Rekaman
from .setelan import Setelan

logger = logging.getLogger(__name__)
Pesan = dict[str, Any]


class Klien:
    """Antrean satu browser. Bila tertinggal, antreannya dibuang dan ia mendapat keadaan utuh lagi."""

    def __init__(self) -> None:
        self.antre: asyncio.Queue[str] = asyncio.Queue(maxsize=120)
        self.perlu_utuh = True


class Inti:
    def __init__(self, st: Setelan, penulis: Penulis | None = None, jam: Callable[[], float] = time.monotonic) -> None:
        self.st, self.penulis, self.jam = st, penulis, jam
        self.klien: set[Klien] = set()
        self.bahasa = Bahasa(st.data, st.bahasa)
        self.pakai = Pemakaian("rapat", st.data / "gemini")
        self.kuota = Kuota(st.data / "kuota.json", st.batas_balapan, st.batas_hari, pakai=self.pakai)
        self.ukur = Pengukur(st.batas_aus, gap_undercut=st.gap_undercut)
        self.arti, self.panggung, self.lintas = Arti(), Panggung(), Lintas()
        self.mesin = MesinKejadian(st.aus_kritis, st.hujan_persen, st.gap_undercut)
        self.rekaman = Rekaman(st)
        self._arsip = ThreadPoolExecutor(1, thread_name_prefix="arsip")   # menulis replay di sini, bukan di loop yang menyiarkan
        self.perekam = self._perekam_baru()
        self.mode, self.hulu, self.bisu = st.mode, False, False
        self.telemetri: Pesan = {"keadaan": "menyala", "sebab": None}   # menyala, siap, atau gagal beserta sebabnya
        self.kabar_tunda: tuple[float, str, Any] | None = None   # kabar aplikasi desktop yang datang sebelum sambungannya terasa putus
        self.snap: Pesan | None = None
        self.terkirim: Pesan | None = None
        self.hitungan: Pesan | None = None
        self.kejadian: list[Pesan] = []
        self.radio: list[Pesan] = []
        self.rapat: Pesan | None = None
        self.sampai_rapat = -99.0
        self.tunda: tuple[Pesan, float] | None = None   # satu kejadian boleh menunggu giliran rapat
        self.t_langsung = self.t_hitung = -9.0
        self.uid = ""
        self.t_game = 0.0
        self._ptt: Any = None
        self._otomatis: Any = None
        self._awal = True
        self._no = int(time.time())
        self._tugas: set[asyncio.Task[Any]] = set()
        self._basi: set[str] = set()   # ucapan yang datanya sudah berubah
        self.ambang: Pesan | None = None
        self._rencana: Pesan | None = None   # yang terakhir dikirim ke aplikasi telemetri
        self._t_rencana = self._t_lintas = -99.0

    # ---------- siaran ----------
    def siar(self, jenis: str, isi: Any) -> None:
        if not self.klien:
            return
        t = json.dumps({"jenis": jenis, "isi": isi}, ensure_ascii=False, separators=(",", ":"))
        for k in self.klien:
            if k.perlu_utuh:
                continue
            try:
                k.antre.put_nowait(t)
            except asyncio.QueueFull:
                while not k.antre.empty():
                    k.antre.get_nowait()
                k.perlu_utuh = True

    def utuh(self) -> str:
        return json.dumps({"jenis": "utuh", "isi": {**self.status(), "langsung": self.terkirim, "hitungan": self.hitungan, "kejadian": self.kejadian[:30], "radio": self.radio[:10], "rapat": self.rapat if self.rapat and self.jam() < self.sampai_rapat else None, "ambang": self.ambang}}, ensure_ascii=False, separators=(",", ":"))

    def status(self) -> Pesan:
        return {"mode": self.mode, "hulu": self.hulu, "telemetri": self.telemetri, "bisu": self.bisu, "bahasa": self.bahasa.ringkas(), "kuota": {**self.kuota.ringkas(self.uid), "aktif": self.penulis is not None and self.mode == "live"}}

    def aturan_status(self, **ubah: Any) -> None:
        if ubah.get("hulu") and not self.hulu:
            self.terkirim = None   # browser menandai data lama sebagai putus; selisih saja tidak akan menghidupkannya lagi
        for k, v in ubah.items():
            setattr(self, k, v)
        self.siar("status", self.status())

    def kabar_telemetri(self, keadaan: str, sebab: Pesan | str | None = None) -> None:
        """Bedakan sedang menyala, siap menunggu game, dan gagal. Hanya disiarkan bila berubah."""
        baru = {"keadaan": keadaan, "sebab": sebab}
        if baru != self.telemetri:
            self.telemetri = baru
            self.siar("status", self.status())

    def ganti_mode(self, mode: str) -> None:
        self.tutup_rekaman()
        self.mode, self.snap, self.terkirim, self.hitungan, self.rapat = mode, None, None, None, None
        self.kejadian, self.radio, self.hulu, self.uid, self._awal = [], [], mode == "simulasi", "", True
        self.tunda = None
        self.ukur.ulang("")
        self.arti.ulang()
        self.panggung, self.lintas = Panggung(), Lintas()
        self.mesin.ulang("")
        self._ptt = self._otomatis = None
        for k in self.klien:
            k.perlu_utuh = True

    # ---------- alur utama ----------
    def terima(self, s: Pesan) -> None:
        """Satu snapshot dari sumber. Dipanggil di loop asyncio; semua kerja di sini singkat."""
        t = self.jam()
        se = s["session"]
        if se["session_uid"] != self.uid:
            self.tutup_rekaman()
            if self.uid not in ("", "0"):
                self.kejadian, self.rapat, self.tunda = [], None, None
            self.uid = se["session_uid"]
            self.siar("status", self.status())
        self.snap = s
        hidup = bool(s.get("connected")) and self.uid != "0"
        if hidup:
            self.ukur.terima(s)
            self.lintas.terima(s)
        self._pantau_radio(s)
        if t - self.t_langsung >= 1 / self.st.laju_langsung - .004:
            self.t_langsung = t
            d = beda(self.terkirim, s) if self.terkirim is not None else {"=": s}
            self.terkirim = s
            if d is not SAMA:
                self.siar("langsung", d)
            for k in self.klien:
                if k.perlu_utuh:
                    k.perlu_utuh = False
                    k.antre.put_nowait(self.utuh())
            if hidup and self.rekaman.nyala:
                self.perekam.bingkai(s, t)
        if t - self.t_hitung >= .5:
            self.t_hitung = t
            h = self.ukur.hasil(s)
            h["lintas"] = self.lintas.hasil(s, h, self.ukur.jejak.acuan) if hidup else None
            h["arti"] = self.arti.jawab(s, h, self.ukur.jejak.rugi, {**(self.ambang or {}), "tyre_wear_pct": self.st.batas_aus})
            if h["arti"]:
                h["panggung"] = self.panggung.pilih(s, h, h["arti"])
            h["ucapan"] = self._ucapan(s, h)
            if self.rapat and t < self.sampai_rapat:
                h["suasana"] = "kerja"
            self._pantau_rencana(h, t)
            if h != self.hitungan:
                self.hitungan = h
                self.siar("hitungan", h)
                self.perekam.tambah("hitungan", h)
            baru = self.mesin.periksa(s, h) if not s.get("final_classification") else []
            for k in baru:
                self.kejadian.insert(0, k)
                del self.kejadian[60:]
                self.siar("kejadian", k)
                self.perekam.tambah("kejadian", k)
            if hidup:
                self._kabar_lintas(s, h)
            layak = sorted((k for k in baru if k["rapat"]), key=lambda k: k["tingkat"] != "genting")
            if self.tunda and t - self.tunda[1] < 60:
                layak.append(self.tunda[0])
            boleh = bool(layak) and (t >= self.sampai_rapat + self.st.jeda_rapat or layak[0]["tingkat"] == "genting" and t >= self.sampai_rapat)
            sisa = layak[1:] if boleh else layak
            if sisa and (self.tunda is None or sisa[0] is not self.tunda[0]):
                self.tunda = (sisa[0], t)
            elif not sisa:
                self.tunda = None
            if boleh:
                self.sampai_rapat = t + 12   # dikunci dulu; diperpanjang setelah naskahnya ada
                self._jalankan(self._rapatkan(layak[0], s, h))

    def _kabar_lintas(self, s: Pesan, h: Pesan) -> None:
        """Mobil yang di-lap dan yang akan melewati pemain: langsung diucapkan, tidak menunggu rapat."""
        for jenis, x, genting in self.lintas.kabar(s, h):
            self._no += 1
            k = {"id": f"{self.uid}-l{self._no}", "jenis": jenis, "judul": pesan(f"kejadian.{jenis}", nama=x["n"].get("nama"), **({"n": x["n"]["n"]} if "n" in x["n"] else {})), "waktu": round(float(s["session"]["session_time"]), 1),
                 "lap": s["player"]["lap_num"], "tingkat": "genting" if genting else "info", "agent": ["engineer"], "rapat": False, "data": {}}
            self.kejadian.insert(0, k)
            del self.kejadian[60:]
            self.siar("kejadian", k)
            self.perekam.tambah("kejadian", k)
            if jenis != "blue_flag":   # yang itu sudah diucapkan peringatan otomatis aplikasi telemetri
                self._tambah_radio(x, "otomatis")
                self._jalankan(self.suarakan(x, f"lintas:{jenis}", genting=genting))

    def _ucapan(self, s: Pesan, h: Pesan) -> Pesan | None:
        """Ucapan terakhir, dan apakah isinya masih cocok dengan data. Sekali tidak cocok, tidak dihidupkan lagi."""
        if not self.radio:
            return None
        r = self.radio[0]
        if r["id"] in self._basi:
            return {"id": r["id"], "benar": False}
        umur = float(s["session"]["session_time"]) - r["waktu"]
        # jawaban push-to-talk menjawab pertanyaan pada saatnya, jadi hanya umurnya yang dinilai
        if not 0 <= umur < SEGAR or r["asal"] != "ptt" and salah_sekarang(r["teks"], s, h):
            self._basi.add(r["id"])
            return {"id": r["id"], "benar": False}
        return {"id": r["id"], "benar": True, "teks": r["teks"], **({"bahasa": r["bahasa"]} if "bahasa" in r else {})}

    def _jalankan(self, c: Awaitable[Any]) -> None:
        tugas = asyncio.ensure_future(c)
        self._tugas.add(tugas)
        tugas.add_done_callback(self._tugas.discard)

    def _engineer_sibuk(self) -> bool:
        """Race engineer lama selalu didahulukan memakai Gemini."""
        v = (self.snap or {}).get("voice") or {}
        a = v.get("last_interaction") or {}
        return bool(v.get("ptt_pressed")) or time.time() - float(a.get("created_at") or 0) < 10

    async def _rapatkan(self, k: Pesan, s: Pesan, h: Pesan) -> None:
        f, sumber, kru = fakta(k, s, h), "aturan", self.bahasa.kru   # bahasa dipegang sampai rapatnya selesai
        naskah = naskah_aturan(k, f, random.Random(k["id"]))
        if self.penulis is not None and self.mode == "live" and self.kuota.alasan_tolak(self.uid) is None and not self._engineer_sibuk():
            self.kuota.catat(self.uid)
            try:
                n = await asyncio.wait_for(asyncio.to_thread(self.penulis.tulis, perintah(k, f, kru)), 11)
                salah = periksa_naskah(n, f, kru)
                if salah:
                    logger.warning("Naskah Gemini ditolak: %s", "; ".join(salah))
                else:
                    naskah, sumber = {**n, "bahasa": kru}, "gemini"
            except Kelebihan:
                self.kuota.istirahatkan(600, pesan("kuota.penuh"))
            except Exception as e:  # noqa: BLE001
                logger.warning("Rapat memakai dialog aturan: %s", type(e).__name__)
            self.siar("status", self.status())
        lama = 6 + sum(2 + len(self.bahasa.tulis(b["ucapan"])) * .055 for b in naskah["baris"]) + 3 + len(self.bahasa.tulis(naskah["radio"])) * .055
        self.rapat = {"id": k["id"], "kejadian": k["jenis"], "judul": k["judul"], "waktu": k["waktu"], "sumber": sumber, "data": k["data"], **naskah}
        self.sampai_rapat = self.jam() + lama
        self.siar("rapat", self.rapat)
        self.perekam.tambah("rapat", self.rapat)
        # browser memberi tahu saat engineer mulai bicara; tanpa browser, waktunya diperkirakan
        await asyncio.sleep(lama if self.klien else 1)
        self.mulai_radio(k["id"])   # rapatnya bisa sudah dibuang karena modenya diganti

    def mulai_radio(self, id_rapat: str) -> None:
        r = self.rapat
        if r is None or r["id"] != id_rapat or r.get("disiarkan"):
            return
        r["disiarkan"] = True
        # rapat berlangsung belasan detik; bila datanya berubah selama itu, kesimpulannya tidak diucapkan
        if self.snap and self.hitungan and (sebab := salah_sekarang(r["radio"], self.snap, self.hitungan)):
            logger.info("Ucapan rapat tidak dikirim: %s", sebab)
            return
        self._tambah_radio(r["radio"], "rapat", bahasa=r.get("bahasa"))
        if self.st.ucap and self.mode == "live":
            self._jalankan(self._ucapkan(r))

    async def _ucapkan(self, r: Pesan) -> None:
        await self.suarakan(r["radio"], r["kejadian"], r.get("bahasa"))

    async def suarakan(self, x: Pesan | str, kunci: str, bahasa: str | None = None, genting: bool = False) -> bool:
        """Kirim ke antrean suara aplikasi lama, dalam bahasa kru. Teks jadi (Gemini) dibacakan dengan suara bahasanya sendiri. False bila sedang bisu, bukan mode Live, atau ditolak."""
        if self.bisu or not self.st.ucap or self.mode != "live":
            return False
        return await self._pintu_lama("ucap", {"teks": self.bahasa.ucap(x)[:200], "kunci": kunci, "bahasa": bahasa if isinstance(x, str) and bahasa else self.bahasa.kru, **({"pesan": x} if adalah_pesan(x) else {}), **({"genting": True} if genting else {})})

    async def bisukan(self, bisu: bool) -> None:
        lama, self.bisu = self.bisu, bisu
        self.siar("status", self.status())   # semua layar menunjukkan tandanya
        if self.mode == "live":
            await self._pintu_lama("bisu", {"bisu": bisu})
        if lama and not bisu:   # kepastian yang terdengar, bukan hanya tulisan
            await self.suarakan(pesan("ucap.suara_kembali"), "bisu")

    async def _pintu_lama(self, jalur: str, isi: Pesan) -> bool:
        try:
            async with httpx.AsyncClient(timeout=3) as c:
                x = await c.post(f"http://{self.st.hulu}/api/pitwall/{jalur}", json=isi)
                if x.status_code >= 400:
                    logger.warning("Permintaan %s ditolak aplikasi lama (%s)", jalur, x.status_code)
                return x.status_code < 400
        except httpx.HTTPError as e:
            logger.warning("Permintaan %s tidak terkirim: %s", jalur, type(e).__name__)
            return False

    async def ganti_bahasa(self, layar: Any = None, kru: Any = None, suara: Any = None) -> bool:
        """Berlaku saat itu juga untuk semua layar yang tersambung dan untuk suara; sesi, rapat, dan replay jalan terus."""
        if not self.bahasa.ganti(layar, kru, suara):
            return False
        self.siar("status", self.status())
        await self.kabari_bahasa()
        return True

    async def kabari_bahasa(self) -> None:
        """Aplikasi lama diberi tahu bahasa kru lewat pintu khusus pit wall; config.toml tidak pernah ditulis."""
        if self.mode == "live" and self.hulu:
            await self._pintu_lama("bahasa", {"bahasa": self.bahasa.kru, "suara": self.bahasa.suara.get(self.bahasa.kru, "")})

    async def _kabari_rencana(self, isi: Pesan) -> None:
        """Push-to-talk menjawab soal pit dari rencana yang sama dengan yang tampil di layar."""
        if not await self._pintu_lama("rencana", isi):
            self._t_rencana = self.jam() + 50   # aplikasi telemetri dinyalakan tanpa bagian PitCall; coba lagi semenit kemudian

    def _pantau_rencana(self, h: Pesan, t: float) -> None:
        if self.mode == "live" and self.hulu and h.get("lintas") and t - self._t_lintas >= 1 and t >= self._t_rencana - 40:
            self._t_lintas = t   # push-to-talk butuh jarak yang segar, jadi dikirim tiap detik
            self._jalankan(self._pintu_lama("lintas", {"uid": self.uid, "isi": h["lintas"]}))
        r = h.get("pit")
        if self.mode != "live" or not self.hulu or not r:
            return
        isi = {"uid": self.uid, "rencana": r["rencana"], "alasan": r["alasan"], "ban": r["ban"] or ""}
        if t - self._t_rencana >= 10 or isi != self._rencana and t >= self._t_rencana:
            self._rencana, self._t_rencana = isi, t
            self._jalankan(self._kabari_rencana(isi))

    def _tambah_radio(self, teks: Pesan | str, asal: str, tanya: str | None = None, bahasa: str | None = None) -> None:
        """bahasa: hanya untuk teks jadi, supaya layar bisa menandainya bila berbeda dari bahasa yang aktif."""
        self._no += 1
        r = {"id": str(self._no), "teks": teks, "asal": asal, "waktu": round(float(self.snap["session"]["session_time"]), 1) if self.snap else 0, **({"tanya": tanya} if tanya else {}), **({"bahasa": bahasa or "id"} if not adalah_pesan(teks) else {})}
        self.radio = [r, *self.radio[:19]]
        self.siar("radio", r)
        self.perekam.tambah("radio", r)

    def _pantau_radio(self, s: Pesan) -> None:
        """Jawaban push-to-talk dan radio otomatis aplikasi lama ikut diucapkan karakter engineer, tanpa LLM."""
        a = ((s.get("voice") or {}).get("last_interaction") or None)
        kp = (a["message_id"], a["created_at"]) if a else None
        o = ((s.get("alerts") or {}).get("last_alert") or None)
        ko = (o["rule"], o["session_time"], o["text"]) if o else None
        if not self._awal:
            if kp != self._ptt and a and a.get("answer"):
                self._tambah_radio(a.get("pesan") or a["answer"], "ptt", a.get("transcript") or None, a.get("bahasa") or self.bahasa.kru)
            if ko != self._otomatis and o:
                self._tambah_radio(o.get("pesan") or o["text"], "otomatis", bahasa=o.get("bahasa"))
        self._ptt, self._otomatis, self._awal = kp, ko, False

    def _perekam_baru(self) -> Perekam:
        return Perekam(jurnal=self.st.replay if self.rekaman.nyala else None)

    def tutup_rekaman(self) -> None:
        """Sesi selesai: replaynya ditulis di latar. Sampai selesai, jurnalnya tetap ada di disk."""
        lama, self.perekam = self.perekam, self._perekam_baru()
        self._arsip.submit(self._simpan, lama)

    def _simpan(self, p: Perekam) -> None:
        try:
            if p.simpan(self.st.replay):
                self.rekaman.rapikan()
        except Exception:
            logger.exception("Replay gagal disimpan; jurnalnya disusun saat server menyala lagi")

    def saklar_rekaman(self) -> None:
        """Dipanggil setelah pilihan perekam berubah. Yang sudah terekam disimpan, tidak dibuang."""
        if self.rekaman.nyala != (self.perekam.folder_jurnal is not None):
            self.tutup_rekaman()
        self._arsip.submit(self.rekaman.rapikan)

    def pulihkan_rekaman(self) -> None:
        if self.st.rekam:
            self._arsip.submit(pulihkan, self.st.replay)

    def tunggu_arsip(self) -> None:
        self._arsip.shutdown(wait=True)

    def daftar_replay(self) -> list[Pesan]:
        f: Path = self.st.replay
        return [{"nama": x.name, "ukuran": x.stat().st_size, "waktu": x.stat().st_mtime} for x in sorted(f.glob("*.json.gz"), key=lambda x: -x.stat().st_mtime)] if f.exists() else []
