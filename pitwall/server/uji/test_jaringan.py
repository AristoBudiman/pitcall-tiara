"""Suara dan akses HP diubah tanpa memulai ulang server. LAN diganti 127.0.0.2 supaya firewall tidak ikut campur."""
import asyncio
import socket

import httpx
import pytest
import uvicorn

from server.aplikasi import buat
from server.setelan import Setelan


def port_kosong() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_buka_tutup_dan_hanya_melihat(tmp_path, monkeypatch):
    monkeypatch.setenv("PITWALL_ALAMAT_LAN", "127.0.0.2")
    port = port_kosong()

    async def jalan():
        app = buat(Setelan(port=port, data=tmp_path, replay=tmp_path, mode="simulasi", gemini="mati", rekam=False, hulu="127.0.0.1:9", config_lama=tmp_path / "tidak.toml"))
        u = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="critical", timeout_graceful_shutdown=1))
        t = asyncio.create_task(u.serve())
        while not u.started:
            await asyncio.sleep(.05)
        async with httpx.AsyncClient(timeout=5) as c:
            a, hp = f"http://127.0.0.1:{port}/pitwall", f"http://127.0.0.2:{port}/pitwall"
            s = (await c.get(f"{a}/status")).json()
            assert s["suara"] is False and s["jaringan"]["nyala"] is False
            with pytest.raises(httpx.ConnectError):
                await c.get(f"{hp}/status")
            for _ in range(2):   # dibuka dan ditutup dua kali
                x = (await c.post(f"{a}/setelan", json={"jaringan": True, "suara": True})).json()
                assert x["pesan"] is None and x["suara"] and x["jaringan"]["alamat"] == f"http://127.0.0.2:{port}/"
                await asyncio.sleep(.2)
                assert (await c.get(f"{hp}/status")).json()["mode"] == "simulasi"
                x = (await c.post(f"{a}/setelan", json={"jaringan": False})).json()
                assert not x["jaringan"]["nyala"] and x["suara"]
            assert (await c.post(f"{a}/setelan", json={"suara": False}, headers={"origin": "http://192.168.1.9:8100"})).status_code == 403
            assert (await c.get(f"{a}/status")).json()["suara"] is True
        u.should_exit = True
        await asyncio.wait_for(t, 8)
    asyncio.run(jalan())


def test_tanpa_jaringan_menyebut_sebab(tmp_path, monkeypatch):
    from server import jaringan
    monkeypatch.setattr(jaringan, "alamat_lan", lambda: None)
    p = jaringan.Pintu(None, 1, False)
    assert asyncio.run(p.buka()) == {"k": "jaringan.tanpa_wifi"} and not p.ringkas()["nyala"]
