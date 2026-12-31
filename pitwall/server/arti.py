"""Arti dari angka: jawaban atas tujuh pertanyaan pembalap. Deterministik, tanpa Gemini.

Setiap jawaban punya tingkat (0 aman, 1 perhatikan, 2 bertindak, None belum tahu), satu pesan (kunci dan nilai, kalimatnya di pitwall/bahasa), dan bukti yang selalu membawa pembanding.
Pertanyaannya sendiri ada di katalog, kunci "arti.tanya.*".
Tabel tingkat dan bobotnya dijelaskan di docs/TELEMETRI.md.
"""
from __future__ import annotations

import re
from typing import Any

from .bahasa import adalah_pesan, pesan
from .hitung import BALAP, RODA
from .strategi import HUJAN_MUNGKIN
from .tulis import bulat, dibulatkan

Pesan = dict[str, Any]

URUT = ("keadaan", "ancaman", "ban", "pit", "waktu", "energi", "mobil")
PENJAGA = {"keadaan": "engineer", "ancaman": "engineer", "ban": "ban", "pit": "strategi", "waktu": "performa", "energi": "performa", "mobil": "ban"}
PANEL = {"keadaan": "gap", "ancaman": "gap", "ban": "ban", "pit": "strategi", "waktu": "pelatih", "energi": "energi", "mobil": "mobil"}
DEKAT = 5.5   # lap; lawan yang butuh lebih lama dari ini belum perlu dipikirkan
DRS, DRS_LEPAS, TAHAN_UTAMA = 1.0, 1.35, 4.0
DUKUNG, TAHAN_DUKUNG, PAHAM = 2, 8.0, 45.0   # paling banyak dua jawaban pendukung; yang tidak berubah selama 45 detik dianggap sudah dipahami


def bukti(nama: str | Pesan, nilai: Pesan, banding: str | Pesan, arah: str = "") -> Pesan:
    """arah: baik, buruk, atau kosong bila netral."""
    return {"nama": pesan(f"bukti.{nama}") if isinstance(nama, str) else nama, "nilai": nilai, "banding": pesan(f"banding.{banding}") if isinstance(banding, str) else banding, **({"arah": arah} if arah else {})}


def nilai(jenis: str, v: Any = None) -> Pesan:
    return pesan(f"nilai.{jenis}") if v is None else pesan(f"nilai.{jenis}", v=v)


def detik(ms: float) -> Pesan:
    return nilai("detik", dibulatkan(ms / 1000))


def _pokok(x: Any) -> Any:
    """Arti sebuah pesan tanpa angkanya: angka yang bergerak bukan berita baru."""
    if adalah_pesan(x):
        return (x["k"], *((k, _pokok(v)) for k, v in sorted((x.get("n") or {}).items())))
    return re.sub(r"\d", "", x) if isinstance(x, str) else x if isinstance(x, bool) or x is None else 0


def _tren(g: Pesan, mendekat_baik: bool) -> Pesan | None:
    if not g["tren"]:
        return None
    v = g["tren"]["v"]
    if abs(v) < .05:
        return bukti("tren", nilai("stabil"), "jarak_tetap")
    return bukti("tren", nilai("mendekat" if v < 0 else "menjauh", dibulatkan(abs(v))), "tiap_lap", "baik" if (v < 0) == mendekat_baik else "buruk")


def _batas(se: dict[str, Any]) -> str:
    """DRS dimatikan saat trek basah, jadi satu detik tinggal jarak untuk menyerang."""
    return "dekat" if se["weather"] >= 3 else "drs"


class Arti:
    """Dipanggil tiap ada hitungan baru; menyimpan jawaban utama supaya tidak berganti sebelum sempat dibaca."""

    def __init__(self) -> None:
        self.ulang()

    def ulang(self) -> None:
        self.utama, self.sejak = "", -99.0
        self.dekat = {"depan": False, "belakang": False}
        self.lemah = False   # baterai: masuk di bawah 15%, lepas di atas 25%
        self.jendela = -99.0   # saat jendela pit baru terbuka, keputusannya diutamakan sebentar
        self.lap = 0
        self.dukung: dict[str, float] = {}                # kunci -> sejak kapan tampil
        self.tampil: dict[str, tuple[Any, float]] = {}   # kunci -> arti jawabannya dan sejak kapan terlihat
        self.t = -1.0

    def jawab(self, s: dict[str, Any], h: dict[str, Any], jejak: dict[str, Any] | None = None, ambang: dict[str, Any] | None = None) -> dict[str, Any] | None:
        se, p = s["session"], s["player"]
        if h["ban"] is None:
            return None
        t0 = float(se["session_time"])
        if t0 < self.t - .5:   # flashback atau sesi baru: penahan dari masa yang dibatalkan tidak berlaku
            self.ulang()
        self.t = t0
        for arah in self.dekat:   # masuk di 1,0 dan baru lepas di 1,35 detik, supaya artinya tidak berkedip di ambang
            g = h["gap"][arah]
            self.dekat[arah] = bool(g and g["ms"]) and g["ms"]["v"] / 1000 <= (DRS_LEPAS if self.dekat[arah] else DRS)
        ideal = se["pit_stop_window_ideal_lap"]
        if ideal and self.lap < ideal - 1 <= p["lap_num"] <= max(ideal, se["pit_stop_window_latest_lap"]) or t0 < self.jendela:
            self.jendela = t0 if ideal and self.lap else -99.0
        self.lap = p["lap_num"]
        A = {"tyre_wear_pct": 65.0, "tyre_temp_high_c": 110.0, **(ambang or {})}
        J = {k: {"kunci": k, "penjaga": PENJAGA[k], "panel": PANEL[k], **x} for k, x in (
            ("keadaan", self._keadaan(se, p, h)), ("ancaman", self._ancaman(se, p, h)), ("ban", self._ban(se, p, h, A)), ("pit", self._pit(se, p, h)),
            ("waktu", self._waktu(s, h, jejak)), ("energi", self._energi(se, h)), ("mobil", self._mobil(p, h)))}
        for x in J.values():
            x["bukti"] = [b for b in x["bukti"] if b]
        if 0 <= t0 - self.jendela < 14 and J["pit"]["tingkat"] is not None and se["safety_car_status"] not in (1, 2):
            J["pit"]["bobot"] = max(J["pit"]["bobot"], 93)
        terjepit = J["keadaan"]["jawab"]["k"] == "arti.keadaan.terjepit"
        if terjepit:   # jawaban itu sudah menyebut pengancamnya
            J["ancaman"]["bobot"] = min(J["ancaman"]["bobot"], 20)
            if self.utama == "ancaman":
                self.utama, self.sejak = "keadaan", t0
        t, calon = t0, max(URUT, key=lambda k: J[k]["bobot"])
        lama = J.get(self.utama)
        if lama is None or t < self.sejak or calon != self.utama and J[calon]["bobot"] >= lama["bobot"] + (6 if t - self.sejak >= TAHAN_UTAMA else 25):
            self.utama, self.sejak = calon, t
        return {"utama": self.utama, "dukung": self._pendukung(J, t), "jawab": [J[k] for k in URUT]}

    def _pendukung(self, J: dict[str, dict[str, Any]], t: float) -> list[str]:
        """Paling banyak dua, menurut kepentingan. Yang aman tidak ditulis di sini karena sudah terlihat di rel fitur."""
        def pokok(k: str) -> Any:
            return _pokok(J[k]["jawab"])
        for k in [k for k in self.tampil if not J[k]["tingkat"] or self.tampil[k][0] != pokok(k)]:
            del self.tampil[k]
        terjepit = J["keadaan"]["jawab"]["k"] == "arti.keadaan.terjepit"
        disuruh_box = J["pit"]["tingkat"] == 2   # menyerang tidak lagi penting di lap masuk pit
        calon = [k for k in URUT if J[k]["tingkat"] and k != self.utama and not (k == "ancaman" and terjepit) and not (k == "keadaan" and disuruh_box)
                 and not (J[k]["tingkat"] == 1 and k in self.tampil and t - self.tampil[k][1] > PAHAM)]
        # yang sudah tampil mendapat tambahan bobot sampai sempat dibaca
        calon.sort(key=lambda k: -(J[k]["bobot"] + (12 if k in self.dukung and t - self.dukung[k] < TAHAN_DUKUNG else 4 if k in self.dukung else 0)))
        self.dukung = {k: self.dukung.get(k, t) for k in calon[:DUKUNG]}
        for k in (self.utama, *self.dukung):
            if J[k]["tingkat"]:
                self.tampil.setdefault(k, (pokok(k), t))
        return list(self.dukung)

    # ---------- satu fungsi per pertanyaan ----------
    @staticmethod
    def _x(tingkat: int | None, jawab: str | Pesan, bobot: float, *b: Pesan | None, lanjut: str | Pesan = "") -> Pesan:
        return {"tingkat": tingkat, "jawab": pesan(f"arti.{jawab}") if isinstance(jawab, str) else jawab, "lanjut": pesan(f"arti.{lanjut}") if lanjut and isinstance(lanjut, str) else lanjut, "bobot": bobot, "bukti": list(b)}

    def _keadaan(self, se: Pesan, p: Pesan, h: Pesan) -> Pesan:
        batas = _batas(se)
        g, sc = h["gap"]["depan"], se["safety_car_status"]
        posisi = nilai("posisi", p["position"])
        if sc in (1, 2):
            return self._x(2, "keadaan.sc" if sc == 1 else "keadaan.vsc", 97 if sc == 1 else 94, bukti("posisi", posisi, "tetap_posisi"), g and g["ms"] and bukti("ke_depan", detik(g["ms"]["v"]), "rapat"), lanjut="keadaan.sc_lanjut")
        if p["pit_status"]:
            ban = h["pit"]["ban"] if h["pit"] else ""
            return self._x(1, pesan("arti.keadaan.di_pit", ban=ban if ban != p["tyre_compound_name"] else ""), 95, bukti("batas", nilai("laju", se["pit_speed_limit"]), "pit_lane"))
        if (x := h.get("lintas")) and x["beriring"] and x["depan"] and not (g and g["ms"] and g["ms"]["v"] / 1000 < x["depan"]["detik"]):
            y, b = x["depan"], h["gap"]["belakang"]   # yang terdekat di lintasan bukan lawan posisi, melainkan yang tertinggal lap
            return self._x(1 if y["detik"] <= 4 else 0, pesan("arti.keadaan.lap_depan", kode=y["kode"], n=x["beriring"]), 63 if y["detik"] <= 4 else 31,
                           bukti("gap", nilai("detik", y["detik"]), pesan("banding.tertinggal_lap", v=y["beda"])), b and b["ms"] and bukti(pesan("bukti.pesaing", kode=b["kode"]), detik(b["ms"]["v"]), "posisi_ini", "buruk" if b["ms"]["v"] <= 3000 else ""),
                           lanjut=pesan("arti.keadaan.lap_lanjut", rugi=x.get("rugi")))
        if not g or not g["ms"]:
            b = h["gap"]["belakang"]
            if se["session_type"] not in BALAP:   # di time trial, latihan, dan kualifikasi tidak ada yang "memimpin balapan"
                return self._x(0, pesan("arti.keadaan.jalan_bebas", jenis="tt" if se["session_type"] == 18 else "latihan"), 22, lanjut="keadaan.jalan_bebas_lanjut")
            return self._x(0, "keadaan.memimpin" if p["position"] == 1 else "keadaan.sendiri", 22, b and b["ms"] and bukti("ke_belakang", detik(b["ms"]["v"]), batas), lanjut="keadaan.bebas_lanjut")
        d, k, v = g["ms"]["v"] / 1000, g["kode"], g["tren"]["v"] if g["tren"] else None
        jarak = bukti("gap", detik(g["ms"]["v"]), batas, "baik" if d <= DRS else "")
        if p["lap_num"] == 1:
            return self._x(1, "keadaan.pembuka", 86, bukti("posisi", posisi, "saat_ini"), jarak, lanjut="keadaan.pembuka_lanjut")
        umur = g["umur"] - p["tyre_age_laps"]
        ban = bukti("ban_lawan", nilai("lebih_tua" if umur > 0 else "lebih_segar", abs(umur)), "banmu", "baik" if umur > 0 else "buruk") if abs(umur) >= 3 else None
        if self.dekat["depan"] and self.dekat["belakang"]:
            b = h["gap"]["belakang"]
            return self._x(2, pesan("arti.keadaan.terjepit", depan=k, belakang=b["kode"]), 85, bukti(pesan("bukti.ke", kode=k), detik(g["ms"]["v"]), batas, "baik" if d <= DRS else ""), bukti(pesan("bukti.dari", kode=b["kode"]), detik(b["ms"]["v"]), batas, "buruk" if b["ms"]["v"] <= DRS * 1000 else ""), ban, lanjut="keadaan.terjepit_lanjut")
        if self.dekat["depan"]:
            return self._x(2, pesan("arti.keadaan.menempel", kode=k, basah=se["weather"] >= 3), 80, jarak, _tren(g, True), ban, lanjut="keadaan.menempel_lanjut")
        if v is not None and v <= -.05:
            n = (d - DRS) / -v
            return self._x(1 if n < DEKAT else 0, pesan("arti.keadaan.mengejar", kode=k, lap=max(1, bulat(n))) if n < 15 else pesan("arti.keadaan.mengejar_jauh", kode=k), 48 if n < 4 else 30, jarak, _tren(g, True), ban, lanjut="keadaan.mengejar_lanjut")
        return self._x(0, pesan("arti.keadaan.menjauh" if v is not None and v >= .05 else "arti.keadaan.tetap", kode=k), 24, jarak, _tren(g, True), ban, lanjut="keadaan.tetap_lanjut")

    def _ancaman(self, se: Pesan, p: Pesan, h: Pesan) -> Pesan:
        batas = _batas(se)
        g, x = h["gap"]["belakang"], h.get("lintas")
        if x and x["belakang"] and not p["pit_status"] and se["safety_car_status"] not in (1, 2) and (x["biru"] or x["belakang"]["detik"] <= 4):
            y, m = x["belakang"], x.get("tempat")   # yang unggul satu lap didahulukan dari ancaman posisi
            if x["jenis"] == "latihan":
                return self._x(2, pesan("arti.ancaman.cepat", kode=y["kode"]), 84, bukti("gap", nilai("detik", y["detik"]), "saat_ini", "buruk"))
            return self._x(2, pesan("arti.ancaman.melap", kode=y["kode"], biru=x["biru"]), 91, bukti("gap", nilai("detik", y["detik"]), pesan("banding.unggul_lap", v=y["beda"]), "buruk"),
                           lanjut=pesan("arti.ancaman.melap_lanjut", tempat=None if m is None else "kini" if m <= 50 else "nanti", meter=round(m or 0, -2)))
        if not g or not g["ms"]:
            return self._x(0, "ancaman.kosong", 4)
        d, k, v = g["ms"]["v"] / 1000, g["kode"], g["tren"]["v"] if g["tren"] else None
        jarak = bukti("gap", detik(g["ms"]["v"]), batas, "buruk" if d <= DRS else "baik" if d > 2.5 else "")
        umur = p["tyre_age_laps"] - g["umur"]
        ban = bukti("bannya", nilai("lebih_segar" if umur > 0 else "lebih_tua", abs(umur)), "banmu", "buruk" if umur > 0 else "baik") if abs(umur) >= 3 else None
        if p["pit_status"]:
            return self._x(0, "ancaman.di_pit", 4)
        if se["safety_car_status"] in (1, 2):
            return self._x(0, pesan("arti.ancaman.sc", kode=k), 10, jarak, ban, lanjut="ancaman.sc_lanjut")
        if self.dekat["belakang"] and p["lap_num"] > 1:
            return self._x(2, pesan("arti.ancaman.menyerang", kode=k), 82, jarak, _tren(g, False), ban, lanjut="ancaman.menyerang_lanjut")
        if v is not None and v <= -.08 and d < 4:
            n = (d - DRS) / -v
            return self._x(1 if n < DEKAT else 0, pesan("arti.ancaman.mendekat", kode=k, lap=max(1, bulat(n))), 47 if n < 4 else 28, jarak, _tren(g, False), ban, lanjut="ancaman.mendekat_lanjut")
        return self._x(0, pesan("arti.ancaman.aman", kode=k), 12, jarak, _tren(g, False), ban)

    def _ban(self, se: Pesan, p: Pesan, h: Pesan, A: Pesan) -> Pesan:
        b, w = h["ban"], p["wheels"]
        if p["pit_status"]:   # ban lama tidak perlu dinilai lagi, ban baru belum berjalan
            return self._x(0, "ban.di_pit", 3)
        if not any(w["inner_temp"]):
            return self._x(None, "ban.tanpa_data", 3)
        parah = RODA[max(range(4), key=lambda i: w["wear"][i])]
        aus, sisa, slick = b["aus"]["v"], b["sisa"]["v"] if b["sisa"] else None, p["tyre_compound_name"] not in ("Inters", "Wet")
        n_aus = bukti("aus", nilai("persen", bulat(aus)), pesan("banding.batas_persen", v=bulat(A["tyre_wear_pct"])), "buruk" if aus >= A["tyre_wear_pct"] else "baik" if aus < 40 else "")
        panas = b["terpanas"]
        n_panas = panas and bukti("suhu", nilai("suhu", panas["suhu"]), pesan("banding.batas_suhu", v=bulat(A["tyre_temp_high_c"])), "buruk" if panas["suhu"] >= A["tyre_temp_high_c"] else "")
        n_laju = b["laju"] and bukti("habis", nilai("persen1", dibulatkan(b["laju"]["v"])), "tiap_lap")
        if se["weather"] >= 3 and slick:
            return self._x(2, pesan("arti.ban.basah", ban=p["tyre_compound_name"]), 89, bukti("trek", nilai("basah"), "slick", "buruk"), n_panas, lanjut="ban.basah_lanjut")
        if aus >= A["tyre_wear_pct"]:
            return self._x(2, pesan("arti.ban.habis", roda=parah), 90, n_aus, n_laju, n_panas, lanjut="ban.habis_lanjut")
        if panas and panas["suhu"] >= A["tyre_temp_high_c"]:
            return self._x(1, pesan("arti.ban.panas", roda=panas["roda"]), 46, n_panas, n_aus, n_laju, lanjut="ban.panas_lanjut")
        if sisa is None:
            return self._x(0 if aus < 40 else None, pesan("arti.ban.segar", umur=p["tyre_age_laps"]) if aus < 40 else "ban.laju_belum", 8, n_aus, n_panas, lanjut="ban.laju_lanjut")
        kuat, pit = p["lap_num"] + int(sisa), h["pit"]
        perlu = (pit["lap"]["v"] if pit and pit["lap"] else se["total_laps"] or 0) - p["lap_num"]
        if se["total_laps"] and sisa < perlu - .5:
            return self._x(1, pesan("arti.ban.kurang", lap=kuat, roda=parah), 45, n_aus, n_laju, n_panas, lanjut="ban.kurang_lanjut")
        return self._x(0, pesan("arti.ban.aman_finis", roda=parah) if se["total_laps"] and kuat >= se["total_laps"] else pesan("arti.ban.aman", lap=kuat, roda=parah), 14, n_aus, n_laju, n_panas)

    def _pit(self, se: Pesan, p: Pesan, h: Pesan) -> Pesan:
        r = h["pit"]
        if r is None:
            return self._x(0, "pit.tanpa", 2)
        if p["pit_status"]:
            return self._x(0, "pit.jalan", 4)
        huj, loss, keluar = h["hujan"], r["loss"], r["keluar"]
        n_loss = loss and bukti("pit_stop", nilai("detik_bulat", bulat(loss["v"])), "hilang")
        n_keluar = keluar and bukti("keluar", nilai("posisi", bulat(keluar["v"])), "box_kini")
        n_hujan = huj and huj["tingkat"] != "hujan" and huj["persen"]["v"] >= HUJAN_MUNGKIN and bukti("hujan", nilai("persen", bulat(huj["persen"]["v"])), pesan("banding.sekitar_lap", v=bulat(r["lap_hujan"]["v"])) if r["lap_hujan"] else "sebelum_finis", "buruk") or None
        aksi, ban, jenis, isi = r["aksi"], r["ban"], r["rencana"]["k"].split(".")[-1], r["rencana"].get("n") or {}
        if aksi == "box":
            return self._x(2, pesan(f"arti.pit.{jenis}", **{"ban": ban, **isi}), 92, n_keluar, n_loss, n_hujan, lanjut=r["alasan"])
        if aksi == "tahan":
            lap = r["lap"]["v"] if r["lap"] else None
            dekat = lap is not None and lap - p["lap_num"] <= 1
            jawab = pesan("arti.pit.tahan_hujan", lap=bulat(r["lap_hujan"]["v"])) if r["lap_hujan"] and jenis == "tahan_hujan" else r["rencana"]
            return self._x(1, jawab, 58 if dekat else 52 if huj and huj["tingkat"] == "dekat" else 40, n_hujan, n_loss, n_keluar, lanjut=r["alasan"])
        if aksi == "jadwal":
            return self._x(0, pesan("arti.pit.jadwal", lap=isi["lap"], ban=ban), 26, n_loss, n_keluar, n_hujan, lanjut=r["alasan"])
        if aksi == "lanjut":
            return self._x(0, "pit.lanjut_finis" if jenis == "lanjut_finis" else r["rencana"], 9, n_loss, lanjut=r["alasan"])
        return self._x(None, "pit.belum", 6, n_loss, n_keluar, lanjut=r["alasan"])

    def _waktu(self, s: Pesan, h: Pesan, jejak: Pesan | None) -> Pesan:
        if s["session"]["weather"] >= 3 or s["player"]["tyre_compound_name"] in ("Inters", "Wet"):
            return self._x(None, "waktu.basah", 3)
        c = next(iter((s.get("coach") or {}).get("worst_corners") or []), None)
        selisih = h["lap"]["selisih"]["v"] if h["lap"] else None
        n_lap = bukti("lap_akhir", nilai("detik_beda", dibulatkan(selisih, 2)), "lap_terbaik", "buruk" if selisih > .3 else "baik" if selisih <= .05 else "") if selisih is not None and abs(selisih) < 5 else None
        if c and c["time_loss_s"] >= .03:
            rugi, rem, laju, gas = c["time_loss_s"], c.get("brake_delta_m") or 0, c.get("min_speed_delta_kph") or 0, c.get("throttle_delta_m") or 0
            sebab, n = max((("rem", -rem / 8), ("tengah", -laju / 4), ("gas", gas / 10)), key=lambda x: x[1])
            if n < .3:
                sebab = "hilang"
            rinci = {"rem": ("rem_awal", abs(rem)), "tengah": ("lebih_pelan", abs(laju)), "gas": ("lebih_lambat", gas)}.get(sebab)
            return self._x(1 if rugi >= .1 else 0, pesan(f"arti.waktu.{sebab}", di=c["name"], rugi=dibulatkan(rugi, 2)), 36 if rugi >= .1 else 13, rinci and bukti(sebab, nilai(rinci[0], bulat(rinci[1])), "lap_acuan", "buruk"), n_lap)
        if jejak and jejak["rugi"] >= .08:
            return self._x(1 if jejak["rugi"] >= .15 else 0, pesan("arti.waktu.jejak", di=jejak["di"], rugi=dibulatkan(jejak["rugi"], 2)), 34 if jejak["rugi"] >= .15 else 13, bukti("laju", nilai("lebih_pelan" if jejak["laju"] < 0 else "lebih_cepat", bulat(abs(jejak["laju"]))), "lap_terbaik", "buruk" if jejak["laju"] < 0 else ""), n_lap)
        if selisih is None:
            return self._x(None, "waktu.belum", 3)
        return self._x(0, "waktu.setara" if selisih <= .05 else "waktu.rata", 7, n_lap)

    def _energi(self, se: Pesan, h: Pesan) -> Pesan:
        b, e = h["bbm"], h["ers"]
        n_ers = e and bukti("baterai", nilai("persen", bulat(e["pct"]["v"])), "penuh", "buruk" if e["pct"]["v"] < 15 else "")
        if b is None:
            return self._x(None, "energi.belum", 2, n_ers)
        x = b["lebih"]["v"]
        n_bbm = bukti("bensin", nilai("lap_beda", dibulatkan(x)), "finis", "buruk" if x < 0 else "baik" if b["status"] == "aman" else "")
        if b["status"] == "kurang":
            return self._x(2, pesan("arti.energi.kurang", lap=dibulatkan(abs(x))), 81 if x < -.5 else 62, n_bbm, n_ers, lanjut="energi.kurang_lanjut")
        if b["status"] == "tipis":
            return self._x(1, "energi.tipis", 38, n_bbm, n_ers)
        self.lemah = bool(e) and e["pct"]["v"] < (25 if self.lemah else 15)
        if self.lemah:
            return self._x(1, "energi.baterai", 37, n_ers, n_bbm, lanjut="energi.baterai_lanjut")
        return self._x(0, pesan("arti.energi.cukup", lap=dibulatkan(x)), 5, n_bbm, n_ers)

    def _mobil(self, p: Pesan, h: Pesan) -> Pesan:
        d, r = p["damage"], h["rusak"]
        ganggu = "DRS" if d.get("drs_fault") else "ERS" if d.get("ers_fault") else ""
        if not r:
            return self._x(1, pesan("arti.mobil.ganggu", apa=ganggu), 60) if ganggu else self._x(0, "mobil.utuh", 1)
        x, lain = r[0], len(r) - 1
        n = bukti("rusak", nilai("persen", x["pct"]), "berat", "buruk" if x["pct"] >= 40 else "")
        tambah = bukti("lain", nilai("bilangan", lain), "ikut_rusak", "buruk") if lain else None
        sempat = h["pit"] is not None and h["pit"]["aksi"] in ("box", "jadwal", "tahan")
        if x["pct"] >= 40:
            return self._x(2 if sempat else 1, pesan("arti.mobil.berat", bagian=x["bagian"]), 87 if sempat else 57, n, tambah, lanjut="mobil.diganti" if sempat else "mobil.tak_sempat")
        return self._x(1, pesan("arti.mobil.ringan", bagian=x["bagian"]), 41, n, tambah, lanjut="mobil.berikut")
