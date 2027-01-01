"""Lisensi PitCall Pro dan rutenya. Modul Pro tiruan, jadi lulus juga tanpa repo Pro."""
import types

import pytest
from fastapi.testclient import TestClient

from server import pro as P
from server.aplikasi import buat
from server.setelan import Setelan

# Ditandatangani dengan kunci uji yang tidak dipakai untuk apa pun selain test ini.
KUNCI = "03a107bff3ce10be1d70dd18e74bc09967e4d6309ba50d5f1ddc8664125531b8"
SAH = "eyJwcm9kdWsiOiJQaXRDYWxsIFBybyIsImVkaXNpIjoxLCJ0ZXJiaXQiOiIyMDI3LTAxLTAxIn0.DqV65JyjHvEYgIt3AP4WtgLFhxbzyAvU-HRMMUGlBVRNeQREh1t64ejbvyrc0WoEeW528EzpqrRcozejQ0whCQ"
LAIN = "eyJwcm9kdWsiOiJEZWNLaXQgUHJvIiwiZWRpc2kiOjEsInRlcmJpdCI6IjIwMjctMDEtMDEifQ.yQH8lmxrIuQ84rzV-plgDX8UrWB9IzNJI3g3_FzrESW8So2qi6GXLWvt-U3WMZAkJIuXgTwDq25z3bge2sUICw"
LAMA = "eyJwcm9kdWsiOiJQaXRDYWxsIFBybyIsImVkaXNpIjowLCJ0ZXJiaXQiOiIyMDI3LTAxLTAxIn0.kR7uWVxC3CrWMCYP76QlVrAAouxfcGps4n6iOH0b1Lmt3FjLnTP91TFwglZUC1DjXbeeEp5zq7k0uTzfqHHIBQ"


@pytest.fixture
def modul(monkeypatch):
    def rusak(db, p):
        raise LookupError("tidak ada")
    m = types.SimpleNamespace(layar=lambda: "export const uji = 1;", DATA={"daftar": lambda db, p: {"db": db.name, **p}, "kosong": rusak})
    monkeypatch.setattr(P.Pro, "_muat", staticmethod(lambda: m))
    monkeypatch.setattr(P, "KUNCI_PUBLIK", bytes.fromhex(KUNCI))
    return m


def klien(tmp_path, host="127.0.0.1"):
    return TestClient(buat(Setelan(mode="simulasi", data=tmp_path, replay=tmp_path / "replay", config_lama=tmp_path / "tidak-ada.toml", gemini="mati", rekam=False, bahasa="id")), client=(host, 5000))


def test_membaca_lisensi(modul):
    assert P.baca(SAH) == {"edisi": 1, "terbit": "2027-01-01"} == P.baca(f" {SAH[:40]}\n{SAH[40:]}\r\n")
    for teks, kunci in [("", "pro_bukan"), (None, "pro_bukan"), (SAH[:-1], "pro_bukan"), (LAIN, "pro_lain"), (LAMA, "pro_lama"), (SAH[:-4] + "AAAA", "pro_rusak"), ("A" + SAH[1:], "pro_rusak")]:
        with pytest.raises(P.LisensiSalah) as e:
            P.baca(teks)
        assert e.value.kunci == kunci


def test_kunci_asli_bukan_kunci_uji():
    assert P.KUNCI_PUBLIK.hex() != KUNCI
    with pytest.raises(P.LisensiSalah):
        P.baca(SAH)


def test_terkunci_lalu_terbuka_tanpa_memulai_ulang(modul, tmp_path, monkeypatch):
    with klien(tmp_path) as c:
        assert c.get("/pitwall/pro").json() == {"ada": True, "aktif": False, "edisi": None}
        assert c.get("/pitwall/pro/modul.js").status_code == 404 == c.get("/pitwall/pro/data/daftar").status_code
        r = c.post("/pitwall/pro", json={"kode": LAIN})
        assert r.status_code == 422 and "DecKit Pro" in r.json()["detail"]
        assert c.post("/pitwall/pro", json={"kode": SAH}).json()["aktif"]
        assert "uji" in c.get("/pitwall/pro/modul.js").text
        assert c.get("/pitwall/pro/data/daftar").json() is None, "belum ada database"
        monkeypatch.setattr(P.Pro, "database", lambda self: tmp_path / "x.db")
        assert c.get("/pitwall/pro/data/daftar?trek=3").json() == {"db": "x.db", "trek": "3"}
        assert c.get("/pitwall/pro/data/kosong").status_code == 404 == c.get("/pitwall/pro/data/__class__").status_code
    with klien(tmp_path) as c:   # tetap aktif sesudah dibuka lagi
        assert c.get("/pitwall/pro").json()["aktif"]
        assert c.post("/pitwall/pro", json={"kode": "salah"}).status_code == 422 and c.get("/pitwall/pro").json()["aktif"]
        assert not c.delete("/pitwall/pro").json()["aktif"]


def test_lisensi_hanya_dari_laptop(modul, tmp_path):
    with klien(tmp_path, "192.168.1.9") as c:
        assert c.post("/pitwall/pro", json={"kode": SAH}).status_code == 403 and not (tmp_path / "PitCall-Pro.lisensi").exists()


def test_tanpa_modul_tetap_gratis(modul, tmp_path, monkeypatch):
    monkeypatch.setattr(P.Pro, "_muat", staticmethod(lambda: None))
    with klien(tmp_path) as c:
        c.post("/pitwall/pro", json={"kode": SAH})
        assert c.get("/pitwall/pro").json() == {"ada": False, "aktif": False, "edisi": 1} and c.get("/pitwall/pro/modul.js").status_code == 404
