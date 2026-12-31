"""Replay tidak pernah setengah jadi: jurnal bertahap, pemulihan, judul, dan penghapusan yang hanya terjadi bila dipilih."""
import gzip
import json
import os
import subprocess
import sys
import time

import httpx
import pytest

from server.aplikasi import buat
from server.beda import terapkan
from server.rekam import Perekam, pulihkan, rapikan
from server.setelan import AKAR, Setelan
from server.simulasi import Balapan


def isi_sesi(p, detik=90, jam0=0.0):
    b = Balapan()
    for i in range(int(detik * 4)):
        b.langkah(.25)
        s = json.loads(json.dumps(b.snapshot()))
        if i < 8:   # paket pertama sesi belum membawa trek dan jenis sesinya
            s["session"].update(track_name="Unknown Track", session_type_name="Unknown", total_laps=0)
        p.bingkai(s, jam0 + i * .25)
        if i % 4 == 0:
            p.tambah("hitungan", {"n": i})
    p.tambah("kejadian", {"id": "1", "jenis": "uji"})
    return s


def baca(f):
    return json.loads(gzip.open(f, "rt", encoding="utf-8").read())


def putar(r):
    s = None
    for _, d in r["bingkai"]:
        s = terapkan(s, d)
    return s


def test_judul_memakai_trek_dan_jenis_sesi(tmp_path):
    p = Perekam(jurnal=tmp_path)
    isi_sesi(p)
    f = p.simpan(tmp_path)
    r = baca(f)
    assert "unknown" not in f.name and "Unknown" not in r["judul"] and r["total_lap"] > 0 and r["trek"] in r["judul"]
    assert not list(tmp_path.glob("*.jurnal")) and not list(tmp_path.glob("*.sementara"))


ANAK = """
import sys, time
sys.path[:0] = [sys.argv[2]]
from pathlib import Path
from server.rekam import Perekam
from server.uji.test_rekam import isi_sesi
p = Perekam(jurnal=Path(sys.argv[1]))
isi_sesi(p)
p.jurnal.siram()
p.jurnal.tulis("bingkai", 999, {"ekor": "x" * 5000})   # belum sempat disiram saat prosesnya dibunuh
print("siap", flush=True)
time.sleep(60)
"""


def test_server_dibunuh_paksa_replaynya_pulih(tmp_path):
    x = subprocess.Popen([sys.executable, "-c", ANAK, str(tmp_path), str(AKAR)], stdout=subprocess.PIPE, text=True, cwd=AKAR)
    try:
        assert x.stdout.readline().strip() == "siap"
        if os.name == "nt":
            assert pulihkan(tmp_path) == [] and list(tmp_path.glob("*.jurnal")), "jurnal server yang masih hidup tidak disentuh"
    finally:
        x.kill()
        x.wait()
    for _ in range(20):
        if h := pulihkan(tmp_path):
            break
        time.sleep(.1)
    assert len(h) == 1 and not list(tmp_path.glob("*.jurnal"))
    r, p = baca(h[0]), Perekam()
    s = isi_sesi(p)
    assert r["dipulihkan"] and r["durasi"] > 85 and len(r["kejadian"]) == 1 and "unknown" not in h[0].name
    assert putar(r) == p.akhir and s["session"]["session_uid"] == p.akhir["session"]["session_uid"]


def test_gagal_menulis_tidak_membuang_jurnal(tmp_path, monkeypatch):
    p = Perekam(jurnal=tmp_path)
    isi_sesi(p)
    from server import rekam
    monkeypatch.setattr(rekam.json, "dump", lambda *a, **k: (_ for _ in ()).throw(OSError("disk penuh")))
    with pytest.raises(OSError):
        p.simpan(tmp_path)
    assert list(tmp_path.glob("*.jurnal")) and not list(tmp_path.glob("*.json.gz*"))
    p.jurnal._h.close()


def test_penghapusan_hanya_bila_dipilih(tmp_path):
    nama = [f"2026123{i}-120000-trek-race.json.gz" for i in range(4)] + ["losail-2713.json.gz", "catatan.txt"]
    for n in nama:
        (tmp_path / n).write_text("x")
    assert rapikan(tmp_path, 0) == [] and len(list(tmp_path.iterdir())) == 6
    assert sorted(rapikan(tmp_path, 2)) == nama[:2]
    assert (tmp_path / "losail-2713.json.gz").exists() and (tmp_path / "catatan.txt").exists()


@pytest.mark.anyio
async def test_pilihan_dua_perekam(tmp_path):
    cfg = tmp_path / "config.toml"
    cfg.write_text('[recorder]\nenabled = false\nfolder = "mentah"\n', encoding="utf-8")
    (tmp_path / "mentah").mkdir()
    for i in range(7):
        (tmp_path / "mentah" / f"2026123{i}_120000_abc.bin").write_bytes(b"x" * 100)
    st = Setelan(data=tmp_path / "data", replay=tmp_path / "data" / "replay", config_lama=cfg, web=tmp_path / "x", gemini="mati")
    app = buat(st)
    inti = app.state.inti
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=("127.0.0.1", 1)), base_url="http://127.0.0.1") as c:
        r = (await c.get("/pitwall/rekaman")).json()
        assert r["garasi"]["aktif"] and r["garasi"]["simpan"] == 0 and r["mentah"] == {"jumlah": 7, "ukuran": 700, "simpan": 0}
        inti.rekaman.rapikan()
        assert len(list((tmp_path / "mentah").iterdir())) == 7, "bawaannya tidak menghapus apa pun"
        r = (await c.post("/pitwall/rekaman", json={"garasi": False, "simpan": {"mentah": 5, "garasi": 7}})).json()
        assert not r["garasi"]["aktif"] and r["garasi"]["simpan"] == 0 and r["mentah"]["simpan"] == 5
    inti.tunggu_arsip()
    assert len(list((tmp_path / "mentah").iterdir())) == 5
    assert not Setelan(data=st.data).rekam or buat(st).state.inti.rekaman.ringkas()["mentah"]["simpan"] == 5, "pilihan diingat"
    assert inti.perekam.folder_jurnal is None
