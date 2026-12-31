"""Panggung berganti hanya saat mobil butuh perhatian, dan tidak pernah bolak-balik."""
from server.panggung import JEDA, Panggung


def dunia(t, *, rusak=0, ban=0, panas=False, energi=0, duel=False, pit=0, aksi="tahan", jalan=.3, uid="a"):
    j = lambda k, tingkat, jawab="x": {"kunci": k, "tingkat": tingkat, "jawab": {"k": jawab}, "bobot": 50}   # noqa: E731
    s = {"session": {"session_time": t, "session_uid": uid, "track_length": 5000, "safety_car_status": 0}, "player": {"lap_distance": jalan * 5000, "pit_status": pit}}
    h = {"rusak": [{"bagian": "front_left_wing", "pct": rusak}] if rusak else [], "pit": {"aksi": aksi}}
    return s, h, {"jawab": [j("keadaan", 2 if duel else 0), j("ancaman", 0), j("ban", 1 if panas else ban, "arti.ban.panas" if panas else "x"), j("pit", 0), j("waktu", 1), j("energi", energi), j("mobil", 1 if rusak else 0)]}


def jalankan(p, dari, sampai, **ubah):
    out = []
    t = dari
    while t < sampai:
        out.append((t, p.pilih(*dunia(t, **{k: v(t) if callable(v) else v for k, v in ubah.items()}))))
        t += .5
    return out


def waktu_mobil(x):
    return [t for t, p in x if p["mode"] == "mobil"]


def test_kerusakan_baru_ditunjukkan_lalu_kembali():
    p = Panggung()
    jalankan(p, 0, 30)
    m = waktu_mobil(jalankan(p, 30, 120, rusak=20, duel=True))   # juga saat sedang bertarung
    assert m[0] == 30 and JEDA <= m[-1] - m[0] <= 16 and len(m) == (m[-1] - m[0]) * 2 + 1
    assert not waktu_mobil(jalankan(p, 120, 200, rusak=20)), "kerusakan lama bukan berita baru"
    assert waktu_mobil(jalankan(p, 200, 230, rusak=50)), "bertambah parah adalah berita baru"


def test_ban_panas_menunggu_duel_dan_tidak_berkedip():
    p = Panggung()
    jalankan(p, 0, 20)
    assert not waktu_mobil(jalankan(p, 20, 30, panas=True, duel=True))
    assert waktu_mobil(jalankan(p, 30, 34, panas=True))[0] == 30
    jalankan(p, 34, 60, panas=True)
    assert not waktu_mobil(jalankan(p, 60, 160, panas=lambda t: int(t) % 6 < 3)), "suhu yang berkedip di ambang bukan masalah baru"


def test_menjelang_dan_selama_pit():
    p = Panggung()
    jalankan(p, 0, 20)
    assert not waktu_mobil(jalankan(p, 20, 50, aksi="box", jalan=.4))
    x = jalankan(p, 50, 60, aksi="box", jalan=.8) + jalankan(p, 60, 85, pit=1)
    assert len(waktu_mobil(x)) == len(x) and x[-1][1]["sebab"] == "pit"
    assert waktu_mobil(jalankan(p, 85, 120))[-1] <= 90


def test_jeda_paling_pendek_dan_sesi_baru():
    p, ganti, lalu = Panggung(), [], "lintasan"
    for t, x in jalankan(p, 0, 600, rusak=lambda t: 20 * (int(t) // 11 % 2), panas=lambda t: int(t) // 7 % 2 == 0, pit=lambda t: int(t) // 5 % 4 == 0):
        if x["mode"] != lalu:
            ganti.append(t)
            lalu = x["mode"]
    assert len(ganti) > 4 and all(b - a >= JEDA for a, b in zip(ganti, ganti[1:]))
    assert p.pilih(*dunia(5, uid="b", rusak=30))["mode"] == "lintasan", "sesi baru mulai dari lintasan"


def test_garis_hanya_ke_bagian_yang_dibahas():
    x = Panggung().pilih(*dunia(0, rusak=20, ban=2, energi=2, duel=True))
    assert x["bagian"] and set(x["bagian"]) <= {"mobil", "ban", "energi"} and len(x["bagian"]) <= 3
    assert Panggung().pilih(*dunia(0, duel=True))["bagian"] == []
