"""Semua angka turunan. Deterministik: masukan snapshot berurutan, keluaran kamus yang bisa diperiksa.

Setiap angka berbentuk {"v": nilai, "est": True bila perkiraan} atau None bila datanya memang belum ada.
Jam yang dipakai adalah session_time dari game, jadi flashback dan replay cepat tetap benar.
"""
from __future__ import annotations

from statistics import median
from typing import Any

from .jejak import Jejak
from .strategi import HUJAN_YAKIN, Keadaan, tentukan

Snap = dict[str, Any]
BAGIAN = ("front_left_wing", "front_right_wing", "rear_wing", "floor", "diffuser", "sidepod")   # namanya di katalog bahasa, kunci "bagian.*"
RODA = ("RL", "RR", "FL", "FR")
BALAP = range(15, 18)


def angka(v: float | None, est: bool = False) -> dict[str, Any] | None:
    return None if v is None else {"v": round(float(v), 3), **({"est": True} if est else {})}


def lereng(titik: list[tuple[float, float]]) -> float | None:
    """Kemiringan regresi linear; None bila titiknya kurang atau rentangnya nol."""
    n = len(titik)
    if n < 2:
        return None
    mx, my = sum(x for x, _ in titik) / n, sum(y for _, y in titik) / n
    d = sum((x - mx) ** 2 for x, _ in titik)
    return None if d < 1e-9 else sum((x - mx) * (y - my) for x, y in titik) / d


def kemajuan(m: dict[str, Any], panjang: float) -> float:
    """Posisi dalam lap pecahan, misalnya 7.42."""
    return m["lap_num"] - 1 + (max(0.0, m["lap_distance"]) / panjang if panjang else 0.0)


def penalti_berlaku(detik: Any) -> int | None:
    """255 di data game berarti tidak berlaku."""
    return None if detik in (None, 255) or detik < 0 else int(detik)


class Pengukur:
    """Menyimpan riwayat secukupnya untuk menghitung laju aus, tren gap, dan pit loss."""

    def __init__(self, batas_aus: float = 65.0, margin_bbm: float = 0.3, gap_undercut: float = 2.5) -> None:
        self.batas_aus, self.margin_bbm, self.gap_undercut = batas_aus, margin_bbm, gap_undercut
        self.ulang("")

    def ulang(self, uid: str) -> None:
        self.uid = uid
        self.t = 0.0
        self.aus: list[tuple[float, float, float]] = []          # waktu, kemajuan, aus maksimum
        self.gap: dict[str, list[tuple[float, float, float, int]]] = {"depan": [], "belakang": []}   # waktu, kemajuan, ms, car_index
        self.lap: list[tuple[int, int, int]] = []                # lap, waktu ms, umur ban
        self.pit_masuk: dict[int, tuple[float, float, int]] = {}  # car -> waktu, gap ke pemimpin, pemimpin
        self.pit_keluar: dict[int, float] = {}
        self.gap_lalu: dict[int, list[tuple[float, float]]] = {}   # car -> gap ke pemimpin beberapa detik terakhir
        self.loss: list[tuple[float, float]] = []                # waktu, detik
        self.sc_terakhir = -99.0
        self.jejak = Jejak()
        self.uc_nyala = False                                    # histeresis supaya undercut tidak berkedip
        self.lap_basah: float | None = None                      # lap hujan yang sedang dipegang, supaya rencana tidak bolak-balik

    def terima(self, s: Snap) -> None:
        se, p, cars = s["session"], s["player"], s["cars"]
        t, uid = float(se["session_time"]), se["session_uid"]
        if uid != self.uid:
            self.ulang(uid)
        if t < self.t - 0.5:   # flashback: buang semua catatan dari masa yang dibatalkan
            self.aus = [x for x in self.aus if x[0] <= t]
            self.gap = {k: [x for x in v if x[0] <= t] for k, v in self.gap.items()}
            self.loss = [x for x in self.loss if x[0] <= t]
            self.lap = [x for x in self.lap if x[0] < p["lap_num"]]
            self.pit_masuk.clear()
            self.pit_keluar.clear()
            self.gap_lalu.clear()
            self.jejak.mundur()
        self.t = t
        L = float(se["track_length"] or 0)
        saya = next((c for c in cars if c["is_player"]), None)
        if saya is None or not L:
            return
        if se["safety_car_status"]:
            self.sc_terakhir = t
        k = kemajuan(saya, L)
        self._catat_aus(t, k, p)
        self._catat_gap(t, k, cars, saya, tenang=t - self.sc_terakhir > 20)
        self._catat_lap(p, saya)
        self.jejak.terima(s)
        self._catat_pit(t, cars, bersih=t - self.sc_terakhir > 60)

    def _catat_aus(self, t: float, k: float, p: dict[str, Any]) -> None:
        w = max(p["wheels"]["wear"], default=0.0)
        if self.aus and w < self.aus[-1][2] - 3:   # ban baru
            self.aus = []
        if not self.aus or k - self.aus[-1][1] >= 0.1:
            self.aus = [*self.aus[-60:], (t, k, w)]

    def _catat_gap(self, t: float, k: float, cars: list[dict[str, Any]], saya: dict[str, Any], tenang: bool) -> None:
        i = cars.index(saya)
        for arah, lawan, g in (("depan", cars[i - 1] if i else None, saya["gap_front_ms"]), ("belakang", cars[i + 1] if i + 1 < len(cars) else None, cars[i + 1]["gap_front_ms"] if i + 1 < len(cars) else 0)):
            r = self.gap[arah]
            if lawan is None or lawan["pit_status"] or saya["pit_status"] or not tenang or g <= 0:
                self.gap[arah] = []
                continue
            if r and r[-1][3] != lawan["car_index"]:
                r = []
            if not r or k - r[-1][1] >= 0.08:
                r = [*r[-40:], (t, k, float(g), lawan["car_index"])]
            self.gap[arah] = r

    def _catat_lap(self, p: dict[str, Any], saya: dict[str, Any]) -> None:
        n, ms = p["lap_num"] - 1, p["last_lap_time_ms"]
        if n >= 2 and ms > 0 and (not self.lap or self.lap[-1][0] < n) and self.t - self.sc_terakhir > 90 and not saya["pit_status"] and p["tyre_age_laps"] >= 2:
            self.lap = [*self.lap[-20:], (n, ms, p["tyre_age_laps"] - 1)]

    def _catat_pit(self, t: float, cars: list[dict[str, Any]], bersih: bool) -> None:
        if not cars:
            return
        pemimpin = cars[0]["car_index"]
        for c in cars[1:]:
            i = c["car_index"]
            if c["pit_status"]:
                if i not in self.pit_masuk:
                    # gap dari game melonjak tepat saat masuk pit, jadi dipakai nilai tenang beberapa detik sebelumnya
                    tenang = [g for w, g in self.gap_lalu.pop(i, []) if t - 8 <= w <= t - 2]
                    self.pit_masuk[i] = (t, median(tenang) if len(tenang) >= 3 else -1.0, pemimpin)
                self.pit_keluar.pop(i, None)
            elif i not in self.pit_masuk:
                r = self.gap_lalu.setdefault(i, [])
                if not r or t - r[-1][0] >= .9:
                    r.append((t, c["gap_leader_ms"] / 1000))
                    del r[:-10]
            else:
                self.pit_keluar.setdefault(i, t)
                if t - self.pit_keluar[i] > 12:   # tunggu gap stabil setelah keluar
                    t0, g0, p0 = self.pit_masuk.pop(i)
                    self.pit_keluar.pop(i)
                    d = c["gap_leader_ms"] / 1000 - g0
                    if bersih and g0 >= 0 and p0 == pemimpin and not cars[0]["pit_status"] and 10 < d < 45 and t - t0 < 90:
                        self.loss.append((t, d))

    # ---------- hasil ----------
    def laju_aus(self) -> float | None:
        if len(self.aus) < 3 or self.aus[-1][1] - self.aus[0][1] < 0.9:
            return None
        g = lereng([(k, w) for _, k, w in self.aus])
        return g if g and g > 0.05 else None

    def tren(self, arah: str) -> float | None:
        r = self.gap[arah]
        r = [x for x in r if x[1] >= r[-1][1] - 3] if r else r
        if len(r) < 6 or r[-1][1] - r[0][1] < 0.7:
            return None
        g = lereng([(k, v) for _, k, v, _ in r])
        return None if g is None else g / 1000

    def degradasi(self) -> float | None:
        """Detik per lap yang hilang karena umur ban, dari lap bersih pada stint ini."""
        x = [(u, ms / 1000) for _, ms, u in self.lap]
        i = max((j for j in range(1, len(x)) if x[j][0] <= x[j - 1][0]), default=0)
        x = x[i:]
        if len(x) < 3:
            return None
        g = lereng(x)
        return g if g is not None and 0 < g < 1.5 else None

    def pit_loss(self) -> float | None:
        return median(d for _, d in self.loss[-6:]) if self.loss else None

    def hasil(self, s: Snap) -> dict[str, Any]:
        se, p, cars = s["session"], s["player"], s["cars"]
        saya = next((c for c in cars if c["is_player"]), None)
        balapan = s.get("connected") and se["session_uid"] != "0"
        kosong = {"suasana": "santai", "ban": None, "gap": {"depan": None, "belakang": None}, "pit": None, "hujan": None, "bbm": None, "ers": None, "rusak": [], "lap": None}
        if not balapan or saya is None:
            return kosong
        i, w = cars.index(saya), p["wheels"]
        maks, laju = max(w["wear"], default=0.0), self.laju_aus()
        panas = max(range(4), key=lambda j: w["inner_temp"][j]) if any(w["inner_temp"]) else None
        ban = {"aus": angka(maks), "laju": angka(laju, True), "sisa": angka(max(0.0, (self.batas_aus - maks) / laju), True) if laju else None,
               "terpanas": None if panas is None else {"roda": RODA[panas], "suhu": w["inner_temp"][panas]}}
        gap = {a: self._gap(a, c, g) for a, c, g in (("depan", cars[i - 1] if i else None, saya["gap_front_ms"]), ("belakang", cars[i + 1] if i + 1 < len(cars) else None, cars[i + 1]["gap_front_ms"] if i + 1 < len(cars) else 0))}
        terbaik, akhir, lebih = p["best_lap_ms"], p["last_lap_time_ms"], p["fuel_remaining_laps"]
        return {
            "acuan": self.jejak.laju_acuan(), "lap_selesai": self.jejak.selesai, "suasana": "santai" if s.get("final_classification") else "siaga", "ban": ban, "gap": gap, "pit": self._pit(s, cars, i, ban, gap), "hujan": self._hujan(se),
            "bbm": {"lebih": angka(lebih), "status": "kurang" if lebih <= -0.1 else "tipis" if lebih < self.margin_bbm else "aman"} if p["fuel_in_tank"] > 0 else None,
            "ers": {"pct": angka(p["ers_pct"])}, "rusak": sorted(({"bagian": k, "pct": int(p["damage"][k])} for k in BAGIAN if p["damage"][k] > 0), key=lambda x: -x["pct"]),
            "lap": {"selisih": angka((akhir - terbaik) / 1000)} if terbaik and akhir else None,
        }

    def _gap(self, arah: str, c: dict[str, Any] | None, ms: float) -> dict[str, Any] | None:
        if c is None:
            return None
        return {"kode": c.get("driver_short") or c["driver_name"][:3].upper(), "nama": c["driver_name"], "car_index": c["car_index"], "ms": angka(ms) if ms > 0 else None, "tren": angka(self.tren(arah), True), "ban": c["tyre_compound_name"], "umur": c["tyre_age_laps"]}

    def _hujan(self, se: dict[str, Any]) -> dict[str, Any] | None:
        if se["weather"] >= 3:
            return {"persen": angka(100), "menit": angka(0), "tingkat": "hujan"}
        f = [x for x in se["weather_forecast"] if x["session_type"] == se["session_type"]]
        if not f:
            return None
        puncak = max(x["rain_percentage"] for x in f)
        datang = next((x["time_offset"] for x in f if x["rain_percentage"] >= 45), None)
        return {"persen": angka(puncak, True), "menit": angka(datang, True), "tingkat": "aman" if datang is None and puncak < 25 else "dekat" if datang is not None and datang <= 10 else "waspada"}

    def _pit(self, s: Snap, cars: list[dict[str, Any]], i: int, ban: dict[str, Any], gap: dict[str, Any]) -> dict[str, Any] | None:
        se, p, saya = s["session"], s["player"], cars[i]
        if se["session_type"] not in BALAP or not se["total_laps"]:
            return None
        loss, ideal, akhir, lap, n = self.pit_loss(), se["pit_stop_window_ideal_lap"], se["pit_stop_window_latest_lap"], p["lap_num"], se["total_laps"]
        keluar = None
        if loss is not None:
            jarak, turun = 0.0, 0
            for c in cars[i + 1:]:
                jarak += c["gap_front_ms"] / 1000
                if jarak < loss and not c["pit_status"]:
                    turun += 1
            keluar = angka(saya["position"] + turun, True)
        elif se["pit_stop_rejoin_position"] > 0:
            keluar = angka(se["pit_stop_rejoin_position"], True)
        deg, d, uc = self.degradasi(), gap["depan"], None
        if deg and d and d["ms"] and d["umur"] >= 4 and not cars[i - 1]["pit_status"]:
            # keuntungan satu lap dengan ban baru dibanding lawan yang tetap di ban lamanya
            untung = deg * d["umur"] - d["ms"]["v"] / 1000
            self.uc_nyala = untung > (-.15 if self.uc_nyala else .15)
            if self.uc_nyala:
                uc = {"kode": d["kode"], "car_index": d["car_index"], "untung": angka(untung, True)}
        sisa, kanan = ban["sisa"]["v"] if ban["sisa"] else None, n - lap
        slick = next((x["compound_name"] for x in sorted((p.get("tyre_sets") or {}).get("sets", []), key=lambda x: x["wear"]) if x["available"] and x["life_span"] >= max(1, kanan - 1) and x["compound_name"] in ("Soft", "Medium", "Hard")), "")
        kini = max(0.0, lap - 1 + (max(0.0, p["lap_distance"]) / se["track_length"] if se["track_length"] else 0.0))
        lh, persen = self.lap_hujan(se, p, cars, kini)
        sayap = max(((b, int(p["damage"][b])) for b in BAGIAN if "wing" in b), key=lambda x: x[1], default=None)
        r = tentukan(Keadaan(lap=kini, total=n, ban=p["tyre_compound_name"], aus=ban["aus"]["v"] if ban["aus"] else None, batas_aus=self.batas_aus, sisa=sisa, n_pit=p["num_pit_stops"], loss=loss, ideal=ideal, akhir=akhir, basah=se["weather"] >= 3,
                             hujan_lap=lh, hujan_persen=persen, sc=se["safety_car_status"], undercut={"kode": uc["kode"], "untung": uc["untung"]["v"]} if uc and d and d["ms"]["v"] <= self.gap_undercut * 1000 else None, rusak=sayap if sayap and sayap[1] else None, slick=slick))
        return {"loss": angka(loss, True), "keluar": keluar, "undercut": uc and {**uc, "dipakai": r["sebab"] == "undercut"}, "rencana": r["rencana"], "alasan": r["alasan"], "aksi": r["aksi"], "sebab": r["sebab"],
                "lap": angka(r["lap"], True), "lap_hujan": angka(r["lap_hujan"], True), "ban": r["ban"]}

    def lap_hujan(self, se: dict[str, Any], p: dict[str, Any], cars: list[dict[str, Any]], kini: float) -> tuple[float | None, float]:
        """Lap saat peluang hujan melewati batas yakin, dan puncak peluang sebelum finis. Prakiraan dalam menit diubah dengan waktu lap."""
        # lap terbaik lebih tenang daripada lap terakhir (Safety Car). Sebelum ada lap, dipakai laju rata-rata F1 sekitar 62 m per detik
        ms = p["best_lap_ms"] or p["last_lap_time_ms"] or (cars[0]["last_lap_ms"] if cars else 0) or se["track_length"] / 62 * 1000
        f = [(x["time_offset"], x["rain_percentage"]) for x in se["weather_forecast"] if x["session_type"] == se["session_type"]]
        if not ms or not f:
            return None, float(max((q for _, q in f), default=0))
        sampai = (se["total_laps"] - kini) * ms / 60000
        tiba = None
        for a, b in zip([(0, 0), *f], f):
            if b[1] >= HUJAN_YAKIN:
                # di antara dua titik prakiraan peluangnya dianggap naik lurus
                tiba = b[0] if a[1] >= HUJAN_YAKIN or b[1] == a[1] else a[0] + (b[0] - a[0]) * (HUJAN_YAKIN - a[1]) / (b[1] - a[1])
                break
        baru = kini + tiba * 60000 / ms if tiba is not None else None
        if baru is None or self.lap_basah is None or abs(baru - self.lap_basah) > .9 or self.lap_basah < kini:
            self.lap_basah = baru
        return self.lap_basah, float(max((q for m, q in f if m <= sampai + 2), default=0))
