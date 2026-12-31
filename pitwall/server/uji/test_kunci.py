"""Key Gemini: pasang, coba, ganti, hapus; hanya dari laptop; dan tidak pernah bocor ke mana pun."""
import asyncio
import json
import logging
import sys
import types
from types import SimpleNamespace as N

import httpx
import pytest

from server.aplikasi import buat
from server.inti import Klien
from server.kunci import ai, brankas
from server.setelan import REPO, Setelan

KEY = "AQ.KenariRahasia-7f3b9d21c4e8a605f1-ZXCV"   # mudah dikenali, bukan key sungguhan
LAPTOP, HP = ("127.0.0.1", 5), ("192.168.1.7", 5)


@pytest.fixture
def peti(monkeypatch):
    isi = {"k": ""}
    monkeypatch.setattr(brankas, "bisa", lambda: True)
    monkeypatch.setattr(brankas, "baca", lambda: isi["k"])
    monkeypatch.setattr(brankas, "simpan", lambda k: isi.update(k=k) or True)
    monkeypatch.setattr(brankas, "hapus", lambda: isi.update(k="") or True)
    return isi


def app_uji(tmp_path, **a):
    cfg = tmp_path / "config.toml"
    if not cfg.exists():
        cfg.write_text((REPO / "config.example.toml").read_text(encoding="utf-8"), encoding="utf-8")
    return buat(Setelan(**{"data": tmp_path / "data", "replay": tmp_path / "replay", "mode": "simulasi", "hulu": "127.0.0.1:9", "web": tmp_path / "x", "kecepatan_simulasi": 40, "config_lama": cfg, **a}))


def klien(app, dari=LAPTOP):
    return httpx.AsyncClient(transport=httpx.ASGITransport(app, client=dari), base_url="http://t")


def test_brankas_windows_sungguhan(monkeypatch):
    """Satu kali pulang pergi ke Credential Manager dengan nama uji, lalu dihapus."""
    monkeypatch.setenv("PITWALL_BRANKAS", "PitCall-uji/test_kunci")
    if not brankas.bisa():
        pytest.skip("bukan Windows")
    try:
        assert brankas.baca() == "" and brankas.simpan(KEY) and brankas.baca() == KEY
        assert brankas.simpan(KEY + "2") and brankas.baca() == KEY + "2", "diganti, bukan ditambah"
    finally:
        assert brankas.hapus()
    assert brankas.baca() == "" and brankas.hapus()


def test_pasang_ganti_hapus_saat_berjalan(tmp_path, peti, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", " ")
    app = app_uji(tmp_path)

    async def jalan():
        async with app.router.lifespan_context(app), klien(app) as c, klien(app, HP) as hp:
            inti = app.state.inti
            x = (await c.get("/pitwall/kunci")).json()
            assert x["terpasang"] is False and inti.penulis is None and inti.status()["kuota"]["aktif"] is False
            assert (await c.post("/pitwall/kunci/coba", json={})).json()["pesan"] == {"k": "galat.key_kosong"}
            for buruk in ("", "pendek", "ada spasi di tengah key ini", "é" * 40, None, 5):
                assert (await c.post("/pitwall/kunci", json={"key": buruk})).status_code == 422
            assert (await c.post("/pitwall/kunci", content=b"bukan json")).status_code == 422
            x = (await c.post("/pitwall/kunci", json={"key": f'  GEMINI_API_KEY="{KEY}"\n'})).json()
            assert x["terpasang"] and x["asal"] == "aplikasi" and x["ekor"] == KEY[-4:] and peti["k"] == KEY and inti.penulis is not None
            app.state.coba_ai = lambda k: "berhasil" if k == KEY else "salah"
            assert (await c.post("/pitwall/kunci/coba", json={})).json() == {"hasil": "berhasil"}
            assert (await c.post("/pitwall/kunci/coba", json={"key": KEY + "X"})).json() == {"hasil": "salah"} and peti["k"] == KEY, "mencoba tidak memasang"
            # dari perangkat lain: hanya tahu terpasang
            assert set((await hp.get("/pitwall/kunci")).json()) == {"terpasang", "hari_ini", "batas", "bisa_simpan"}
            assert [(await hp.request(m, u, json={"key": KEY})).status_code for m, u in (("POST", "/pitwall/kunci"), ("DELETE", "/pitwall/kunci"), ("POST", "/pitwall/kunci/coba"), ("POST", "/pitwall/kunci/batas"))] == [403] * 4
            assert (await c.post("/pitwall/kunci", json={"key": KEY}, headers={"origin": "https://jahat.example"})).status_code == 403
            assert (await c.post("/pitwall/kunci/batas", json={"batas": 25})).json()["batas"] == 25 and (await c.post("/pitwall/kunci/batas", json={"batas": "x"})).status_code == 422
            x = (await c.delete("/pitwall/kunci")).json()
            assert not x["terpasang"] and peti["k"] == "" and inti.penulis is None
    asyncio.run(jalan())


def test_key_env_tetap_berlaku_dan_kalah_dari_key_aplikasi(tmp_path, peti, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "key-dari-env-pemakai-0000")
    app = app_uji(tmp_path)

    async def jalan():
        async with app.router.lifespan_context(app), klien(app) as c:
            x = (await c.get("/pitwall/kunci")).json()
            assert x["terpasang"] and x["asal"] == "env" and x["ekor"] == "" and app.state.inti.penulis._key == "key-dari-env-pemakai-0000"
            await c.post("/pitwall/kunci", json={"key": KEY})
            assert app.state.inti.penulis._key == KEY
            assert (await c.delete("/pitwall/kunci")).json()["asal"] == "env" and app.state.inti.penulis._key == "key-dari-env-pemakai-0000"
    asyncio.run(jalan())


@pytest.mark.parametrize("galat, hasil", [
    (type("E", (Exception,), {"code": 400})("API key not valid. Please pass a valid API key."), "salah"), (type("E", (Exception,), {"code": 401})("UNAUTHENTICATED"), "salah"),
    (type("E", (Exception,), {"code": 403})("PERMISSION_DENIED"), "dibatasi"), (type("E", (Exception,), {"code": 429})("RESOURCE_EXHAUSTED"), "kuota"),
    (ConnectionError("getaddrinfo failed"), "internet"), (TimeoutError(), "internet"), (OSError("[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed"), "antivirus"), (ValueError("aneh"), "lain")])
def test_hasil_coba_sambungan(galat, hasil):
    def klien_palsu(**_):
        def daftar(**__):
            raise galat
        return N(models=N(list=daftar))
    assert ai.coba_gemini(KEY, klien=klien_palsu) == hasil and hasil in ai.HASIL


def test_coba_sambungan_tidak_meminta_teks():
    panggil = []

    class M:
        def __getattr__(self, nama):
            return lambda **a: panggil.append(nama) or iter([1])
    assert ai.coba_gemini(KEY, klien=lambda **_: N(models=M())) == "berhasil" and panggil == ["list"]


def test_key_tidak_bocor_ke_mana_pun(tmp_path, peti, monkeypatch, caplog):
    """Kenari: key palsu dipasang, dipakai rapat yang gagal dengan galat yang menyebut key, dicoba, lalu dicari di semua keluaran."""
    monkeypatch.setenv("GEMINI_API_KEY", " ")
    dipakai = []

    def klien_palsu(api_key, **_):
        def isi(**__):
            dipakai.append(api_key)
            raise RuntimeError(f"permintaan gagal untuk key {api_key}")
        return N(models=N(generate_content=isi, list=isi))
    from google import genai
    monkeypatch.setattr(genai, "Client", klien_palsu)
    app, keluar = app_uji(tmp_path), []
    caplog.set_level(logging.DEBUG)

    async def jalan():
        async with app.router.lifespan_context(app), klien(app) as c, klien(app, HP) as hp:
            inti, k = app.state.inti, Klien()
            k.perlu_utuh = False
            inti.klien.add(k)
            keluar.append((await c.post("/pitwall/kunci", json={"key": KEY})).text)
            keluar.append((await c.post("/pitwall/kunci/coba", json={})).text)
            monkeypatch.setattr(inti, "mode", "live")   # rapat dengan Gemini hanya di mode Live
            inti.uid, inti.hulu = "7", False
            for _ in range(80):
                await asyncio.sleep(.1)
                if (j := next((x for x in inti.kejadian if x["rapat"]), None)) and len(dipakai) < 2:
                    rapat = asyncio.ensure_future(inti._rapatkan(j, inti.snap, inti.hitungan))
                if len(dipakai) >= 2 and inti.rapat:
                    break
                while not k.antre.empty():
                    keluar.append(k.antre.get_nowait())
            rapat.cancel()
            while not k.antre.empty():
                keluar.append(k.antre.get_nowait())
            logging.getLogger("pustaka").error("galat %s", KEY)
            try:
                raise RuntimeError(KEY)
            except RuntimeError:
                logging.getLogger("pustaka").exception("gagal")
            for u in ("status", "kunci", "aksi", "replay"):
                keluar.extend([(await c.get(f"/pitwall/{u}")).text, (await hp.get(f"/pitwall/{u}")).text])
            keluar.append(inti.utuh())
            inti.perekam.isi["rapat"].append([0, inti.rapat])
            inti.tutup_rekaman()
    asyncio.run(jalan())
    assert len(dipakai) >= 2 and set(dipakai) == {KEY}, "jalur coba dan rapat sungguh dilewati"
    catatan = "\n".join(logging.Formatter().format(r) for r in caplog.records)
    assert "[key]" in catatan
    import gzip
    berkas = {f: gzip.decompress(f.read_bytes()) if f.suffix == ".gz" else f.read_bytes() for f in tmp_path.rglob("*") if f.is_file()}
    for nama, isi in {"siaran dan jawaban HTTP": "\n".join(keluar), "log": catatan, **{str(f): b.decode("utf-8", "replace") for f, b in berkas.items()}}.items():
        assert KEY not in isi and KEY[:-4] not in isi, nama


def test_pemakaian_dan_batas_harian(tmp_path):
    from server.inti import Inti
    from server.kunci import Pemakaian
    hari = ["2026-12-31"]
    f = tmp_path / "gemini"
    a, b = Pemakaian("rapat", f, lambda: hari[0]), Pemakaian("suara", f, lambda: hari[0])
    for x in (a, b, b):
        x.catat()
    assert a.hari_ini() == b.hari_ini() == 3 and not a.habis() and a.batas == 150
    a.pakai_batas(3)
    assert b.habis(), "push-to-talk dan rapat berbagi satu batas"
    hari[0] = "2027-01-01"
    assert a.hari_ini() == 0 and not b.habis()
    (f / "rapat.json").write_text("{rusak", encoding="utf-8")
    assert a.hari_ini() == 0
    inti = Inti(Setelan(data=tmp_path, replay=tmp_path))
    inti.pakai.pakai_batas(0)
    assert inti.kuota.alasan_tolak("1") == {"k": "kuota.hari"}


def test_tanpa_key_tidak_ada_sambungan_ke_google(tmp_path, peti, monkeypatch):
    """Satu balapan simulasi dipercepat tanpa key: pustaka Google tidak dimuat dan tidak ada soket ke luar."""
    import socket
    monkeypatch.setenv("GEMINI_API_KEY", " ")
    keluar, asli = [], socket.socket.connect
    monkeypatch.setattr(socket.socket, "connect", lambda s, a: keluar.append(a) if isinstance(a, tuple) and a[0] not in ("127.0.0.1", "::1") else asli(s, a))
    for m in [m for m in sys.modules if m == "google.genai" or m.startswith("google.genai.")]:
        monkeypatch.delitem(sys.modules, m)
    penjaga = types.ModuleType("google.genai")
    penjaga.__getattr__ = lambda n: (_ for _ in ()).throw(AssertionError(f"google.genai.{n} dipakai tanpa key"))
    monkeypatch.setitem(sys.modules, "google.genai", penjaga)
    app = app_uji(tmp_path)

    async def jalan():
        async with app.router.lifespan_context(app), klien(app) as c:
            await asyncio.sleep(3)
            assert (await c.get("/pitwall/status")).json()["kuota"]["aktif"] is False and app.state.inti.kejadian
    asyncio.run(jalan())
    assert not keluar
    assert json.loads(json.dumps(app.state.inti.rapat or {"sumber": "aturan"}))["sumber"] == "aturan"
