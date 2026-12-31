"""Key Gemini milik pemakai: pasang, coba, ganti, hapus, dan batas pemakaian. Hanya dari laptop ini.

Key masuk lewat satu permintaan, langsung ke brankas Windows, dan tidak pernah keluar lagi: halaman, HP, stream deck, siaran,
replay, dan log hanya tahu "terpasang" dan empat huruf terakhir. Aplikasi telemetri membacanya sendiri dari brankas.
"""
from __future__ import annotations

import asyncio
import importlib
import logging
import sys
from collections.abc import Callable
from typing import Any

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

from .setelan import AKAR, REPO

if str(AKAR) not in sys.path:
    sys.path.append(str(AKAR))
ai, brankas, _pemakaian = (importlib.import_module(f"kunci.{x}") for x in ("ai", "brankas", "pemakaian"))
Pemakaian = _pemakaian.Pemakaian
logger = logging.getLogger(__name__)


def pasang(app: FastAPI, inti: Any, dari_laptop: Callable[[str | None], bool], galat: Callable[..., JSONResponse], *, tetap: bool = False) -> None:
    """tetap: penulis naskah diberikan dari luar (test), jadi tidak diganti oleh key."""
    from .gemini import PenulisGemini, konfigurasi_lama
    st = inti.st
    cfg: Any = None
    if st.gemini == "otomatis":
        try:
            cfg = konfigurasi_lama(st.config_lama)
        except Exception as e:  # noqa: BLE001
            logger.warning("Config lama tidak terbaca (%s); rapat memakai dialog aturan", type(e).__name__)
    app.state.coba_ai = ai.coba_gemini   # diganti tiruan saat uji

    def kini() -> tuple[str, str]:
        """(key, asalnya). Yang dimasukkan lewat aplikasi didahulukan atas .env."""
        if k := brankas.baca():
            return k, "aplikasi"
        k = cfg.gemini_api_key.strip() if cfg is not None else ""
        return (k, "env") if k else ("", "")

    def pakai_key() -> None:
        k, _ = kini()
        ai.rahasiakan(k)
        if not tetap:
            inti.penulis = PenulisGemini(cfg, k, inti.pakai.catat) if k and cfg is not None else None

    def ringkas(laptop: bool) -> dict[str, Any]:
        k, asal = kini()
        out = {"terpasang": bool(k), "hari_ini": inti.pakai.hari_ini(), "batas": inti.pakai.batas, "bisa_simpan": brankas.bisa()}
        return {**out, "asal": asal or None, "ekor": brankas.ekor(k) if asal == "aplikasi" else ""} if laptop else out

    async def kabari() -> None:
        pakai_key()
        inti.siar("status", inti.status())
        if inti.mode == "live" and inti.hulu:
            await inti._pintu_lama("kunci", {})

    async def isi(req: Request) -> dict[str, Any]:
        try:
            x = await req.json()
        except ValueError:
            return {}
        return x if isinstance(x, dict) else {}

    @app.get("/pitwall/kunci")
    async def lihat(req: Request) -> dict[str, Any]:
        return ringkas(dari_laptop(req.client.host if req.client else None))

    @app.post("/pitwall/kunci")
    async def simpan(req: Request) -> Response:
        k = ai.rapikan_key((await isi(req)).get("key"))
        if not k:
            return galat("key_bentuk", 422)
        ai.rahasiakan(k)
        if not brankas.simpan(k):
            return galat("key_simpan", 500)
        await kabari()
        return JSONResponse(ringkas(True))

    @app.delete("/pitwall/kunci")
    async def hapus() -> Response:
        if not brankas.hapus():
            return galat("key_hapus", 500)
        await kabari()
        return JSONResponse(ringkas(True))

    @app.post("/pitwall/kunci/coba")
    async def coba(req: Request) -> Response:
        """Mencoba key yang baru diketik, atau yang terpasang bila tidak ada yang dikirim."""
        ketik = (await isi(req)).get("key")
        k = ai.rapikan_key(ketik) if ketik else kini()[0]
        if not k:
            return galat("key_bentuk" if ketik else "key_kosong", 422)
        ai.rahasiakan(k)
        siapkan_sertifikat()
        hasil = await asyncio.to_thread(app.state.coba_ai, k)
        if hasil == "berhasil" and not ketik and await _halangan(inti) == "kuota":
            hasil = "kuota"   # daftar model tetap terbuka walau jatah jawabannya habis
        return JSONResponse({"hasil": hasil})

    @app.post("/pitwall/kunci/batas")
    async def batas(req: Request) -> Response:
        n = (await isi(req)).get("batas")
        if not isinstance(n, int) or isinstance(n, bool):
            return galat("key_batas", 422)
        inti.pakai.pakai_batas(n)
        inti.siar("status", inti.status())
        return JSONResponse(ringkas(True))

    pakai_key()


def siapkan_sertifikat() -> None:
    p = str(REPO / "backend")
    if p not in sys.path:
        sys.path.append(p)
    from app.sertifikat import pakai_sertifikat_windows  # type: ignore[import-not-found]
    pakai_sertifikat_windows()


async def _halangan(inti: Any) -> str:
    if inti.mode != "live" or not inti.hulu:
        return ""
    try:
        async with httpx.AsyncClient(timeout=2) as c:
            r = await c.get(f"http://{inti.st.hulu}/api/pitwall/kunci")
            return str(r.json().get("halangan") or "") if r.status_code == 200 else ""
    except (httpx.HTTPError, ValueError):
        return ""
