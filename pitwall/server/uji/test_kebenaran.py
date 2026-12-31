"""Semua tempat sepakat: tidak ada kalimat yang bertentangan, dan ucapan lama hilang begitu datanya berubah."""
import asyncio
import json
import re
import copy

import pytest

from server.bahasa import KATALOG, penyusun, pesan, susun
from server.klaim import TABEL, klaim
from server.kebenaran import SEGAR, pertentangan, salah_sekarang
from server.panggung import JEDA

from test_arti import dasar, gap  # noqa: F401
from test_inti import putar


def data(dasar, s=None, **h):   # noqa: F811
    a, b = copy.deepcopy(dasar[0]), copy.deepcopy(dasar[1])
    for jalur, v in (s or {}).items():
        x, y = jalur.split(".")
        a[x][y] = v
    b.update(h)
    return a, b


@pytest.mark.parametrize(("teks", "ubah", "salah"), [
    ("Turun ke P8, jaga pace.", {"player.position": 10}, True),
    ("Turun ke P8, jaga pace.", {"player.position": 8}, False),
    ("Tahan, keluar di P11 kalau box.", {"player.position": 3}, False),
    ("Safety Car keluar. Tetap di trek, jaga suhu ban.", {"session.safety_car_status": 0}, True),
    ("Safety Car keluar. Tetap di trek, jaga suhu ban.", {"session.safety_car_status": 1}, False),
    ("VSC aktif. Jaga delta.", {"session.safety_car_status": 0}, True),
    ("Lintasan hijau. Push.", {"session.safety_car_status": 2}, True),
    ("Hujan sekitar 5 menit lagi. Tahan dulu, inters disiapkan.", {"session.weather": 3}, True),
    ("Hujan turun. Box lap ini untuk inters, hati-hati.", {"session.weather": 0}, True),
    ("Box lap ini, ganti ban.", {"player.pit_status": 1}, True),
    ("Oke, copy.", {"player.position": 10}, False),
    ("Down to P8, hold the pace.", {"player.position": 10}, True),
    ("Hold, you would rejoin in P11.", {"player.position": 3}, False),
    ("Safety Car deployed. Stay out, keep the tyres warm.", {"session.safety_car_status": 0}, True),
    ("Safety Car deployed. Stay out, keep the tyres warm.", {"session.safety_car_status": 1}, False),
    ("Green flag. Push.", {"session.safety_car_status": 2}, True),
    ("Rain in about 5 minutes. Stay out for now, Inters are ready.", {"session.weather": 3}, True),
    ("It's raining. Box this lap for Inters.", {"session.weather": 0}, True),
    ("Box this lap for Hard.", {"player.pit_status": 1}, True),
])
def test_ucapan_dinilai_terhadap_data(dasar, teks, ubah, salah):   # noqa: F811
    s, h = data(dasar, {"session.safety_car_status": 0, "player.pit_status": 0, **ubah})
    h["pit"]["aksi"] = "box" if "Box lap ini" in teks or "Box this lap" in teks else "tahan"
    assert bool(salah_sekarang(teks, s, h)) is salah, salah_sekarang(teks, s, h)


def test_rencana_berubah_membatalkan_ucapan(dasar):   # noqa: F811
    s, h = data(dasar, {"session.safety_car_status": 0, "player.pit_status": 0})
    h["pit"].update(aksi="tahan", rencana=pesan("rencana.tahan_hujan", lap=10))
    assert "rencana sekarang" in salah_sekarang("Undercut MAH terbuka. Box lap ini, push di lap masuk.", s, h)


def test_gap_dan_kerusakan_lama(dasar):   # noqa: F811
    s, h = data(dasar, {"session.safety_car_status": 0}, gap={"depan": gap(2600, 0), "belakang": None}, rusak=[{"bagian": "front_left_wing", "pct": 60}])
    assert salah_sekarang("DRS range ke MAH, gap 0,8 detik.", s, h) and salah_sekarang("Sayap depan kiri rusak 18 persen. Masih aman, lanjut.", s, h)
    h["gap"]["depan"]["ms"]["v"], h["rusak"] = 900, [{"bagian": "front_left_wing", "pct": 18}]
    assert not salah_sekarang("DRS range ke MAH, gap 0,8 detik.", s, h) and not salah_sekarang("Sayap depan kiri rusak 18 persen. Masih aman, lanjut.", s, h)


CONTOH = {"nama": "MAH", "detik": 1.5, "beda": 1, "n": 3, "belakang": None, "lagi": None, "tempat": None, "meter": 0, "menit": 5, "tipe": "VSC", "lap": 10, "kode": "MAH", "bagian": "front_left_wing", "pct": 18, "berat": False, "gap": .8, "posisi": 8}


@pytest.mark.parametrize("bahasa", KATALOG)
@pytest.mark.parametrize("kunci", TABEL)
def test_tabel_klaim_cocok_dengan_kalimatnya(kunci, bahasa):
    """Klaim dari kunci sama dengan klaim yang terbaca dari kalimat jadinya, dalam semua bahasa. Kalimat tidak menentukan keputusan, tetapi tidak boleh berkata lain."""
    n = {k: v for k, v in {**CONTOH, "rencana": pesan("rencana.box_kini")}.items() if k in susun.nama_nilai(KATALOG[bahasa][kunci])}
    dari_kunci, dari_teks = klaim(pesan(kunci, **n)), klaim(penyusun(bahasa, True)(kunci, **n))
    assert {k: v for k, v in dari_kunci.items() if k not in ("rusak", "lintas")} == {k: v for k, v in dari_teks.items() if k != "rusak"}, penyusun(bahasa)(kunci, **n)
    assert dari_kunci.get("rusak", [0])[0] == dari_teks.get("rusak", [0])[0]


@pytest.mark.parametrize("benih", [1, 2, 3, 5, 7, 11])
def test_satu_balapan_penuh_tanpa_pertentangan(tmp_path, benih):
    """Setiap setengah detik balapan: jawaban, radio, rencana, dan gap saling cocok; panggung tenang; pendukung paling banyak dua."""
    temuan, ganti, lalu, keluar = [], [], {"m": "lintasan"}, {"mobil": 0, "pit": 0, "dukung": set()}

    def tiap(inti):
        s, h = inti.snap, inti.hitungan
        if not h or not h.get("arti") or inti.t_hitung != inti.jam():
            return
        t = s["session"]["session_time"]
        temuan.extend(f"{t:.0f} {x}" for x in pertentangan(s, h))
        a, p, u = h["arti"], h["panggung"], h["ucapan"]
        assert len(a["dukung"]) <= 2 and a["utama"] not in a["dukung"] and len(p["bagian"]) <= 3
        assert all(next(x for x in a["jawab"] if x["kunci"] == k)["tingkat"] for k in a["dukung"])
        assert u is None or not u["benar"] or t - inti.radio[0]["waktu"] < SEGAR
        if p["mode"] != lalu["m"]:
            ganti.append(t)
            lalu["m"] = p["mode"]
        keluar["mobil"] += p["mode"] == "mobil"
        if s["player"]["pit_status"]:
            keluar["pit"] += 1
            keluar.setdefault("salah_pit", 0)
            keluar["salah_pit"] += p["mode"] != "mobil"
    asyncio.run(putar(tmp_path, benih=benih, sampai=None, tiap=tiap))
    assert not temuan, "\n".join(temuan[:12]) + f"\n{len(temuan)} temuan"
    assert all(b - a >= JEDA for a, b in zip(ganti, ganti[1:])), ganti
    assert ganti and len(ganti) <= 24, ganti
    assert keluar["pit"] == 0 or keluar["salah_pit"] <= keluar["pit"] * .2, keluar


def _semua_pesan(x, out):
    if isinstance(x, dict):
        if isinstance(x.get("k"), str):
            out[json.dumps(x, sort_keys=True)] = x
        for v in x.values():
            _semua_pesan(v, out)
    elif isinstance(x, (list, tuple)):
        for v in x:
            _semua_pesan(v, out)
    return out


@pytest.mark.parametrize("benih", [3, 7])
def test_satu_balapan_penuh_sama_di_kedua_bahasa(tmp_path, benih):
    """Semua pesan satu balapan tanpa key (jawaban, radio, rapat, kejadian): angkanya sama, dan ucapannya mengklaim hal yang sama dalam bahasa Indonesia dan Inggris."""
    P: dict = {}
    radio: dict = {}

    def tiap(inti):
        if inti.hitungan and inti.t_hitung == inti.jam():
            _semua_pesan([inti.hitungan, inti.kejadian[:3], inti.rapat], P)
            _semua_pesan([r["teks"] for r in inti.radio[:2]], radio)
    asyncio.run(putar(tmp_path, benih=benih, sampai=None, tiap=tiap))
    P |= radio
    assert len(P) > 300 and len(radio) > 8

    def angka(t):
        return sorted(re.findall(r"\d+(?:\.\d+)?", t.replace(",", ".")))
    beda = []
    for x in P.values():
        for ucap in (False, True):
            a, b = penyusun("id", ucap)(x), penyusun("en", ucap)(x)
            if angka(a) != angka(b) or "[" in a + b or "{" in a + b:
                beda.append((x["k"], a, b))
    assert not beda, beda[:5]
    for x in radio.values():
        a, b = (klaim(penyusun(q, True)(x)) for q in ("id", "en"))
        assert a == b, (x["k"], a, b)
