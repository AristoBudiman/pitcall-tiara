"""Penentu strategi: satu keputusan yang menimbang hujan, umur ban, pit loss, dan jumlah stop."""
import random

import pytest

from server.bahasa import penyusun
from server.hitung import Pengukur
from server.kejadian import MesinKejadian
from server.klaim import berlawanan
from server.rapat import fakta, naskah_aturan, periksa_naskah
from server.simulasi import Balapan
from server.strategi import Keadaan, tentukan

UC = {"kode": "MAH", "untung": .6}


def k(**u):
    return Keadaan(**{"lap": 6.5, "total": 12, "ban": "Medium", "aus": 22.0, "batas_aus": 65.0, "sisa": 11.0, "n_pit": 0, "loss": 11.0, "ideal": 7, "akhir": 9, "slick": "Hard", **u})


def test_undercut_ditahan_saat_hujan_menjelang():
    """Kasus replay contoh menit 8:25: undercut terbuka, tetapi hujan datang beberapa lap lagi dan ban masih kuat."""
    r = tentukan(k(undercut=UC, hujan_lap=9.8, hujan_persen=88))
    assert (r["aksi"], r["sebab"], r["lap"], r["ban"], r["lap_hujan"]) == ("tahan", "hujan", 10, "Inters", 10)
    assert "dua kali" in penyusun("id")(r["alasan"])


def test_undercut_dipilih_saat_kering():
    assert tentukan(k(undercut=UC, sisa=4.0))["sebab"] == "undercut"


@pytest.mark.parametrize(("ubah", "aksi", "sebab"), [
    ({"hujan_lap": 10.5, "hujan_persen": 80, "sisa": 2.2}, "jadwal", "ban"),                 # ban tidak sampai ke hujan
    ({"hujan_lap": 10.5, "hujan_persen": 80, "aus": 70.0, "sisa": 0.0}, "box", "ban"),       # ban habis, hujan masih jauh
    ({"hujan_lap": 7.2, "hujan_persen": 80, "aus": 70.0, "sisa": 0.0}, "tahan", "hujan"),    # ban habis, hujan kurang dari satu lap lagi
    ({"hujan_lap": 11.2, "hujan_persen": 80}, "tahan", "hujan"),                             # hujan di ujung balapan
    ({"hujan_lap": 9.8, "hujan_persen": 80, "sc": 1}, "tahan", "hujan"),                     # Safety Car pun tidak membenarkan dua stop
    ({"sc": 1, "sisa": 3.0}, "box", "safety_car"),
    ({"sc": 1, "n_pit": 1, "aus": 5.0, "ban": "Hard", "sisa": 20.0}, "lanjut", "ban"),
    ({"hujan_persen": 35, "sisa": 5.0}, "tahan", "hujan"),                                   # hanya mungkin hujan: diulur
    ({"basah": True}, "box", "hujan"),
    ({"basah": True, "ban": "Inters"}, "lanjut", "hujan"),
    ({"ban": "Inters"}, "box", "kering"),
    ({"hujan_lap": 9.8, "hujan_persen": 80, "rusak": ("front_left_wing", 60)}, "box", "rusak"),
    ({"lap": 2.0, "sisa": None, "aus": 3.0}, "jadwal", "jendela"),
    ({"lap": 10.0, "ideal": 0, "akhir": 0, "rusak": ("front_left_wing", 100)}, "lanjut", "rusak"),   # tidak sempat ditebus
    ({"lap": 2.0, "sisa": None, "aus": 3.0, "ideal": 0, "akhir": 0}, "pantau", "data"),
    ({"lap": 9.0, "ideal": 0, "akhir": 0, "sisa": 9.0}, "lanjut", "ban"),
])
def test_pertimbangan(ubah, aksi, sebab):
    r = tentukan(k(**ubah))
    assert (r["aksi"], r["sebab"]) == (aksi, sebab), r
    assert r["rencana"] and r["alasan"]


def test_ucapan_berlawanan():
    assert berlawanan("Undercut MAH terbuka. Box lap ini, push.", "tahan") and berlawanan("Tahan dulu, tetap di trek.", "box")
    assert berlawanan("Undercut on MAH is on. Box this lap, push.", "tahan") and berlawanan("Stay out, keep the tyres warm.", "box")
    assert not berlawanan("Don't box for slicks yet, rain on lap 10.", "tahan") and not berlawanan("Box this lap.", "box")
    assert not berlawanan("Jangan box dulu, hujan datang lap 10.", "tahan") and not berlawanan("Box lap ini.", "box")


@pytest.mark.parametrize("benih", range(1, 9))
def test_rencana_ucapan_dan_kejadian_sejalan(benih):
    """Sepanjang balapan simulasi, tidak ada rapat yang keputusannya berlawanan dengan rencana di layar."""
    b, P, M, n = Balapan(benih), Pengukur(), MesinKejadian(), 0
    while b.fase == "balapan":
        for _ in range(10):
            b.langkah(.05)
        s = b.snapshot()
        P.terima(s)
        h = P.hasil(s)
        for e in M.periksa(s, h):
            if not e["rapat"]:
                continue
            f = fakta(e, s, h)
            x = naskah_aturan(e, f, random.Random(n))
            n += 1
            for b_ in ("id", "en"):
                assert not periksa_naskah(x, f, b_), (e["jenis"], b_, periksa_naskah(x, f, b_), x)
                T = penyusun(b_)   # kalimat jadinya pun tidak berlawanan, dalam bahasa apa pun
                assert not berlawanan(" ".join(map(T, (x["keputusan"], x["radio"], *(q["ucapan"] for q in x["baris"])))), h["pit"]["aksi"] if h["pit"] else ""), x
            assert not any(berlawanan(q, h["pit"]["aksi"] if h["pit"] else "") for q in (x["keputusan"], x["radio"], *(q["ucapan"] for q in x["baris"]))), (e["judul"], h["pit"], x)
            if h["hujan"] and h["hujan"]["menit"] and h["pit"]["aksi"] == "tahan":
                assert e["jenis"] != "undercut"
    assert n >= 3
