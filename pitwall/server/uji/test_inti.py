"""Uji inti, siaran, replay, dan aturan akses. Gemini selalu tiruan."""
import asyncio
import gzip
import json
import random

import httpx
import pytest

from server.aplikasi import asal_lokal, buat, dari_laptop
from server.beda import SAMA, beda, terapkan
from server.gemini import Kelebihan
from server.inti import Inti, Klien
from server.rekam import Perekam
from server.setelan import Setelan
from server.simulasi import Balapan


def test_beda_pulang_pergi():
    b = Balapan()
    a = b.snapshot()
    for _ in range(300):
        for _ in range(random.Random(1).randint(1, 9)):
            b.langkah(.3)
        c = json.loads(json.dumps(b.snapshot()))
        d = beda(a, c)
        assert (a if d is SAMA else terapkan(a, json.loads(json.dumps(d)))) == c
        a = c
    assert beda({"a": 1}, {"a": True}) == {"a": True}
    assert terapkan({"a": {"b": 1}}, beda({"a": {"b": 1}}, {"a": None})) == {"a": None}
    assert terapkan({"a": None}, beda({"a": None}, {"a": {"b": 1}})) == {"a": {"b": 1}}


class Jam:
    t = 0.0

    def __call__(self):
        return self.t


class PenulisTiruan:
    def __init__(self, hasil):
        self.hasil, self.n = hasil, 0

    def tulis(self, prompt):
        self.n += 1
        if isinstance(self.hasil, Exception):
            raise self.hasil
        return self.hasil


async def putar(tmp_path, penulis=None, benih=7, sampai=560, tiap=None, **ubah):
    """Satu balapan simulasi secepat mungkin lewat jam tiruan, dalam mode live supaya jalur Gemini terpakai."""
    st = Setelan(data=tmp_path, replay=tmp_path / "replay", mode="live", **ubah)
    jam, k = Jam(), Klien()
    inti = Inti(st, penulis, jam)
    asli = asyncio.sleep
    b, pesan = Balapan(benih), []
    k.perlu_utuh, panggilan = False, 0
    inti.klien.add(k)
    while b.fase == "balapan" and (sampai is None or b.t < sampai):
        for _ in range(3):
            b.langkah(.1)
        jam.t += .3
        inti.terima(b.snapshot())
        await asli(0)
        if tiap is not None:
            tiap(inti)
        if penulis is not None and penulis.n != panggilan:   # beri waktu utas penulis menyerahkan hasil
            panggilan, sebelum = penulis.n, inti.rapat
            for _ in range(80):   # sampai hasilnya sungguh tiba, supaya komputer yang sibuk tidak menggagalkan test
                await asli(.025)
                if inti.rapat is not sebelum:
                    break
        if inti.rapat and not inti.rapat.get("disiarkan") and jam.t > inti.sampai_rapat - 4:
            inti.mulai_radio(inti.rapat["id"])
        while not k.antre.empty():
            pesan.append(json.loads(k.antre.get_nowait()))
    for t in list(inti._tugas):
        t.cancel()
    return inti, pesan


def test_balapan_penuh_dengan_aturan(tmp_path):
    inti, pesan = asyncio.run(putar(tmp_path, sampai=None))
    jenis = [p["jenis"] for p in pesan]
    rapat = [p["isi"] for p in pesan if p["jenis"] == "rapat"]
    assert 3 <= len(rapat) <= 14 and all(r["sumber"] == "aturan" for r in rapat)
    assert {"langsung", "hitungan", "kejadian", "radio"} <= set(jenis)
    assert any(p["isi"]["asal"] == "otomatis" for p in pesan if p["jenis"] == "radio") and any(p["isi"]["asal"] == "rapat" for p in pesan if p["jenis"] == "radio")
    # berkas replay memutar ulang keadaan yang sama
    akhir = json.loads(json.dumps(inti.perekam.akhir))
    f = inti.perekam.simpan(tmp_path / "replay", nama="uji")
    r = json.loads(gzip.open(f, "rt", encoding="utf-8").read())
    s = None
    for _, d in r["bingkai"]:
        s = terapkan(s, d)
    sama = s == akhir   # dibandingkan di luar assert supaya pesan galat tidak merinci dua snapshot raksasa
    assert sama and len(r["rapat"]) == len(rapat) and f.stat().st_size < 4e6


SAH = {"baris": [{"agent": "strategi", "ucapan": "Kita tahan dulu.", "alasan": "Aman.", "data": []}, {"agent": "ban", "ucapan": "Setuju, ban masih enak.", "alasan": "Grip ada.", "data": []}], "keputusan": "Tahan.", "radio": "Tahan dulu, ban masih oke."}


def test_gemini_dipakai_sampai_batas_lalu_aturan(tmp_path):
    g = PenulisTiruan(SAH)
    _, pesan = asyncio.run(putar(tmp_path, g, batas_balapan=2))
    sumber = [p["isi"]["sumber"] for p in pesan if p["jenis"] == "rapat"]
    assert g.n == 2 and sumber[:2] == ["gemini", "gemini"] and set(sumber[2:]) == {"aturan"}


@pytest.mark.parametrize("hasil", [{**SAH, "radio": "Box lap 99."}, RuntimeError("putus"), ValueError("bukan json"), {"baris": "x"}])
def test_gemini_buruk_diganti_aturan(tmp_path, hasil):
    _, pesan = asyncio.run(putar(tmp_path, PenulisTiruan(hasil), sampai=420))
    sumber = [p["isi"]["sumber"] for p in pesan if p["jenis"] == "rapat"]
    assert sumber and set(sumber) == {"aturan"}


def test_429_mengistirahatkan_gemini(tmp_path):
    g = PenulisTiruan(Kelebihan("penuh"))
    inti, _ = asyncio.run(putar(tmp_path, g))
    assert g.n == 1 and inti.kuota.ringkas("x")["status"] == {"k": "kuota.penuh"}


def test_engineer_lama_didahulukan(tmp_path):
    inti = Inti(Setelan(data=tmp_path, replay=tmp_path))
    inti.snap = {"voice": {"ptt_pressed": True}}
    assert inti._engineer_sibuk()
    inti.snap = {"voice": {"ptt_pressed": False, "last_interaction": {"created_at": 0}}}
    assert not inti._engineer_sibuk()


def test_jawaban_ptt_menjadi_radio(tmp_path):
    inti, s = Inti(Setelan(data=tmp_path, replay=tmp_path, rekam=False), None, Jam()), Balapan().snapshot()
    s["voice"] = {"ptt_pressed": False, "last_interaction": None}
    s["session"]["weather_forecast"] = []   # tanpa kejadian yang memicu rapat
    inti.terima(s)
    s2 = {**s, "voice": {"ptt_pressed": False, "last_interaction": {"message_id": 4, "created_at": 9, "transcript": "Gap berapa?", "answer": "Gap 1,2."}}}
    inti.terima(s2)
    inti.terima(s2)
    assert [(r["asal"], r["teks"], r["tanya"]) for r in inti.radio] == [("ptt", "Gap 1,2.", "Gap berapa?")]


def test_klien_lambat_mendapat_keadaan_utuh(tmp_path):
    async def jalan():
        inti, k, jam = Inti(Setelan(data=tmp_path, replay=tmp_path, rekam=False), None, Jam()), Klien(), None
        jam = inti.jam
        k.perlu_utuh = False
        inti.klien.add(k)
        b = Balapan()
        for _ in range(400):
            b.langkah(.1)
            jam.t += .1
            inti.terima(b.snapshot())
        akhir = None
        while not k.antre.empty():
            akhir = json.loads(k.antre.get_nowait())
            if akhir["jenis"] == "utuh":
                return True
        return False
    assert asyncio.run(jalan())


def test_sambungan_pulih_mengirim_snapshot_utuh(tmp_path):
    """Browser menandai data sebagai putus saat hulu hilang, jadi setelah pulih tidak cukup dikirimi selisih."""
    async def jalan():
        inti, k, b = Inti(Setelan(data=tmp_path, replay=tmp_path, rekam=False), None, Jam()), Klien(), Balapan()
        k.perlu_utuh = False
        inti.klien.add(k)
        inti.aturan_status(hulu=True)
        for i in range(8):
            if i == 4:
                inti.aturan_status(hulu=False)
                inti.aturan_status(hulu=True)
                while not k.antre.empty():
                    k.antre.get_nowait()
            b.langkah(.1)
            inti.jam.t += .2
            inti.terima(b.snapshot())
        return [p["isi"] for p in (json.loads(k.antre.get_nowait()) for _ in range(k.antre.qsize())) if p["jenis"] == "langsung"]
    isi = asyncio.run(jalan())
    assert isi[0]["="]["connected"] is True and all("=" not in x for x in isi[1:])


def test_rekaman_pendek_tidak_disimpan(tmp_path):
    p = Perekam()
    p.bingkai(Balapan().snapshot(), 0)
    assert p.simpan(tmp_path) is None and not list(tmp_path.iterdir())


# ---------- akses ----------
def test_alamat():
    assert dari_laptop("127.0.0.1") and dari_laptop("::1") and dari_laptop("::ffff:127.0.0.1")
    assert not dari_laptop("192.168.1.7") and not dari_laptop(None) and not dari_laptop("contoh")
    assert asal_lokal(None) and asal_lokal("http://localhost:5180") and not asal_lokal("https://jahat.example") and not asal_lokal("http://localhost.jahat.example")


@pytest.mark.parametrize(("alamat", "asal", "kode"), [("127.0.0.1", None, 200), ("127.0.0.1", "https://jahat.example", 403), ("192.168.1.7", None, 403)])
def test_tulis_hanya_dari_laptop(tmp_path, alamat, asal, kode):
    async def jalan():
        app = buat(Setelan(data=tmp_path, replay=tmp_path, gemini="mati", mode="simulasi", hulu="127.0.0.1:9", web=tmp_path / "x"))
        async with app.router.lifespan_context(app), httpx.AsyncClient(transport=httpx.ASGITransport(app, client=(alamat, 5)), base_url="http://t") as c:
            h = {"origin": asal} if asal else {}
            a = await c.post("/pitwall/mode", json={"mode": "simulasi"}, headers=h)
            b = await c.put("/api/settings", json={}, headers=h)
            d = await c.get("/pitwall/status")
            e = await c.post("/api/pitwall/ucap", json={}, headers=h)
            return a.status_code, b.status_code, d.status_code, d.json()["boleh_tulis"], e.status_code
    a, b, d, tulis, e = asyncio.run(jalan())
    assert a == kode and b == (502 if kode == 200 else 403) and d == 200 and tulis == (alamat == "127.0.0.1") and e in (403, 404)


def test_keadaan_telemetri_menyala_lalu_gagal_lalu_siap(tmp_path):
    """Tulisan di layar harus membedakan sedang menyala, siap, dan gagal beserta sebabnya."""
    import socket

    import websockets

    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()

    async def jalan():
        app = buat(Setelan(data=tmp_path, replay=tmp_path, gemini="mati", mode="live", hulu=f"127.0.0.1:{port}", web=tmp_path / "x", batas_menyala=.3, rekam=False))

        async def baca(c):
            return (await c.get("/pitwall/status")).json()["telemetri"]
        async with app.router.lifespan_context(app), httpx.AsyncClient(transport=httpx.ASGITransport(app, client=("127.0.0.1", 5)), base_url="http://t") as c:
            hasil = [await baca(c)]
            for _ in range(80):
                await asyncio.sleep(.1)
                if (await baca(c))["keadaan"] == "gagal":
                    break
            hasil.append(await baca(c))
            await c.post("/pitwall/telemetri", json={"keadaan": "menyala", "sebab": "Dinyalakan lagi"})
            hasil.append(await baca(c))

            async def layani(ws):
                await asyncio.sleep(30)
            async with websockets.serve(layani, "127.0.0.1", port):
                for _ in range(80):
                    await asyncio.sleep(.1)
                    if (await baca(c))["keadaan"] == "siap":
                        break
                hasil.append(await baca(c))
                await c.post("/pitwall/telemetri", json={"keadaan": "gagal", "sebab": "terlambat"})   # masih tersambung: belum ditampilkan
                hasil.append(await baca(c))
            # sambungannya kini putus sesaat setelah kabar itu, jadi sebab dari aplikasi desktop yang tampil, bukan "sempat terputus"
            for _ in range(40):
                await asyncio.sleep(.1)
                if (await baca(c))["keadaan"] != "siap":
                    break
            hasil.append(await baca(c))
            tolak = (await c.post("/pitwall/telemetri", json={"keadaan": "aneh"})).status_code
            return hasil, tolak
    h, tolak = asyncio.run(jalan())
    assert h[0]["keadaan"] == "menyala"
    assert h[1]["keadaan"] == "gagal" and str(port) in str(h[1]["sebab"]["n"])
    assert h[2] == {"keadaan": "menyala", "sebab": "Dinyalakan lagi"}
    assert h[3] == h[4] == {"keadaan": "siap", "sebab": None} and tolak == 422
    assert h[5] == {"keadaan": "gagal", "sebab": "terlambat"}


def test_ganti_mode_bersamaan_hanya_menyisakan_satu_sumber(tmp_path):
    """Dua halaman mengganti mode pada saat yang sama; pembaca yang tertinggal pernah menandai simulasi sebagai terputus."""
    async def jalan():
        app = buat(Setelan(data=tmp_path, replay=tmp_path, gemini="mati", mode="live", hulu="127.0.0.1:9", web=tmp_path / "x"))
        async with app.router.lifespan_context(app), httpx.AsyncClient(transport=httpx.ASGITransport(app, client=("127.0.0.1", 5)), base_url="http://t") as c:
            for _ in range(2):
                await asyncio.gather(*(c.post("/pitwall/mode", json={"mode": m}) for m in ("live", "simulasi", "live", "live", "simulasi")))
            await asyncio.sleep(.3)
            return [t.get_coro().__name__ for t in asyncio.all_tasks() if t.get_coro().__name__ in ("baca_live", "baca_simulasi")], (await c.get("/pitwall/status")).json()
    sumber, st = asyncio.run(jalan())
    assert sumber == ["baca_simulasi"] and st["mode"] == "simulasi" and st["hulu"] is True
