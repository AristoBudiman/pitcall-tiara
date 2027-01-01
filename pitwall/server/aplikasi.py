"""Server pit wall: siaran ke browser, penerusan ke aplikasi lama, dan berkas web. Jalankan: python -m server"""
from __future__ import annotations

import asyncio
import contextlib
import ipaddress
import json
import logging
from collections.abc import AsyncIterator
from typing import Any
from urllib.parse import urlsplit

import httpx
import websockets
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from .aksi import pasang as pasang_aksi
from .bahan import pasang as pasang_bahan
from .bahasa import adalah_pesan, pesan
from .gemini import Penulis
from .inti import Inti, Klien
from .jaringan import Pintu
from .kunci import pasang as pasang_kunci
from .pro import pasang as pasang_pro
from .rekaman import pasang as pasang_rekaman
from .setelan import Setelan
from .simulasi import Balapan
from .tersimpan import Tersimpan

logger = logging.getLogger(__name__)
BACA = {"GET", "HEAD", "OPTIONS"}
LEWAT = {"connection", "keep-alive", "transfer-encoding", "upgrade", "host", "content-length", "content-encoding", "te", "trailer", "proxy-authorization", "proxy-authenticate"}


def dari_laptop(host: str | None) -> bool:
    try:
        a = ipaddress.ip_address(host or "")
    except ValueError:
        return False
    return a.is_loopback or bool(getattr(a, "ipv4_mapped", None) and a.ipv4_mapped.is_loopback)


def asal_lokal(origin: str | None) -> bool:
    """Halaman web lain di browser yang sama tidak boleh menulis lewat server ini."""
    return origin is None or (urlsplit(origin).hostname or "") in ("localhost", "127.0.0.1", "::1")


async def baca_live(inti: Inti) -> None:
    """Klien /ws/live aplikasi lama. Menyambung ulang selamanya dengan jeda yang tumbuh sampai 5 detik."""
    jeda, putus = .5, inti.jam()
    inti.kabar_telemetri("menyala")
    while True:
        sebab = pesan("telemetri.tak_menjawab", alamat=inti.st.hulu)
        try:
            async with websockets.connect(f"ws://{inti.st.hulu}/ws/live", max_size=2**23, open_timeout=3, ping_interval=10, ping_timeout=10) as ws:
                inti.telemetri = {"keadaan": "siap", "sebab": None}
                inti.aturan_status(hulu=True)
                jeda = .5
                inti._jalankan(inti.kabari_bahasa())
                if inti.bisu:
                    inti._jalankan(inti.bisukan(True))   # aplikasi telemetri baru menyala lagi, volumenya kembali penuh
                with contextlib.suppress(httpx.HTTPError, ValueError):
                    async with httpx.AsyncClient(timeout=3) as c:
                        r = await c.get(f"http://{inti.st.hulu}/api/config/thresholds")
                        if r.status_code == 200:
                            inti.ambang = r.json()
                            inti.siar("ambang", inti.ambang)
                async for t in ws:
                    try:
                        inti.terima(json.loads(t))
                    except (KeyError, TypeError, ValueError):
                        logger.exception("Snapshot dilewati")
        except TimeoutError:
            sebab = pesan("telemetri.macet", alamat=inti.st.hulu)
        except websockets.InvalidStatus as e:
            sebab = pesan("telemetri.port_lain", port=inti.st.hulu.rsplit(":", 1)[-1], kode=e.response.status_code)
        except (OSError, websockets.WebSocketException):
            pass
        if inti.hulu:
            logger.info("Aplikasi telemetri terputus; mencoba lagi")
            putus = inti.jam()
            if inti.telemetri["keadaan"] == "siap":   # aplikasi desktop bisa lebih dulu tahu sebabnya
                t, k, s = inti.kabar_tunda or (-99.0, "", None)
                inti.telemetri = {"keadaan": k, "sebab": s} if inti.jam() - t < 5 else {"keadaan": "menyala", "sebab": pesan("telemetri.terputus")}
            inti.kabar_tunda = None
            inti.aturan_status(hulu=False)
        elif inti.telemetri["keadaan"] != "gagal" and inti.jam() - putus > inti.st.batas_menyala:
            inti.kabar_telemetri("gagal", sebab)
        await asyncio.sleep(jeda)
        jeda = min(5, jeda * 1.6)


async def baca_simulasi(inti: Inti) -> None:
    b, dt = Balapan(), .05
    inti.aturan_status(hulu=True)
    loop = asyncio.get_running_loop()
    n = loop.time()
    while True:
        for _ in range(max(1, round(inti.st.kecepatan_simulasi))):
            b.langkah(dt)
        inti.terima(b.snapshot())
        n = max(n + dt, loop.time() - .5)
        await asyncio.sleep(max(0, n - loop.time()))


def buat(st: Setelan | None = None, penulis: Penulis | None = None) -> FastAPI:
    st = st or Setelan.dari_lingkungan()
    inti = Inti(st, penulis)
    sumber: dict[str, asyncio.Task[None]] = {}
    tersimpan = Tersimpan(st.config_lama)

    giliran = asyncio.Lock()   # dua halaman bisa mengganti mode bersamaan; hanya boleh ada satu sumber

    async def pakai_sumber(mode: str) -> None:
        async with giliran:
            if (t := sumber.pop("kini", None)) is not None:
                t.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await t
            inti.ganti_mode(mode)
            sumber["kini"] = asyncio.create_task(baca_live(inti) if mode == "live" else baca_simulasi(inti))

    @contextlib.asynccontextmanager
    async def hidup(app: FastAPI) -> AsyncIterator[None]:
        # Windows baru menyerah setelah 2 detik pada port lokal yang tertutup; yang hidup menjawab dalam hitungan milidetik
        app.state.http = httpx.AsyncClient(base_url=f"http://{st.hulu}", timeout=httpx.Timeout(30, connect=0.5))
        inti.pulihkan_rekaman()
        await pakai_sumber(st.mode)
        panas = asyncio.create_task(tersimpan.siapkan())
        yield
        panas.cancel()
        sumber["kini"].cancel()
        inti.tutup_rekaman()
        await asyncio.to_thread(inti.tunggu_arsip)
        await pintu.tutup()
        await app.state.http.aclose()
        await tersimpan.tutup()

    app = FastAPI(title="PitCall", lifespan=hidup, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.inti = inti

    def galat(kunci: str, kode: int, **n: Any) -> JSONResponse:
        """detail: kalimat dalam bahasa layar, untuk stream deck dan catatan. pesan: kunci dan nilainya, untuk web."""
        p = pesan(f"galat.{kunci}", **n)
        return JSONResponse({"detail": inti.bahasa.tulis(p), "pesan": p}, kode)

    pintu = Pintu(app, st.port, st.host == "0.0.0.0")

    @app.middleware("http")
    async def pagar(req: Request, lanjut: Any) -> Response:
        if req.method not in BACA and not (dari_laptop(req.client.host if req.client else None) and asal_lokal(req.headers.get("origin"))):
            return galat("hanya_lihat", 403)
        return await lanjut(req)

    @app.get("/pitwall/status")
    async def status(req: Request) -> dict[str, Any]:
        return {**inti.status(), "suara": st.ucap, "pemasangan": st.pemasangan, "bisu": inti.bisu, "jaringan": pintu.ringkas(), "boleh_tulis": dari_laptop(req.client.host if req.client else None)}

    @app.post("/pitwall/mode")
    async def mode(req: Request) -> Response:
        m = (await req.json()).get("mode")
        if m not in ("live", "simulasi"):
            return galat("mode_asing", 422)
        await pakai_sumber(m)
        return JSONResponse(inti.status())

    @app.post("/pitwall/setelan")
    async def setelan(req: Request) -> Response:
        """Suara, bahasa, dan akses dari HP, tanpa memulai ulang. Pagar di atas sudah memastikan hanya laptop yang bisa."""
        m = await req.json()
        if isinstance(m.get("suara"), bool):
            st.ucap = m["suara"]
        if "bahasa" in m or "bahasa_kru" in m or "suara_kru" in m:
            if await inti.ganti_bahasa(m.get("bahasa"), m.get("bahasa_kru"), m.get("suara_kru")):
                pusat.ganti_bahasa()
        gagal = None
        if isinstance(m.get("jaringan"), bool):
            if m["jaringan"]:
                gagal = await pintu.buka()
            else:
                await pintu.tutup()
        return JSONResponse({"suara": st.ucap, "jaringan": pintu.ringkas(), "pesan": gagal, "bahasa": inti.bahasa.ringkas()})

    @app.post("/pitwall/telemetri")
    async def telemetri(req: Request) -> Response:
        """Aplikasi desktop tahu lebih dulu bila prosesnya mati, sedang dinyalakan lagi, atau menyerah."""
        m = await req.json()
        if m.get("keadaan") not in ("menyala", "gagal"):
            return galat("keadaan_asing", 422)
        s = m.get("sebab")
        s = s if adalah_pesan(s) else str(s or "")[:200] or None
        if inti.hulu:   # prosesnya sudah mati, tetapi sambungannya belum terasa putus di sini: dipakai begitu terasa
            inti.kabar_tunda = (inti.jam(), m["keadaan"], s)
        else:
            inti.kabar_telemetri(m["keadaan"], s)
        return JSONResponse(inti.status())

    pasang_kunci(app, inti, dari_laptop, galat, tetap=penulis is not None)
    pasang_rekaman(app, inti, galat)
    pasang_bahan(app, inti, galat)
    pasang_pro(app, st.data, st.config_lama, galat)
    pusat = pasang_aksi(app, dari_laptop, asal_lokal, inti.bahasa, galat)

    @app.post("/pitwall/ucap")
    async def ucap(req: Request) -> Response:
        """Ringkasan dan ulangan dari layar, diucapkan lewat antrean suara aplikasi telemetri. Tidak memakai Gemini."""
        m = await req.json()
        x = m.get("teks")
        x = [y if adalah_pesan(y) else str(y) for y in x] if isinstance(x, list) else x if adalah_pesan(x) else str(x or "").strip()[:200]
        if isinstance(x, list):   # beberapa kalimat, disusun dalam bahasa kru
            x = " ".join(inti.bahasa.ucap(y) for y in x)
        return JSONResponse({"terdengar": bool(x) and await inti.suarakan(x, "aksi", m.get("bahasa"))})

    @app.post("/pitwall/bisu")
    async def bisu(req: Request) -> Response:
        """Membisukan suara sementara. Setelan volume di config.toml tidak disentuh."""
        await inti.bisukan(bool((await req.json()).get("bisu")))
        return JSONResponse({"bisu": inti.bisu})

    @app.get("/pitwall/replay")
    async def replay() -> list[dict[str, Any]]:
        return inti.daftar_replay()

    @app.get("/pitwall/replay/{nama}")
    async def replay_berkas(nama: str) -> Response:
        if nama not in {x["nama"] for x in inti.daftar_replay()}:
            return galat("replay_kosong", 404)
        return FileResponse(st.replay / nama, media_type="application/octet-stream")

    @app.websocket("/ws/pitwall")
    async def kanal(ws: WebSocket) -> None:
        if not asal_lokal(ws.headers.get("origin")) and (urlsplit(ws.headers.get("origin") or "").netloc != ws.headers.get("host")):
            await ws.close(4403)
            return
        await ws.accept()
        k, laptop = Klien(), dari_laptop(ws.client.host if ws.client else None)
        k.perlu_utuh = False
        k.antre.put_nowait(inti.utuh())
        inti.klien.add(k)

        async def dengar() -> None:
            while True:
                m = json.loads(await ws.receive_text())
                if laptop and m.get("jenis") == "radio_mulai":
                    inti.mulai_radio(str(m.get("id")))

        async def kirim() -> None:
            while True:
                await ws.send_text(await k.antre.get())
        t = [asyncio.create_task(dengar()), asyncio.create_task(kirim())]
        try:
            await asyncio.wait(t, return_when=asyncio.FIRST_COMPLETED)
        finally:
            inti.klien.discard(k)
            for x in t:
                x.cancel()
            for x in t:
                with contextlib.suppress(asyncio.CancelledError, WebSocketDisconnect, RuntimeError, ValueError, Exception):
                    await x
            with contextlib.suppress(RuntimeError, WebSocketDisconnect):   # halaman biasanya sudah pergi lebih dulu
                await ws.close()

    @app.websocket("/ws/live")
    async def terusan(ws: WebSocket) -> None:
        """Penerusan apa adanya untuk alat yang masih memakai kanal lama."""
        await ws.accept()
        with contextlib.suppress(OSError, websockets.WebSocketException, WebSocketDisconnect, RuntimeError):
            async with websockets.connect(f"ws://{st.hulu}/ws/live", max_size=2**23, open_timeout=3) as h:
                async for t in h:
                    await ws.send_text(t if isinstance(t, str) else t.decode())
        with contextlib.suppress(RuntimeError, WebSocketDisconnect):
            await ws.close()

    @app.api_route("/api/{jalur:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
    async def penerusan(jalur: str, req: Request) -> Response:
        if jalur.startswith("pitwall/"):   # endpoint ucapan hanya untuk server ini, bukan untuk browser
            return galat("tak_diteruskan", 404)
        try:
            r = await app.state.http.request(req.method, f"/api/{jalur}", params=req.query_params, content=await req.body(), headers={k: v for k, v in req.headers.items() if k.lower() not in LEWAT | {"origin", "accept-encoding"}})
        except httpx.HTTPError:
            # aplikasi telemetri mati: lap dan pengaturan yang sudah tersimpan tetap bisa dibaca, tetapi tidak diubah
            r = await tersimpan.jawab(jalur, req.query_params) if req.method == "GET" else None
            if r is None:
                return galat("telemetri_mati", 502)
            return Response(r.content, r.status_code, {"content-type": "application/json", "x-pitwall-sumber": "tersimpan"})
        await tersimpan.tutup()
        return Response(r.content, r.status_code, {k: v for k, v in r.headers.items() if k.lower() not in LEWAT})

    if st.web.exists():
        app.mount("/", StaticFiles(directory=st.web, html=True), name="web")
    return app
