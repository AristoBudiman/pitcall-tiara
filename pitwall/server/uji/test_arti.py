"""Jawaban tujuh pertanyaan: tingkatnya benar, kalimatnya pendek, buktinya punya pembanding, dan tidak berlawanan dengan rencana."""
import copy

import pytest

from server.arti import URUT, Arti
from server.hitung import Pengukur, angka
from server.bahasa import KATALOG, penyusun, pesan
from server.klaim import berlawanan
from server.simulasi import Balapan

ID = penyusun("id")


@pytest.fixture(scope="module")
def dasar():
    b, P = Balapan(), Pengukur()
    for i in range(5200):
        b.langkah(.05)
        if i % 5 == 0:
            P.terima(b.snapshot())
    s = b.snapshot()
    s["player"]["damage"].update({k: 0 for k in ("front_left_wing", "front_right_wing", "rear_wing", "floor", "diffuser", "sidepod")})
    return s, P.hasil(s)


def jawab(dasar, kunci, s=None, h=None):
    a, b = copy.deepcopy(dasar[0]), copy.deepcopy(dasar[1])
    for asal, ubah in ((a, s or {}), (b, h or {})):
        for jalur, v in ubah.items():
            o = asal
            *dep, akhir = jalur.split(".")
            for d in dep:
                o = o[d]
            o[akhir] = v
    r = Arti().jawab(a, b)
    x = next(x for x in r["jawab"] if x["kunci"] == kunci)
    return {**x, "kalimat": ID(x["jawab"])}, r


def gap(ms, tren, umur=5):
    return {"kode": "MAH", "nama": "x", "car_index": 7, "ms": angka(ms), "tren": angka(tren, True) if tren is not None else None, "ban": "Medium", "umur": umur}


@pytest.mark.parametrize(("ms", "tren", "sc", "tingkat", "kata"), [(800, -.3, 0, 2, "serang"), (2000, -.3, 0, 1, "Mengejar MAH, sekitar 3 lap"), (3000, .2, 0, 0, "menjauh"), (3000, 0, 0, 0, "tetap"), (800, -.3, 1, 2, "jangan menyalip")])
def test_keadaan(dasar, ms, tren, sc, tingkat, kata):
    x, _ = jawab(dasar, "keadaan", {"session.safety_car_status": sc}, {"gap.depan": gap(ms, tren)})
    assert x["tingkat"] == tingkat and kata in x["kalimat"], x


@pytest.mark.parametrize(("ms", "tren", "tingkat", "kata"), [(600, -.1, 2, "bisa menyerang"), (2000, -.2, 1, "mendekat"), (1500, 0, 0, "belum berbahaya"), (9000, -1.0, 0, "belum berbahaya")])
def test_ancaman(dasar, ms, tren, tingkat, kata):
    x, _ = jawab(dasar, "ancaman", h={"gap.belakang": gap(ms, tren)})
    assert x["tingkat"] == tingkat and kata in x["kalimat"], x


@pytest.mark.parametrize(("aus", "sisa", "cuaca", "tingkat", "kata"), [(22, 9, 0, 0, "Aman sampai"), (40, 1, 0, 1, "Hanya kuat sampai"), (70, 0, 0, 2, "Ban habis"), (22, 9, 3, 2, "tidak cocok di trek basah"), (10, None, 0, 0, "Masih segar"), (50, None, 0, None, "Belum tahu")])
def test_ban(dasar, aus, sisa, cuaca, tingkat, kata):
    x, _ = jawab(dasar, "ban", {"session.weather": cuaca}, {"ban.aus": angka(aus), "ban.sisa": angka(sisa, True) if sisa is not None else None, "pit.lap": angka(10)})
    assert x["tingkat"] == tingkat and kata in x["kalimat"], x


@pytest.mark.parametrize(("aksi", "rencana", "tingkat", "kata"), [("box", pesan("rencana.box_kini"), 2, "Box lap ini"), ("tahan", pesan("rencana.tahan_hujan", lap=10), 1, "Tahan, hujan datang sekitar lap 10"), ("jadwal", pesan("rencana.box_lap", lap=8), 0, "Box lap 8"), ("lanjut", pesan("rencana.lanjut_finis"), 0, "Tidak perlu"), ("pantau", pesan("rencana.belum"), None, "Belum tahu")])
def test_pit(dasar, aksi, rencana, tingkat, kata):
    x, _ = jawab(dasar, "pit", h={"pit.aksi": aksi, "pit.rencana": rencana, "pit.lap_hujan": angka(10, True), "pit.ban": ""})
    assert x["tingkat"] == tingkat and kata in x["kalimat"], x


def test_waktu_energi_mobil(dasar):
    assert jawab(dasar, "waktu", {"session.weather": 3})[0]["tingkat"] is None
    c = {"name": "T7", "time_loss_s": .15, "brake_delta_m": -12, "min_speed_delta_kph": -1, "throttle_delta_m": 1}
    assert jawab(dasar, "waktu", {"coach.worst_corners": [c]})[0]["kalimat"] == "Rem terlalu awal di T7, rugi 0,15"
    assert jawab(dasar, "waktu", {"coach.worst_corners": []}, {"lap": None})[0]["tingkat"] is None
    assert jawab(dasar, "energi", h={"bbm": {"lebih": angka(-.8), "status": "kurang"}})[0]["tingkat"] == 2
    assert "Cukup" in jawab(dasar, "energi", h={"bbm": {"lebih": angka(1.3), "status": "aman"}})[0]["kalimat"]
    assert jawab(dasar, "mobil", h={"rusak": []})[0]["kalimat"] == "Mobil utuh"
    r = [{"bagian": "front_left_wing", "pct": 60}]
    assert jawab(dasar, "mobil", h={"rusak": r, "pit.aksi": "box"})[0]["tingkat"] == 2 and jawab(dasar, "mobil", h={"rusak": r, "pit.aksi": "lanjut"})[0]["tingkat"] == 1


def test_yang_utama_mengikuti_keadaan(dasar):
    assert jawab(dasar, "ban", {"session.safety_car_status": 1})[1]["utama"] == "keadaan"
    assert jawab(dasar, "ban", h={"pit.aksi": "box", "pit.rencana": pesan("rencana.box_kini"), "gap.depan": gap(4000, 0), "gap.belakang": gap(4000, 0)})[1]["utama"] == "pit"
    assert jawab(dasar, "ban", h={"gap.belakang": gap(400, -.2), "gap.depan": gap(4000, 0)})[1]["utama"] == "ancaman"


@pytest.mark.parametrize("benih", [7, 3])
def test_sepanjang_balapan(benih):
    b, P, A, ganti, lalu = Balapan(benih), Pengukur(), Arti(), [], ""
    while b.fase == "balapan":
        for _ in range(4):
            b.langkah(.05)
        s = b.snapshot()
        P.terima(s)
        h = P.hasil(s)
        r = A.jawab(s, h, P.jejak.rugi)
        assert [x["kunci"] for x in r["jawab"]] == list(URUT)
        for x in r["jawab"]:
            for T in map(penyusun, KATALOG):   # kalimatnya utuh dan muat dalam semua bahasa
                y = T(x["jawab"])
                assert 0 < len(y) <= 62, y
                assert not any(q in y for q in ("None", "nan", "[", "{")), y
                assert all(T(q["nama"]) and T(q["nilai"]) and T(q["banding"]) for q in x["bukti"]), x
        assert not berlawanan(r["jawab"][3]["jawab"], h["pit"]["aksi"])
        if r["utama"] != lalu:
            ganti.append((b.t, lalu, r["utama"]))
            lalu = r["utama"]
    assert P.jejak.acuan and len(ganti) > 4
    assert sum(b - a < 1.5 for (a, *_), (b, *_) in zip(ganti, ganti[1:])) <= 5   # hampir tidak pernah berganti sebelum sempat dibaca


@pytest.mark.parametrize(("sesi", "kunci"), [(15, "arti.keadaan.memimpin"), (18, "arti.keadaan.jalan_bebas"), (5, "arti.keadaan.jalan_bebas"), (1, "arti.keadaan.jalan_bebas")])
def test_memimpin_hanya_di_balapan(dasar, sesi, kunci):
    x, _ = jawab(dasar, "keadaan", {"session.session_type": sesi, "session.safety_car_status": 0, "player.position": 1, "player.pit_status": 0}, {"gap.depan": None})
    assert x["jawab"]["k"] == kunci
