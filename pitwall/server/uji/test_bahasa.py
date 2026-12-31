"""Katalog lengkap di semua bahasa, penyusun Python dan TypeScript sama persis, dan bahasa bisa diganti saat sesi berjalan."""
import asyncio
import json
import re
import subprocess

import httpx
import pytest

from server import bahasa as modul
from server.aplikasi import buat
from server.bahasa import KATALOG, UTAMA, Bahasa, penyusun, pesan, susun
from server.setelan import AKAR, Setelan

FOLDER = AKAR / "bahasa"
CONTOH = json.loads((FOLDER / "contoh.json").read_text(encoding="utf-8"))
LAIN = [b for b in KATALOG if b != UTAMA]


@pytest.mark.parametrize("b", LAIN)
def test_kunci_lengkap_di_semua_bahasa(b):
    # kalimat khusus suara (#ucap) boleh ada di satu bahasa saja; kunci dasarnya tidak
    a, c = ({k for k in KATALOG[x] if not k.endswith("#ucap")} for x in (UTAMA, b))
    assert not a - c, f"belum ada di {b}.json: {sorted(a - c)[:20]}"
    assert not c - a, f"belum ada di {UTAMA}.json: {sorted(c - a)[:20]}"
    assert all(k.removesuffix("#ucap") in KATALOG[b] for k in KATALOG[b])


@pytest.mark.parametrize("b", LAIN)
def test_nilai_yang_dipakai_sama(b):
    beda = {k: susun.nama_nilai(KATALOG[UTAMA][k]) ^ susun.nama_nilai(v) for k, v in KATALOG[b].items() if k in KATALOG[UTAMA]}
    assert not {k: v for k, v in beda.items() if v}


@pytest.mark.parametrize("b", KATALOG)
def test_pola_sah(b):
    for k, v in KATALOG[b].items():
        assert v.strip() and v.count("{") == v.count("}"), k
        for s in re.findall(r"@(\w+)", " ".join(re.findall(r"\{[^{}]*\}", v))):
            assert any(q.startswith(s + ".") for q in KATALOG[b]), f"{k} memakai daftar {s} yang tidak ada"
        for x in re.findall(r"\{\w+, (?:plural|select), ", v):
            assert "other {" in v, k


def test_penyusun_python_dan_typescript_sama():
    skrip = "const {penyusun,ratakan,semu}=await import(process.argv[1]);const B=JSON.parse(require('fs').readFileSync(0,'utf8'));" \
            "console.log(JSON.stringify(Object.fromEntries(Object.entries(B.katalog).map(([b,k])=>[b,B.contoh.map((c)=>penyusun({...k,uji:c.pola})('uji',c.n))]))))"
    r = subprocess.run(["node", "--no-warnings", "-e", f"(async()=>{{{skrip}}})()", (AKAR / "web/src/bahasa/susun.ts").as_uri()], input=json.dumps({"katalog": KATALOG, "contoh": CONTOH}), capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr[-800:]
    ts = json.loads(r.stdout)
    for b in KATALOG:
        T = susun.Penyusun(b)
        for i, c in enumerate(CONTOH):
            py = T._bagian(susun._urai(c["pola"]), c["n"], None)
            assert py == c[b] == ts[b][i], (b, c["pola"], py, ts[b][i])


def test_pilihan_tersimpan_dan_bawaan(tmp_path, monkeypatch):
    monkeypatch.setattr(modul, "bahasa_windows", lambda: "en")
    baru = Bahasa(tmp_path)
    assert (baru.pilih, baru.layar, baru.kru) == ("otomatis", "en", "en")
    assert baru.ganti("id") and not baru.ganti("id") and not baru.ganti("klingon", "x")
    assert baru.ganti(kru="en") and Bahasa(tmp_path).ringkas() == {"pilih": "id", "layar": "id", "pilih_kru": "en", "kru": "en", "windows": "en", "suara": "en-GB-OliverNeural"}
    assert baru.ganti(suara="en-US-AndrewNeural") and Bahasa(tmp_path).suara["en"] == "en-US-AndrewNeural" and not baru.ganti(suara="id-ID-ArdiNeural")
    lama = tmp_path / "lama"
    (lama / "replay").mkdir(parents=True)
    (lama / "replay" / "x.json.gz").write_bytes(b"")
    assert Bahasa(lama).layar == "id", "pemakai lama tetap Indonesia"
    (tmp_path / "bahasa.json").write_text("{rusak", encoding="utf-8")
    assert Bahasa(tmp_path).pilih == "otomatis"


def test_ganti_bahasa_saat_sesi_berjalan(tmp_path):
    """Tanpa memutus sesi: hitungan, radio, dan perekam jalan terus; semua layar diberi tahu; nama tombol stream deck ikut."""
    async def jalan():
        app = buat(Setelan(data=tmp_path, replay=tmp_path, gemini="mati", mode="simulasi", hulu="127.0.0.1:9", web=tmp_path / "x", rekam=False, kecepatan_simulasi=20))
        from server.inti import Klien
        async with app.router.lifespan_context(app), httpx.AsyncClient(transport=httpx.ASGITransport(app, client=("127.0.0.1", 5)), base_url="http://t") as c, httpx.AsyncClient(transport=httpx.ASGITransport(app, client=("192.168.1.7", 5)), base_url="http://t") as hp:
            inti, k = app.state.inti, Klien()
            k.perlu_utuh = False
            inti.klien.add(k)
            await asyncio.sleep(1.2)
            uid, a, tugas = inti.uid, inti.hitungan["arti"]["jawab"][0]["jawab"], len(inti.kejadian)
            assert "k" in a and uid and tugas >= 0
            x = (await c.post("/pitwall/setelan", json={"bahasa": "en"})).json()
            assert x["bahasa"]["layar"] == x["bahasa"]["kru"] == "en" and inti.uid == uid and inti.hitungan is not None
            kabar = [json.loads(k.antre.get_nowait()) for _ in range(k.antre.qsize())]
            assert [m["isi"]["bahasa"]["layar"] for m in kabar if m["jenis"] == "status"][-1] == "en"
            assert not any(m["jenis"] == "utuh" for m in kabar), "sambungannya tidak diulang"
            d = (await c.get("/pitwall/aksi")).json()
            assert d["bahasa"] == "en" and next(y for y in d["aksi"] if y["id"] == "cuaca")["nama"] == "Weather"
            assert (await c.post("/pitwall/aksi/cuaca")).json()["detail"].startswith("The garage is not open")
            assert (await hp.post("/pitwall/setelan", json={"bahasa": "id"})).json()["pesan"] == {"k": "galat.hanya_lihat"}
            assert (await hp.get("/pitwall/status")).json()["bahasa"]["layar"] == "en", "berlaku juga untuk HP"
            x = (await c.post("/pitwall/setelan", json={"bahasa": "id", "bahasa_kru": "en"})).json()["bahasa"]
            assert (x["layar"], x["kru"]) == ("id", "en")
    asyncio.run(jalan())


def test_suara_memakai_bahasa_kru(tmp_path, monkeypatch):
    from server.inti import Inti
    inti = Inti(Setelan(data=tmp_path, replay=tmp_path, ucap=True, bahasa="id"))
    inti.hulu, terkirim = True, []

    async def pintu(jalur, isi):
        terkirim.append((jalur, isi))
        return True
    monkeypatch.setattr(inti, "_pintu_lama", pintu)

    async def jalan():
        await inti.suarakan(pesan("rapat.bbm.radio", lap=1.0), "bbm")
        await inti.ganti_bahasa(kru="en")
        await inti.suarakan(pesan("rapat.bbm.radio", lap=1.0), "bbm")
        await inti.suarakan("Oke, box lap ini.", "x", "id")   # naskah jadi dibacakan dengan suara bahasanya sendiri
    asyncio.run(jalan())
    assert [(j, i.get("bahasa"), i.get("teks")) for j, i in terkirim] == [
        ("ucap", "id", "Fuel kurang 1 lap. Lift and coast di ujung lurus."), ("bahasa", "en", None),
        ("ucap", "en", penyusun("en", True)("rapat.bbm.radio", lap=1.0)), ("ucap", "id", "Oke, box lap ini.")]


def test_kalimat_desktop_hanya_sisipan_sederhana():
    """Aplikasi desktop punya penyusun kecil sendiri (desktop/app/bahasa.cjs) yang hanya mengenal {x}; semua kunci yang dipakainya ada."""
    for isi in KATALOG.values():
        assert not [k for k, v in isi.items() if k.startswith("desktop.") and re.search(r"\{\w+[^\w}]", v)]
    kode = "".join((AKAR / "desktop/app" / f).read_text(encoding="utf-8") for f in ("utama.cjs", "layanan.cjs"))
    dipakai = set(re.findall(r'\bP\("(\w+)"', kode)) | set(re.findall(r'"(\w+)"', re.search(r"const KATA = \[(.*?)\]", kode)[1]))
    assert {f"desktop.{k}" for k in dipakai} <= set(KATALOG[UTAMA]) and len(dipakai) > 40
