"""Unduhan pengenal ucapan dan pencarian tombol setir, dengan server unduhan dan aplikasi telemetri tiruan."""
import asyncio
import hashlib
import io

import httpx
import pytest

from server.aplikasi import buat
from server.bahan import NAMA, ambil
from server.setelan import Setelan

ISI = {"config.json": b"{}", "model.bin": b"x" * 700_000}


@pytest.fixture
def asal(monkeypatch, tmp_path):
    """Sumber unduhan berupa folder: antivirus di sebagian komputer menahan HTTP lokal milik Python, jadi hasilnya tidak menentu."""
    f = tmp_path / "asal"
    f.mkdir()
    for n, b in ISI.items():
        (f / n).write_bytes(b)
    monkeypatch.setenv("PITWALL_BAHAN_ASAL", f.as_uri() + "/")
    monkeypatch.setitem(ambil.DAFTAR, NAMA, {"asal": "x", "berkas": [{"nama": n, "dari": n, "ukuran": len(b), "sha256": hashlib.sha256(b).hexdigest()} for n, b in ISI.items()]})
    return f


def klien(tmp_path, **a):
    st = Setelan(data=tmp_path / "data", replay=tmp_path / "replay", mode="simulasi", hulu="127.0.0.1:9", web=tmp_path / "x", config_lama=tmp_path / "config.toml", gemini="mati", **a)
    return httpx.AsyncClient(transport=httpx.ASGITransport(buat(st), client=("127.0.0.1", 5)), base_url="http://t")


async def tunggu(c):
    for _ in range(100):
        p = (await c.get("/pitwall/pemasangan")).json()["pengenal"]
        if p["keadaan"] != "unduh":
            return p
        await asyncio.sleep(.05)
    raise AssertionError("unduhan tidak selesai")


def test_unduh_sampai_ada(tmp_path, asal):
    async def f():
        async with klien(tmp_path, model=str(tmp_path / "model"), pemasangan="terpasang", versi="9.9.9") as c:
            x = (await c.get("/pitwall/pemasangan")).json()
            assert x["versi"] == "9.9.9" and x["terpasang"] and x["pengenal"]["keadaan"] == "belum" and x["pengenal"]["ukuran"] == 700_002
            await c.post("/pitwall/pemasangan/pengenal")
            assert (await tunggu(c))["keadaan"] == "ada"
            assert (tmp_path / "model" / NAMA / "model.bin").read_bytes() == ISI["model.bin"]
    asyncio.run(f())


def test_berkas_yang_diubah_ditolak(tmp_path, asal):
    (asal / "model.bin").write_bytes(b"y" * 700_000)

    async def f():
        async with klien(tmp_path, model=str(tmp_path / "model")) as c:
            await c.post("/pitwall/pemasangan/pengenal")
            p = await tunggu(c)
            assert p["keadaan"] == "gagal" and p["sebab"]["k"] == "galat.unduh_rusak"
            assert not (tmp_path / "model" / NAMA / "model.bin").exists()
    asyncio.run(f())


def test_tanpa_internet_ada_sebabnya(tmp_path, asal, monkeypatch):
    monkeypatch.setenv("PITWALL_BAHAN_ASAL", "http://127.0.0.1:9/")

    async def f():
        async with klien(tmp_path, model=str(tmp_path / "model")) as c:
            await c.post("/pitwall/pemasangan/pengenal")
            p = await tunggu(c)
            assert p["keadaan"] == "gagal" and p["sebab"]["k"] == "galat.unduh_sambungan"
    asyncio.run(f())


def test_versi_folder_tanpa_unduhan_dan_versi_dari_paket(tmp_path):
    async def f():
        async with klien(tmp_path) as c:
            x = (await c.get("/pitwall/pemasangan")).json()
            assert x["pengenal"] is None and not x["terpasang"] and x["versi"][0].isdigit()
            assert (await c.post("/pitwall/pemasangan/pengenal")).status_code == 404
            assert (await c.post("/pitwall/pemasangan/setir")).status_code == 502
    asyncio.run(f())


def test_setelan_suara_windows_hanya_satu_alamat(tmp_path, monkeypatch):
    from server import bahan
    dibuka = []
    monkeypatch.setattr(bahan, "buka_windows", dibuka.append)

    async def f():
        async with klien(tmp_path) as c:
            assert (await c.post("/pitwall/pemasangan/suara/buka", json={"alamat": "calc.exe"})).json() == {"dibuka": True}
            assert dibuka == ["ms-settings:speech"]
            x = await c.get("/pitwall/pemasangan/suara")
            assert x.status_code == 502 and x.json()["pesan"]["k"] == "galat.telemetri_mati"

            def gagal(_):
                raise OSError
            monkeypatch.setattr(bahan, "buka_windows", gagal)
            assert (await c.post("/pitwall/pemasangan/suara/buka")).json()["pesan"]["k"] == "galat.speech_gagal"
        async with httpx.AsyncClient(transport=httpx.ASGITransport(c._transport.app, client=("192.168.1.7", 5)), base_url="http://t") as hp:
            assert (await hp.post("/pitwall/pemasangan/suara/buka")).status_code == 403
    asyncio.run(f())
    assert len(dibuka) == 1


def test_sambungan_putus_dilanjutkan(tmp_path, asal, monkeypatch):
    diminta = []

    class Jawab(io.BytesIO):
        status = 206

        def read(self, n=-1):
            if not (x := super().read(n)) and len(diminta) < 3:
                raise ConnectionResetError
            return x

    def buka(r, timeout):
        n = int((r.get_header("Range") or "bytes=0-")[6:-1])
        diminta.append(n)
        b = ISI[r.full_url.rsplit("/", 1)[-1]]
        x = Jawab(b[n:n + 300_000])
        x.status = 206 if n else 200
        return x
    monkeypatch.setattr(ambil.urllib.request, "urlopen", buka)
    monkeypatch.setattr(ambil.time, "sleep", lambda _: None)
    monkeypatch.setitem(ambil.DAFTAR, NAMA, {"asal": "x", "berkas": ambil.DAFTAR[NAMA]["berkas"][1:]})
    maju = []
    ambil.ambil(NAMA, tmp_path / "m", maju=maju.append)
    assert (tmp_path / "m" / "model.bin").read_bytes() == ISI["model.bin"]
    assert diminta == [0, 300_000, 600_000] and maju == sorted(maju) and maju[-1] == 700_000


def test_tautan_kosong_tidak_ditampilkan(tmp_path):
    from server.bahan import tautan
    assert tautan() == {k: v for k, v in tautan().items() if v.startswith("https://")}
    f = tmp_path / "tautan.json"
    assert tautan(f) == {}
    f.write_text('{"dukung": "https://trakteer.id/contoh", "toko": "", "lain": "javascript:x"}', encoding="utf-8")
    assert tautan(f) == {"dukung": "https://trakteer.id/contoh"}
