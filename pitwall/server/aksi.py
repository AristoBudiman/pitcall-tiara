"""Pusat aksi: stream deck dan pintasan mengirim ke sini, layar garasi yang menjalankannya, dan keadaannya kembali ke semua pendengar.

Daftarnya satu untuk semua, di pitwall/aksi/daftar.json; nama dan penjelasannya di pitwall/bahasa. Server hanya meneruskan dan menyimpan keadaan terakhir dari layar.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, Response

from .bahasa import KATALOG, Bahasa, penyusun

logger = logging.getLogger(__name__)
DAFTAR: list[dict[str, Any]] = json.loads((Path(__file__).resolve().parents[1] / "aksi" / "daftar.json").read_text(encoding="utf-8"))
ID = {x["id"] for x in DAFTAR}
FASE = ("tekan", "tahan", "lepas")
TUNGGU = .07   # detik menunggu layar menjawab; balasan tetap dikirim setelahnya


def berbahasa(x: dict[str, Any], bahasa: str) -> dict[str, Any]:
    """Satu aksi dengan nama, kelompok, dan penjelasan dalam satu bahasa."""
    T = penyusun(bahasa)
    a, nama = f"aksi.{x['id']}", T(f"aksi.{x['id']}.nama")
    return {**x, "nama": nama, "kelompok": T(f"aksi_kelompok.{x['kelompok']}"), "penjelasan": T(f"{a}.penjelasan") if f"{a}.penjelasan" in KATALOG[bahasa] else T("aksi.buka_panel", nama=nama)}


class Pusat:
    def __init__(self, bahasa: Bahasa) -> None:
        self.bahasa = bahasa
        self.layar: list[WebSocket] = []            # yang terakhir tersambung yang menjalankan; desktop didahulukan
        self.desktop: set[WebSocket] = set()
        self.pendengar: set[asyncio.Queue[str]] = set()
        self.keadaan: dict[str, dict[str, Any]] = {}
        self._no = 0
        self._tunggu: dict[int, asyncio.Future[None]] = {}

    @property
    def hidup(self) -> bool:
        return bool(self.layar)

    def semua(self) -> dict[str, Any]:
        return {"hidup": self.hidup, "bahasa": self.bahasa.layar, "aksi": [{**berbahasa(x, self.bahasa.layar), "keadaan": self.keadaan.get(x["id"], KOSONG)} for x in DAFTAR]}

    def ganti_bahasa(self) -> None:
        """Nama tombol ikut berganti: daftar utuh dikirim lagi ke semua pendengar."""
        self.sebar({"jenis": "utuh", **self.semua()})

    def sebar(self, isi: dict[str, Any]) -> None:
        t = json.dumps(isi, ensure_ascii=False, separators=(",", ":"))
        for q in self.pendengar:
            if q.full():
                q.get_nowait()
            q.put_nowait(t)

    def terima_keadaan(self, isi: dict[str, Any]) -> None:
        baru = {k: v for k, v in isi.items() if k in ID and isinstance(v, dict) and self.keadaan.get(k) != v}
        if baru:
            self.keadaan.update(baru)
            self.sebar({"jenis": "keadaan", "hidup": self.hidup, "isi": baru})

    async def jalankan(self, ident: str, fase: str = "tekan") -> bool | None:
        """True bila layar menjalankannya dalam batas tunggu, False bila sudah dikirim tetapi belum dijawab, None bila tidak ada layar."""
        if not self.layar:
            return None
        self._no += 1
        no, janji = self._no, asyncio.get_running_loop().create_future()
        self._tunggu[no] = janji
        try:
            for ws in sorted(self.layar, key=lambda w: w in self.desktop, reverse=True):
                try:
                    await ws.send_text(json.dumps({"jenis": "aksi", "id": ident, "fase": fase, "no": no}))
                    break
                except (RuntimeError, WebSocketDisconnect):
                    continue
            else:
                return None
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(janji, TUNGGU)
                return True
            return False
        finally:
            self._tunggu.pop(no, None)

    def selesai(self, no: Any) -> None:
        if (f := self._tunggu.get(no)) is not None and not f.done():
            f.set_result(None)


KOSONG = {"aktif": False, "tersedia": False, "teks": "", "tingkat": 0}


def pasang(app: FastAPI, dari_laptop: Any, asal_lokal: Any, bahasa: Bahasa, galat: Any) -> Pusat:
    pusat = Pusat(bahasa)
    app.state.aksi = pusat

    def ditolak(host: str | None, header: Any) -> bool:
        # Host diperiksa juga: halaman lain tidak bisa menyamar lewat nama domain yang diarahkan ke komputer ini
        nama = (header.get("host") or "").rsplit(":", 1)[0].strip("[]")
        return not dari_laptop(host) or not asal_lokal(header.get("origin")) or nama not in ("127.0.0.1", "localhost", "::1", "t", "testserver")

    @app.get("/pitwall/aksi")
    async def daftar(req: Request) -> Response:
        if ditolak(req.client.host if req.client else None, req.headers):
            return galat("hanya_laptop", 403)
        return JSONResponse(pusat.semua())

    @app.post("/pitwall/aksi/{ident}")
    async def jalankan(ident: str, req: Request) -> Response:
        if ditolak(req.client.host if req.client else None, req.headers):
            return galat("hanya_laptop", 403)
        fase = req.query_params.get("fase", "tekan")
        if ident not in ID:
            return galat("aksi_asing", 404, id=ident)
        if fase not in FASE:
            return galat("fase", 422)
        r = await pusat.jalankan(ident, fase)
        if r is None:
            return galat("garasi_tutup", 409)
        return JSONResponse({"ok": True, "id": ident, "selesai": r, "keadaan": pusat.keadaan.get(ident, KOSONG)})

    @app.websocket("/ws/aksi")
    async def kanal(ws: WebSocket) -> None:
        if ditolak(ws.client.host if ws.client else None, ws.headers):
            await ws.close(4403)
            return
        await ws.accept()
        if ws.query_params.get("peran") == "layar":
            pusat.layar.insert(0, ws)
            if ws.query_params.get("desktop"):
                pusat.desktop.add(ws)
            pusat.sebar({"jenis": "keadaan", "hidup": True, "isi": {}})
            try:
                while True:
                    m = json.loads(await ws.receive_text())
                    if m.get("jenis") == "keadaan" and isinstance(m.get("isi"), dict):
                        pusat.terima_keadaan(m["isi"])
                    elif m.get("jenis") == "selesai":
                        pusat.selesai(m.get("no"))
            except (WebSocketDisconnect, RuntimeError, ValueError):
                pass
            finally:
                pusat.layar.remove(ws)
                pusat.desktop.discard(ws)
                if not pusat.layar:
                    pusat.keadaan.clear()
                    pusat.sebar({"jenis": "keadaan", "hidup": False, "isi": {}})
            return
        q: asyncio.Queue[str] = asyncio.Queue(maxsize=200)
        q.put_nowait(json.dumps({"jenis": "utuh", **pusat.semua()}, ensure_ascii=False))
        pusat.pendengar.add(q)

        async def dengar() -> None:   # stream deck boleh menekan lewat kanal yang sama
            while True:
                m = json.loads(await ws.receive_text())
                if m.get("aksi") in ID and m.get("fase", "tekan") in FASE:
                    r = await pusat.jalankan(m["aksi"], m.get("fase", "tekan"))
                    q.put_nowait(json.dumps({"jenis": "balasan", "id": m["aksi"], "ok": r is not None}))

        async def kirim() -> None:
            while True:
                await ws.send_text(await q.get())
        t = [asyncio.create_task(dengar()), asyncio.create_task(kirim())]
        try:
            await asyncio.wait(t, return_when=asyncio.FIRST_COMPLETED)
        finally:
            pusat.pendengar.discard(q)
            for x in t:
                x.cancel()
            for x in t:
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await x
            with contextlib.suppress(RuntimeError, WebSocketDisconnect):
                await ws.close()
    return pusat
