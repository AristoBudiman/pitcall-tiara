"""Yang disiapkan pemakai setelah memasang: pengenal ucapan yang diunduh saat diperlukan, tombol radio di setir, dan halaman Tentang.

Unduhan hanya berjalan atas permintaan, dari alamat resmi di pemasangan/bahan.json, dan hanya bila folder modelnya ditentukan
(PITWALL_MODEL, dipasang aplikasi desktop yang dipasang lewat installer). Semua hanya dari laptop ini; pagar di aplikasi.py menjaganya.
"""
from __future__ import annotations

import asyncio
import importlib
import json
import logging
import os
import sys
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI
from fastapi.responses import JSONResponse, Response

from .bahasa import pesan
from .kunci import siapkan_sertifikat
from .setelan import AKAR, Setelan

if str(AKAR) not in sys.path:
    sys.path.append(str(AKAR))
ambil: Any = importlib.import_module("pemasangan.ambil")
logger = logging.getLogger(__name__)
NAMA = "whisper-base"
SPEECH = "ms-settings:speech"


def buka_windows(alamat: str) -> None:
    if sys.platform != "win32":
        raise OSError("hanya ada di Windows")
    os.startfile(alamat)


def versi(st: Setelan) -> str:
    if st.versi:
        return st.versi
    try:
        return str(json.loads((AKAR / "desktop" / "package.json").read_text(encoding="utf-8"))["version"])
    except (OSError, ValueError, KeyError):
        return ""


class Pengenal:
    """Satu unduhan dalam satu waktu, di thread sendiri. Keadaannya dibaca halaman tiap kurang dari sedetik."""

    def __init__(self, folder: Path, selesai: Callable[[], None]) -> None:
        self.folder, self._selesai = folder, selesai
        self.sudah, self._batal = 0, threading.Event()
        self.sebab: dict[str, Any] | None = None
        self._t: threading.Thread | None = None

    @property
    def jalan(self) -> bool:
        return self._t is not None and self._t.is_alive()

    def ringkas(self) -> dict[str, Any]:
        ada = ambil.lengkap(NAMA, self.folder)
        return {"keadaan": "ada" if ada else "unduh" if self.jalan else "gagal" if self.sebab else "belum", "sudah": self.sudah, "ukuran": ambil.ukuran(NAMA), "sebab": self.sebab}

    def mulai(self) -> None:
        if self.jalan or ambil.lengkap(NAMA, self.folder):
            return
        self.sudah, self.sebab = 0, None
        self._batal.clear()
        self._t = threading.Thread(target=self._kerja, name="unduh-pengenal", daemon=True)
        self._t.start()

    def batalkan(self) -> None:
        self._batal.set()

    def _kerja(self) -> None:
        def maju(n: int) -> None:
            self.sudah = n
        try:
            siapkan_sertifikat()
            ambil.ambil(NAMA, self.folder, maju=maju, batal=self._batal.is_set)
        except InterruptedError:
            return
        except ValueError:
            logger.warning("Unduhan pengenal ucapan tidak cocok dengan daftar")
            self.sebab = pesan("galat.unduh_rusak")
            return
        except OSError as e:
            logger.warning("Unduhan pengenal ucapan gagal: %s", type(e).__name__)
            self.sebab = pesan("galat.unduh_disk" if getattr(e, "errno", None) == 28 else "galat.unduh_sambungan")
            return
        logger.info("Pengenal ucapan selesai diunduh")
        self._selesai()


def tautan(berkas: Path = Path(__file__).resolve().parents[1] / "tautan.json") -> dict[str, str]:
    """Tautan dukungan dan toko yang sudah diisi pembuatnya. Yang kosong tidak pernah ditampilkan."""
    try:
        return {k: v for k, v in json.loads(berkas.read_text(encoding="utf-8")).items() if isinstance(v, str) and v.startswith("https://")}
    except (OSError, ValueError, AttributeError):
        return {}


def pasang(app: FastAPI, inti: Any, galat: Callable[..., JSONResponse]) -> None:
    st: Setelan = inti.st

    def muat() -> None:
        try:
            httpx.post(f"http://{st.hulu}/api/pitwall/dengar", timeout=5)
        except httpx.HTTPError:
            pass   # aplikasi telemetri mati; modelnya dimuat saat ia menyala lagi
    pengenal = Pengenal(Path(st.model) / NAMA, muat) if st.model else None
    app.state.pengenal = pengenal

    def ringkas() -> dict[str, Any]:
        return {"versi": versi(st), "terpasang": st.pemasangan == "terpasang", "pengenal": pengenal.ringkas() if pengenal else None, "tautan": tautan()}

    @app.get("/pitwall/pemasangan")
    async def lihat() -> dict[str, Any]:
        return await asyncio.to_thread(ringkas)

    @app.post("/pitwall/pemasangan/pengenal")
    async def unduh() -> Response:
        if pengenal is None:
            return galat("unduh_tidak_perlu", 404)
        pengenal.mulai()
        return JSONResponse(ringkas())

    @app.delete("/pitwall/pemasangan/pengenal")
    async def batal() -> Response:
        if pengenal is not None:
            pengenal.batalkan()
            if pengenal._t is not None:
                await asyncio.to_thread(pengenal._t.join, 5)
        return JSONResponse(ringkas())

    async def suara_lama(cara: str, **a: Any) -> Response:
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(10, connect=1)) as c:
                r = await c.request(cara, f"http://{st.hulu}/api/pitwall/suara", **a)
        except httpx.HTTPError:
            return galat("telemetri_mati", 502)
        return JSONResponse({**r.json(), "bisu": inti.bisu}) if r.status_code == 200 else galat("telemetri_mati", 502)

    @app.get("/pitwall/pemasangan/suara")
    async def suara(periksa: bool = False) -> Response:
        """Apakah Windows punya suara untuk bahasa kru."""
        return await suara_lama("GET", params={"periksa": periksa})

    @app.post("/pitwall/pemasangan/suara")
    async def coba_suara() -> Response:
        return await suara_lama("POST")

    @app.post("/pitwall/pemasangan/suara/buka")
    async def buka_suara() -> Response:
        """Halaman Speech di Settings Windows. Alamatnya tetap, tidak pernah datang dari permintaan."""
        try:
            await asyncio.to_thread(buka_windows, SPEECH)
        except OSError:
            return galat("speech_gagal", 502)
        return JSONResponse({"dibuka": True})

    @app.post("/pitwall/pemasangan/setir")
    async def setir() -> Response:
        """Menunggu satu tombol setir ditekan. Hasilnya nama perangkat dan nomor tombol, atau daftar perangkat yang terlihat."""
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(35, connect=1)) as c:
                r = await c.post(f"http://{st.hulu}/api/pitwall/setir")
        except httpx.HTTPError:
            return galat("telemetri_mati", 502)
        return JSONResponse(r.json()) if r.status_code == 200 else galat("setir_gagal", 502)
