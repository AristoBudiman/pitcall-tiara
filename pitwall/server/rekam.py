"""Menyimpan sesi menjadi berkas replay .json.gz: bingkai selisih, bingkai utuh berkala, kejadian, rapat, dan radio.

Versi 2 menyimpan arti (kunci dan nilai), jadi rekamannya bisa diputar dalam bahasa mana pun. Versi 1 berisi kalimat Indonesia; web menyusunnya kembali bila polanya dikenali.

Selama sesi, isinya juga ditulis bertahap ke berkas `.jurnal` di folder yang sama. Bila server dipaksa berhenti, paling banyak beberapa detik terakhir yang hilang:
jurnal itu disusun menjadi replay saat server menyala lagi. Berkas `.json.gz` sendiri selalu ditulis ke nama sementara dulu, jadi tidak pernah tampak setengah jadi.
"""
from __future__ import annotations

import gzip
import json
import logging
import os
import re
import time
import zlib
from pathlib import Path
from typing import Any

from .beda import SAMA, beda

logger = logging.getLogger(__name__)
# data milik perangkat dan pengaturan tidak ada gunanya di replay
BUANG = ("voice", "alerts", "lobby", "time_trial")


def ramping(s: dict[str, Any]) -> dict[str, Any]:
    out = {k: v for k, v in s.items() if k not in BUANG}
    out["packets_processed"] = 1
    out["player"] = {**s["player"], "motion_ex": s["player"].get("motion_ex")}
    return out


class Jurnal:
    """Satu baris JSON per catatan, dimampatkan dan disiram tiap beberapa detik."""

    def __init__(self, folder: Path, siram_tiap: float = 5.0) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        self.berkas = folder / f"{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}-{time.monotonic_ns() % 10**6}.jurnal"
        self._z, self._h, self._tiap, self._siram = zlib.compressobj(6, zlib.DEFLATED, 31), self.berkas.open("wb"), siram_tiap, time.monotonic()

    def tulis(self, *x: Any) -> None:
        self._h.write(self._z.compress(json.dumps(x, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"))
        if time.monotonic() - self._siram >= self._tiap:
            self.siram()

    def siram(self) -> None:
        self._h.write(self._z.flush(zlib.Z_SYNC_FLUSH))
        self._h.flush()
        self._siram = time.monotonic()

    def buang(self) -> None:
        self._h.close()
        self.berkas.unlink(missing_ok=True)


def _isi_kosong() -> dict[str, Any]:
    return {"versi": 2, "judul": "", "trek": "", "total_lap": 0, "dibuat": time.strftime("%Y-%m-%d %H:%M"), "bingkai": [], "hitungan": [], "kejadian": [], "rapat": [], "radio": []}


def _nama(judul: str, waktu: time.struct_time) -> str:
    return f"{time.strftime('%Y%m%d-%H%M%S', waktu)}-{re.sub(r'[^a-z0-9]+', '-', judul.lower()).strip('-')}"


def tulis_utuh(f: Path, isi: dict[str, Any]) -> Path:
    """Ke berkas sementara dulu, lalu ganti nama dalam satu langkah."""
    f.parent.mkdir(parents=True, exist_ok=True)
    s = f.with_name(f"{f.name}.{os.getpid()}.sementara")
    try:
        with gzip.open(s, "wt", encoding="utf-8", compresslevel=6) as h:
            json.dump(isi, h, ensure_ascii=False, separators=(",", ":"))
        os.replace(s, f)
    finally:
        s.unlink(missing_ok=True)
    return f


def bongkar(berkas: Path) -> str:
    """Isi berkas gzip sejauh yang masih terbaca, walaupun ekornya hilang."""
    z, out = zlib.decompressobj(31), []
    with berkas.open("rb") as h:
        while b := h.read(1 << 20):
            try:
                out.append(z.decompress(b))
            except zlib.error:
                break
    return b"".join(out).decode("utf-8", "ignore")


def pulihkan(folder: Path, minimal: float = 60.0) -> list[Path]:
    """Susun jurnal dari sesi yang terputus menjadi replay. Jurnal server yang masih berjalan tidak bisa diganti namanya di Windows, jadi dilewati."""
    out = []
    for f in sorted(folder.glob("*.jurnal")) if folder.exists() else []:
        try:
            k = f.with_suffix(".pulih")
            os.replace(f, k)
        except OSError:
            continue
        isi, akhir = _isi_kosong(), 0.0
        isi["dibuat"] = time.strftime("%Y-%m-%d %H:%M", time.localtime(k.stat().st_mtime))
        for b in bongkar(k).splitlines():
            try:
                jenis, t, d = json.loads(b)
            except ValueError:
                break   # baris terakhir yang terpotong
            if jenis == "kepala":
                isi.update(d)
            else:
                isi[jenis].append([t, d])
                akhir = max(akhir, t)
        if akhir >= minimal and isi["bingkai"]:
            isi["durasi"], isi["dipulihkan"] = round(akhir, 2), True
            n = tulis_utuh(folder / f"{_nama(isi['judul'], time.localtime(k.stat().st_mtime))}.json.gz", isi)
            logger.info("Replay dari sesi yang terputus dipulihkan: %s (%.0f detik)", n.name, akhir)
            out.append(n)
        k.unlink(missing_ok=True)
    return out


OTOMATIS = re.compile(r"^\d{8}-\d{6}-.*\.json\.gz$")   # yang dinamai perekam sendiri; berkas lain tidak pernah dihapus


def rapikan(folder: Path, simpan: int, pola: re.Pattern[str] = OTOMATIS) -> list[str]:
    """Hapus yang paling lama sampai tersisa `simpan` berkas. 0 berarti tidak menghapus apa pun."""
    if simpan <= 0 or not folder.exists():
        return []
    b = sorted((x for x in folder.iterdir() if x.is_file() and pola.match(x.name)), key=lambda x: x.name, reverse=True)
    out = []
    for x in b[simpan:]:
        try:
            x.unlink()
            out.append(x.name)
        except OSError:   # sedang dipakai; dicoba lagi lain kali
            continue
    if out:
        logger.info("Rekaman lama dihapus sesuai pilihan pemakai (disimpan %d terbaru): %s", simpan, ", ".join(out))
    return out


class Perekam:
    """Satu perekam untuk satu sesi. `bingkai` dipanggil sesering mungkin; penjarangan dilakukan di sini."""

    def __init__(self, laju: float = 4.0, utuh_tiap: float = 30.0, jurnal: Path | None = None) -> None:
        self.selang, self.utuh_tiap, self.folder_jurnal = 1 / laju, utuh_tiap, jurnal
        self.jurnal: Jurnal | None = None
        self.uid = ""
        self.isi: dict[str, Any] = {}
        self._kosong()

    def _kosong(self) -> None:
        if self.jurnal is not None:
            self.jurnal.buang()
            self.jurnal = None
        self.isi = _isi_kosong()
        self.t0 = self.t = -1.0
        self.akhir: dict[str, Any] | None = None
        self.utuh = -99.0
        self.h_akhir: Any = {}
        self.jam_game = 0.0

    @property
    def durasi(self) -> float:
        return max(0.0, self.t - self.t0) if self.t0 >= 0 else 0.0

    def bingkai(self, s: dict[str, Any], jam: float) -> None:
        """jam = waktu nyata dalam detik; dipakai sebagai waktu replay supaya flashback pun terputar apa adanya."""
        if self.t0 < 0:
            self.t0 = jam
            se = s["session"]
            self.uid = se["session_uid"]
            if self.folder_jurnal is not None:
                try:
                    self.jurnal = Jurnal(self.folder_jurnal)
                except OSError:
                    logger.exception("Jurnal replay tidak bisa dibuat; replay baru tersimpan di akhir sesi")
        se = s["session"]
        # paket pertama sebuah sesi belum membawa nama trek dan jenis sesinya, jadi judulnya dilengkapi begitu ada
        kepala = {"judul": f"{se['track_name']}, {se['session_type_name']}", "trek": se["track_name"], "total_lap": se["total_laps"]}
        if any(self.isi[k] != v for k, v in kepala.items()) and (not self.isi["judul"] or "Unknown" not in kepala["judul"]):
            self.isi.update(kepala)
            self._catat("kepala", 0, kepala)
        if jam - self.t < self.selang and self.isi["bingkai"]:
            return
        self.t = jam
        t, r = round(jam - self.t0, 2), ramping(s)
        if t - self.utuh >= self.utuh_tiap:
            self._tambah("bingkai", t, {"=": r})
            self.utuh = t
        else:
            d = beda(self.akhir, r)
            if d is not SAMA:
                self._tambah("bingkai", t, d)
        self.akhir = r

    def _tambah(self, jenis: str, t: float, d: Any) -> None:
        self.isi[jenis].append([t, d])
        self._catat(jenis, t, d)

    def _catat(self, jenis: str, t: float, d: Any) -> None:
        if self.jurnal is not None:
            try:
                self.jurnal.tulis(jenis, t, d)
            except (OSError, ValueError):   # disk penuh atau dicabut: sesi jalan terus, replay tetap dicoba di akhir
                logger.exception("Jurnal replay berhenti ditulis")
                self.jurnal = None

    def tambah(self, jenis: str, data: dict[str, Any]) -> None:
        if self.t0 < 0:
            return
        t = round(max(0.0, self.t - self.t0), 2)
        if jenis == "hitungan":
            d = beda(self.h_akhir, data)
            if d is not SAMA:
                self._tambah("hitungan", t, {"=": data} if not self.isi["hitungan"] else d)
                self.h_akhir = data
        else:
            self._tambah(jenis, t, data)

    def simpan(self, folder: Path, minimal: float = 60.0, nama: str | None = None) -> Path | None:
        if self.durasi < minimal:
            self._kosong()
            return None
        self.isi["durasi"] = round(self.durasi, 2)
        f = tulis_utuh(folder / f"{nama or _nama(self.isi['judul'], time.localtime())}.json.gz", self.isi)
        logger.info("Replay disimpan: %s (%.0f detik, %.1f MB)", f.name, self.durasi, f.stat().st_size / 1e6)
        self._kosong()   # jurnalnya baru dibuang setelah replaynya utuh di tempatnya
        return f
