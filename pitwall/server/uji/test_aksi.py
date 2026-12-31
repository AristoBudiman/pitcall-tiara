"""Uji pusat aksi: daftar, jalur HTTP dan WebSocket, keadaan, dan penolakan dari luar."""
import json
import re
import time

import pytest
from fastapi.testclient import TestClient

from server.aksi import DAFTAR
from server.aplikasi import buat
from server.bahasa import KATALOG, penyusun
from server.setelan import Setelan


@pytest.fixture
def app(tmp_path):
    return buat(Setelan(data=tmp_path, replay=tmp_path, gemini="mati", mode="simulasi", hulu="127.0.0.1:9", web=tmp_path / "x", rekam=False))


def test_daftar_lengkap_dan_tidak_bertabrakan():
    ids = [x["id"] for x in DAFTAR]
    assert len(set(ids)) == len(ids) >= 40 and {"gulir-naik", "gulir-turun", "ringkasan", "bisu", "tampilkan", "beranda"} <= set(ids)
    # menekan dua kali tidak membatalkan kamera, panggung, atau susunan
    assert all(x["jenis"] == "pilihan" for x in DAFTAR if x["kelompok"] in ("kamera", "susunan") or x["id"].startswith("panggung-"))
    assert next(x for x in DAFTAR if x["id"] == "beranda")["pintasan"] == "Ctrl+Shift+F18"
    p = [x["pintasan"] for x in DAFTAR]
    # hanya F13 sampai F24, tidak pernah tombol biasa atau F8 milik push-to-talk
    assert len(set(p)) == len(p) and all(re.fullmatch(r"(Ctrl\+)?(Shift\+)?F(1[3-9]|2[0-4])", x) for x in p)
    t = [x["tombol"] for x in DAFTAR if x.get("tombol")]
    assert len(set(t)) == len(t)


def test_tanpa_layar_dijawab_jujur(app):
    with TestClient(app, client=("127.0.0.1", 5)) as c:
        assert c.get("/pitwall/aksi").json()["hidup"] is False
        assert c.post("/pitwall/aksi/ban").status_code == 409
        assert c.post("/pitwall/aksi/tidak-ada").status_code == 404
        assert c.post("/pitwall/aksi/ban?fase=aneh").status_code == 422


def test_aksi_sampai_ke_layar_dan_keadaan_kembali(app):
    with TestClient(app, client=("127.0.0.1", 5)) as c, c.websocket_connect("/ws/aksi?peran=layar") as layar, c.websocket_connect("/ws/aksi") as dek:
        assert json.loads(dek.receive_text())["jenis"] == "utuh"
        layar.send_text(json.dumps({"jenis": "keadaan", "isi": {"cuaca": {"aktif": False, "tersedia": True, "teks": "hujan 5 mnt", "tingkat": 1}, "ngawur": {}}}))
        m = json.loads(dek.receive_text())
        assert m["isi"] == {"cuaca": {"aktif": False, "tersedia": True, "teks": "hujan 5 mnt", "tingkat": 1}}
        t = time.perf_counter()
        r = c.post("/pitwall/aksi/cuaca")   # layar tidak menjawab: balasan tetap datang
        assert r.status_code == 200 and r.json()["selesai"] is False and time.perf_counter() - t < .4
        p = json.loads(layar.receive_text())
        assert p["id"] == "cuaca" and p["fase"] == "tekan"
        dek.send_text(json.dumps({"aksi": "gulir-turun"}))
        p = json.loads(layar.receive_text())
        layar.send_text(json.dumps({"jenis": "selesai", "no": p["no"]}))
        assert json.loads(dek.receive_text()) == {"jenis": "balasan", "id": "gulir-turun", "ok": True}
        assert next(x for x in c.get("/pitwall/aksi").json()["aksi"] if x["id"] == "cuaca")["keadaan"]["teks"] == "hujan 5 mnt"


@pytest.mark.parametrize(("alamat", "kepala"), [("192.168.1.7", {}), ("127.0.0.1", {"origin": "https://jahat.example"}), ("127.0.0.1", {"host": "jahat.example"})])
def test_ditolak_dari_luar(app, alamat, kepala):
    with TestClient(app, client=(alamat, 5)) as c:
        assert c.post("/pitwall/aksi/ban", headers=kepala).status_code == 403
        assert c.get("/pitwall/aksi", headers=kepala).status_code == 403


def test_dokumen_stream_deck_tidak_ketinggalan():
    import subprocess
    import sys
    from pathlib import Path
    pw = Path(__file__).resolve().parents[2]
    r = subprocess.run([sys.executable, pw / "skrip" / "dokumen_aksi.py", "--periksa"], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout + " Jalankan: python skrip/dokumen_aksi.py"


def test_tab_deckit_sesuai_format():
    from pathlib import Path
    pw = Path(__file__).resolve().parents[2]
    pintas = {x["id"]: x["pintasan"].lower() for x in DAFTAR}
    berkas = sorted((pw / "aksi" / "deckit").rglob("*.json"))
    assert {json.loads(f.read_text(encoding="utf-8"))["page"]["name"] for f in berkas} == {penyusun(b)(f"halaman.{h}.nama") for h in ("balapan", "lintasan", "latihan") for b in KATALOG} and len(berkas) == 3 * len(KATALOG)
    for f in berkas:
        d = json.loads(f.read_text(encoding="utf-8"))
        h = d["page"]
        assert set(d) == {"deckit", "page"} and d["deckit"] == "tab" and set(h) == {"name", "icon", "columns", "buttons"}
        dari = {v: k for k, v in pintas.items()}
        ids = [dari[b["action"]["keys"]] for b in h["buttons"]]
        assert ids[14] == "beranda" and "sematkan" not in ids and "kembali" not in ids
        assert h["columns"] == 5 and len(ids) == len(set(ids)) == 15 and len({b["label"] for b in h["buttons"]}) == 15
        for b in h["buttons"]:   # tidak ada kolom lain: tanpa token, path, atau perintah
            assert set(b) == {"label", "icon", "action"} and 0 < len(b["label"]) <= 13 and re.fullmatch(r"[a-z0-9-]+", b["icon"])
            assert set(b["action"]) == {"type", "keys"} and b["action"]["type"] == "hotkey", "tombol biasa, tanpa kolom khusus PitCall"
        if "gulir-naik" in ids or "gulir-turun" in ids:
            assert ids[4] == "gulir-naik" and ids[9] == "gulir-turun"
