"""Uji angka dan mesin kejadian memakai snapshot kecil yang dirakit di sini."""
import copy

import pytest

from server.hitung import Pengukur, lereng, penalti_berlaku
from server.kejadian import MesinKejadian
from server.simulasi import Balapan


@pytest.fixture
def snap():
    b = Balapan()
    for _ in range(1500):
        b.langkah(.05)
    s = b.snapshot()
    s["player"]["damage"].update(front_left_wing=0)
    return s


def maju(asal, t, lap, jarak, /, **ubah):
    """Salinan snapshot pada waktu dan jarak tertentu; ubah: aus, gd (gap depan ms), gb."""
    x = copy.deepcopy(asal)
    x["session"]["session_time"] = t
    saya = next(c for c in x["cars"] if c["is_player"])
    i = x["cars"].index(saya)
    x["player"].update(lap_num=lap, lap_distance=jarak)
    saya.update(lap_num=lap, lap_distance=jarak)
    if "aus" in ubah:
        x["player"]["wheels"]["wear"] = [ubah["aus"]] * 4
    if "gd" in ubah:
        saya["gap_front_ms"] = ubah["gd"]
    if "gb" in ubah:
        x["cars"][i + 1]["gap_front_ms"] = ubah["gb"]
    x["player"].update(ubah.get("p", {}))
    x["session"].update(ubah.get("s", {}))
    return x


def jalankan(s, n_lap, f):
    """Umpankan n lap dengan 20 titik per lap; f(kemajuan) -> ubahan."""
    P, L = Pengukur(), s["session"]["track_length"]
    for k in range(n_lap * 20 + 1):
        q = k / 20
        x = maju(s, 100 + q * 80, 3 + int(q), (q % 1) * L, **f(q))
        P.terima(x)
    return P, x


def test_lereng_dan_penalti_255():
    assert lereng([(0, 1), (1, 3), (2, 5)]) == pytest.approx(2)
    assert lereng([(1, 1)]) is None and lereng([(1, 1), (1, 2)]) is None
    assert penalti_berlaku(255) is None and penalti_berlaku(5) == 5 and penalti_berlaku(0) == 0


def test_laju_aus_dan_sisa_umur(snap):
    P, x = jalankan(snap, 3, lambda q: {"aus": 20 + 4 * q})
    h = P.hasil(x)["ban"]
    assert h["laju"]["v"] == pytest.approx(4, abs=.05) and h["laju"]["est"]
    assert h["sisa"]["v"] == pytest.approx((65 - 32) / 4, abs=.1)


def test_aus_belum_cukup_data_berarti_tidak_ada(snap):
    P, x = jalankan(snap, 0, lambda q: {"aus": 20})
    h = P.hasil(x)["ban"]
    assert h["laju"] is None and h["sisa"] is None and h["aus"]["v"] == 20 and "est" not in h["aus"]


def test_ban_baru_mengulang_hitungan(snap):
    P, _ = jalankan(snap, 2, lambda q: {"aus": 40 + 5 * q})
    P.terima(maju(snap, 400, 6, 100, aus=0))
    assert P.laju_aus() is None


def test_tren_gap_per_lap(snap):
    P, x = jalankan(snap, 2, lambda q: {"gd": 3000 - 400 * q, "gb": 1500 + 250 * q})
    g = P.hasil(x)["gap"]
    assert g["depan"]["tren"]["v"] == pytest.approx(-.4, abs=.02) and g["belakang"]["tren"]["v"] == pytest.approx(.25, abs=.02)


def test_flashback_membuang_masa_yang_dibatalkan(snap):
    P, _ = jalankan(snap, 3, lambda q: {"aus": 20 + 4 * q})
    P.terima(maju(snap, 180, 4, 0, aus=24))
    assert P.aus[-1][0] <= 180 and all(t <= 180 for t, _, _ in P.aus)


def test_sesi_baru_mengosongkan(snap):
    P, _ = jalankan(snap, 2, lambda q: {"aus": 20 + 4 * q})
    P.terima(maju(snap, 5, 1, 50, aus=1, s={"session_uid": "42"}))
    assert P.uid == "42" and len(P.aus) == 1 and P.laju_aus() is None


def test_pit_loss_dari_mobil_lain(snap):
    P = Pengukur()
    lawan = 6
    for k in range(200):
        t = 100 + k * .5
        x = maju(snap, t, 4, 1000 + k)
        c = x["cars"][lawan]
        di_pit = 20 <= k < 60
        c["pit_status"], c["gap_leader_ms"] = int(di_pit), 15000 if k < 19 else 33400 if k < 40 else 36500   # lonjakan 33,4 terjadi di rekaman asli
        P.terima(x)
    assert P.pit_loss() == pytest.approx(21.5, abs=.01)
    assert P.hasil(x)["pit"]["loss"] == {"v": 21.5, "est": True}


def test_pit_loss_tidak_dikarang(snap):
    P, x = jalankan(snap, 1, lambda q: {})
    assert P.hasil(x)["pit"]["loss"] is None


def test_hujan_dan_bbm(snap):
    P = Pengukur()
    f = [{"session_type": 15, "time_offset": o, "rain_percentage": r, "weather": 1, "weather_name": "", "track_temperature": 30, "track_temperature_change": 2, "air_temperature": 20, "air_temperature_change": 2} for o, r in ((0, 5), (5, 30), (10, 60))]
    x = maju(snap, 100, 3, 0, s={"weather_forecast": f, "weather": 1}, p={"fuel_remaining_laps": -.2})
    P.terima(x)
    h = P.hasil(x)
    assert h["hujan"]["menit"]["v"] == 10 and h["hujan"]["tingkat"] == "dekat" and h["bbm"]["status"] == "kurang"
    x["session"]["weather_forecast"] = [{**q, "session_type": 7} for q in f]   # prakiraan sesi lain tidak dipakai
    assert P.hasil(x)["hujan"] is None


def test_tanpa_sesi_semua_kosong(snap):
    x = copy.deepcopy(snap)
    x["session"]["session_uid"] = "0"
    h = Pengukur().hasil(x)
    assert h["suasana"] == "santai" and h["ban"] is None and h["pit"] is None


# ---------- mesin kejadian ----------
def cek(M, P, x):
    P.terima(x)
    return [e["jenis"] for e in M.periksa(x, P.hasil(x))]


def test_histeresis_ban(snap):
    M, P = MesinKejadian(), Pengukur()
    assert "ban_kritis" not in cek(M, P, maju(snap, 100, 5, 0, aus=59))
    assert "ban_kritis" in cek(M, P, maju(snap, 101, 5, 50, aus=61))
    assert "ban_kritis" not in cek(M, P, maju(snap, 102, 5, 90, aus=59.5))
    assert "ban_kritis" not in cek(M, P, maju(snap, 103, 5, 120, aus=62))


def test_safety_car_dan_hijau(snap):
    M, P = MesinKejadian(), Pengukur()
    cek(M, P, maju(snap, 100, 5, 0))
    assert "safety_car" in cek(M, P, maju(snap, 101, 5, 50, s={"safety_car_status": 1}))
    assert cek(M, P, maju(snap, 102, 5, 90, s={"safety_car_status": 1})).count("safety_car") == 0
    assert "hijau" in cek(M, P, maju(snap, 160, 6, 0))


def test_penalti_255_tidak_dilaporkan(snap):
    M, P = MesinKejadian(), Pengukur()
    cek(M, P, maju(snap, 100, 5, 0, p={"penalties_s": 0}))
    assert "penalti" not in cek(M, P, maju(snap, 101, 5, 50, p={"penalties_s": 255}))
    assert "penalti" in cek(M, P, maju(snap, 102, 5, 80, p={"penalties_s": 5}))


def test_posisi_harus_bertahan(snap):
    M, P = MesinKejadian(), Pengukur()
    a = snap["player"]["position"]
    cek(M, P, maju(snap, 100, 5, 0))
    assert "posisi" not in cek(M, P, maju(snap, 101, 5, 60, p={"position": a - 1}))
    assert "posisi" not in cek(M, P, maju(snap, 102, 5, 120))
    cek(M, P, maju(snap, 103, 5, 180, p={"position": a - 1}))
    assert "posisi" in cek(M, P, maju(snap, 106.5, 5, 300, p={"position": a - 1}))


def test_balapan_simulasi_menghasilkan_kejadian_wajar():
    b, P, M, semua = Balapan(), Pengukur(), MesinKejadian(), []
    while b.fase == "balapan":
        for _ in range(10):
            b.langkah(.05)
        s = b.snapshot()
        P.terima(s)
        semua += M.periksa(s, P.hasil(s))
    jenis = [e["jenis"] for e in semua]
    for j in ("safety_car", "kerusakan", "penalti", "jendela_pit", "hujan"):
        assert j in jenis, (j, jenis)
    assert sum(e["rapat"] for e in semua) <= 14 and P.pit_loss() is not None
