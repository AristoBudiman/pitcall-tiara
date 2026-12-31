import json
import random

import pytest

from server.bahasa import KATALOG, penyusun, pesan
from server.hitung import Pengukur
from server.kejadian import MesinKejadian
from server.kuota import Kuota
from server.rapat import MAKS_RADIO, angka_di, fakta, jadi, naskah_aturan, periksa_naskah, perintah
from server.simulasi import Balapan


@pytest.fixture(scope="module")
def rapat_simulasi():
    """Semua kejadian layak rapat dari dua balapan, beserta faktanya."""
    out = []
    for benih in (7, 8):
        b, P, M = Balapan(benih), Pengukur(), MesinKejadian()
        while b.fase == "balapan":
            for _ in range(10):
                b.langkah(.05)
            s = b.snapshot()
            P.terima(s)
            h = P.hasil(s)
            out += [(k, fakta(k, s, h)) for k in M.periksa(s, h) if k["rapat"]]
    return out


def test_angka_dari_kata_dan_digit():
    assert angka_di("Gap 1,2 detik, nol koma sembilan, dua belas lap, dua puluh satu") == {1.2, .9, 12, 21}
    assert angka_di("P4 di T7") == {4, 7}
    assert angka_di("Gap 1.2 seconds, zero point nine, twelve laps, twenty-one", "en") == {1.2, .9, 12, 21}
    assert angka_di("One stop is cheaper than two stops. One of them.", "en") == set()
    assert angka_di("Rugi dua kali. Salah satu ban.") == set()


def test_dialog_aturan_selalu_lolos_validasinya_sendiri(rapat_simulasi):
    assert len(rapat_simulasi) >= 8
    for k, f in rapat_simulasi:
        for bahasa in KATALOG:
            for benih in (1, 2):
                n = naskah_aturan(k, f, random.Random(benih))
                assert periksa_naskah(n, f, bahasa) == [], (k["jenis"], bahasa, jadi(n, bahasa))
                x = jadi(n, bahasa)
                assert len(x["radio"].split()) <= MAKS_RADIO and 2 <= len(x["baris"]) <= 5
                assert not any(q in json.dumps(x["baris"] + [x["radio"], x["keputusan"]]) for q in ("None", "[rapat", "{n")), x


BUATAN = {"undercut": {"lawan": "VER", "car_index": 3, "gap": 1.4, "untung": .6}, "ban_kritis": {"aus": 61.0, "sisa": 1.0}, "bbm": {"lebih": -.4}, "hujan_turun": {"menit": 0}, "kerusakan": {"bagian": "front_left_wing", "pct": 55}, "penalti": {"detik": 5, "total": 10}, "safety_car": {"tipe": "VSC"}, "jendela_pit": {"ideal": 8, "terakhir": 10}}


@pytest.mark.parametrize("jenis", BUATAN)
def test_dialog_tetap_benar_saat_datanya_minim(rapat_simulasi, jenis):
    k = {"id": "x", "jenis": jenis, "judul": pesan("kejadian.hijau"), "agent": ["strategi"], "data": BUATAN[jenis]}
    f = {n: v for n, v in rapat_simulasi[0][1].items() if n in ("lap", "posisi", "ban", "umur_ban", "suhu_trek", "cuaca")} | {f"kejadian_{n}": pesan(f"bagian.{v}") if n == "bagian" else v for n, v in k["data"].items() if n != "car_index"}
    if jenis == "undercut":
        f |= {"umur_ban_depan": 9, "gap_depan": 1.4}
    n = naskah_aturan(k, f)
    for bahasa in KATALOG:
        assert periksa_naskah(n, f, bahasa) == [], jadi(n, bahasa)
        assert "None" not in json.dumps(jadi(n, bahasa))


def _sah():
    return {"baris": [{"agent": "ban", "ucapan": "Medium aus 21%.", "alasan": "Data ban.", "data": ["aus_ban"]}, {"agent": "strategi", "ucapan": "Box lap 8.", "alasan": "Rencana.", "data": ["lap_box"]}], "keputusan": "Box lap 8.", "radio": "Box lap 8, box."}


F = {"aus_ban": 21, "lap_box": 8, "gap_depan": .9}


def test_naskah_llm_yang_sah_diterima():
    assert periksa_naskah(_sah(), F) == []


@pytest.mark.parametrize("ubah", [
    lambda n: n["baris"][0].update(ucapan="Medium aus 23%."),
    lambda n: n.update(radio="Box lap delapan belas."),
    lambda n: n["baris"][1].update(alasan="Untung 3,5 detik."),
    lambda n: n["baris"][0].update(agent="bos"),
    lambda n: n["baris"][0].update(data=["karangan"]),
    lambda n: n.update(radio=" ".join(["push"] * 16)),
    lambda n: n.update(baris=[]),
    lambda n: n.pop("radio"),
])
def test_naskah_llm_yang_melanggar_ditolak(ubah):
    n = _sah()
    ubah(n)
    assert periksa_naskah(n, F)


def test_bukan_json_objek_ditolak():
    assert periksa_naskah([], F) and periksa_naskah(None, F)


def test_perintah_memuat_semua_data(rapat_simulasi):
    k, f = rapat_simulasi[0]
    assert all(f"- {n}: {penyusun('id').teks(v)}" in perintah(k, f) for n, v in f.items())
    en = perintah(k, f, "en")
    assert "Write everything in English" in en and "- posisi (position): " in en and "Bahasa Indonesia" not in en
    assert all(f"fakta.{n}" in KATALOG["en"] for _, g in rapat_simulasi for n in g), "nama data tanpa arti Inggris"


def test_kuota_bertahan_dan_berganti_hari(tmp_path):
    hari, jam = ["2026-01-01"], [1000.0]
    buat = lambda: Kuota(tmp_path / "k.json", 2, 3, lambda: hari[0], lambda: jam[0])  # noqa: E731
    k = buat()
    k.catat("a")
    k.catat("a")
    assert k.alasan_tolak("a") == pesan("kuota.balapan") and k.alasan_tolak("b") is None
    k = buat()   # restart
    assert k.alasan_tolak("a") == pesan("kuota.balapan")
    k.catat("b")
    assert k.alasan_tolak("c") == pesan("kuota.hari")
    hari[0] = "2026-01-02"
    assert k.alasan_tolak("a") is None
    k.istirahatkan(600, pesan("kuota.penuh"))
    assert buat().alasan_tolak("z") == pesan("kuota.penuh")
    jam[0] += 601
    assert buat().alasan_tolak("z") is None


def test_kuota_berkas_rusak_tidak_mematikan(tmp_path):
    (tmp_path / "k.json").write_text("{rusak", encoding="utf-8")
    assert Kuota(tmp_path / "k.json").alasan_tolak("a") is None


def test_kalimat_campur_dan_janggal_ditolak():
    from server.bahasa import KATALOG, periksa, penyusun
    # tiga ucapan asli dari balapan 31 Desember 2026, saat bahasa krunya Indonesia
    for x in ("Box is not needed, stay out with Inters!", "Box close pit lane, kita lanjut dengan Inters!", "Box is not needed, lanjut dengan Inters sekarang!"):
        assert periksa.campur(x, "id")
        assert periksa.janggal(x, "tahan") or "not" in x
    for x in ("Box lap ini, Inters.", "Gap ke depan 1,2. Push sekarang, ban masih oke.", "Jangan box, tahan sampai lap 9.", "Penalti stop and go, box lap ini.", "Lift and coast di sektor dua.", "Rencana box lap sembilan.", "Stay out, slick masih cepat."):
        assert periksa.campur(x, "id") is None and periksa.janggal(x, "box" if "Box lap ini" in x or "box lap ini" in x else "jadwal") is None, x
    for x in ("Box this lap, Inters.", "Tyres are good, stay out.", "Norris ahead, 0.8, DRS available."):
        assert periksa.campur(x, "en") is None and periksa.campur("Tahan dulu, ban masih aman.", "en")
        assert periksa.janggal(x) is None
    # semua kalimat aturan lolos pemeriksa yang sama
    for b in KATALOG:
        for k, v in KATALOG[b].items():
            if k.startswith(("rapat.", "jawab.", "peringatan.", "rencana.")) and "{" not in v:
                assert periksa.campur(v, b) is None, (b, k, v, periksa.campur(v, b))
