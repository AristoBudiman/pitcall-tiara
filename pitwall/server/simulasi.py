"""Balapan fiktif berformat LiveSnapshot (sama dengan /ws/live). Deterministik untuk satu benih.

Dipakai mode Simulasi, data contoh, dan replay demo. Semua nama, tim, dan sirkuit karangan.
"""
from __future__ import annotations

import bisect
import math
import random
from dataclasses import dataclass, field
from typing import Any

from .bahasa import UTAMA, penyusun, pesan

KALIMAT = penyusun(UTAMA)
TIM = [("Lintang", "#E8763A"), ("Kirana", "#3E7BFA"), ("Samudra", "#19B5A5"), ("Merapi", "#D8344A"), ("Garuda Muda", "#D9B23C"),
       ("Bimasakti", "#7C8CF0"), ("Cendana", "#3FA45B"), ("Halilintar", "#C9D1D9"), ("Nusa", "#58B9E8"), ("Rajawali", "#B77BE0")]
NAMA = ["Bagas Wiratama", "Dimas Prakoso", "Oder Vandt", "Keva Rinaldi", "Solen Marchetti", "Tao Lindqvist", "Beno Exelby", "Raka Mahendra",
        "Marno Petrov", "Ilham Sasongko", "Joris Hallen", "Vito Carrera", "Sena Adiputra", "Lukas Brandt", "Yuda Permana", "Nilo Ferrand",
        "Arka Saputro", "Emil Strand", "Fajar Nugroho", "Theo Okonkwo"]
TITIK = [(.14, .74), (.4, .78), (.68, .8), (.86, .72), (.88, .55), (.74, .5), (.66, .4), (.76, .27), (.7, .14), (.54, .16), (.49, .34), (.4, .5), (.29, .44), (.32, .24), (.2, .17), (.1, .3), (.08, .54)]
SKALA, STEP, G = 1500.0, 5.0, 9.81
KOMPON = {"S": (16, "Soft", -.55, 5.2), "M": (17, "Medium", 0.0, 3.5), "H": (18, "Hard", .45, 2.5), "I": (7, "Inters", 1.2, 3.0)}   # visual, nama, selisih detik/lap, aus %/lap
CUACA = {0: "Clear", 1: "Light Cloud", 2: "Overcast", 3: "Light Rain", 4: "Heavy Rain", 5: "Storm"}
PEMAIN = 0


class Sirkuit:
    """Kurva tertutup disampel tiap 5 m, dengan profil kecepatan dari kelengkungan."""

    def __init__(self) -> None:
        m, kasar = len(TITIK), []
        for i in range(m * 60):
            f = i / 60
            k, u = int(f), f - int(f)
            a, b, c, d = (TITIK[(k + j) % m] for j in (-1, 0, 1, 2))
            kasar.append(tuple(SKALA * .5 * (2 * b[j] + (c[j] - a[j]) * u + (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * u * u + (3 * b[j] - a[j] - 3 * c[j] + d[j]) * u ** 3) for j in (0, 1)))
        kasar.append(kasar[0])
        s = [0.0]
        for p, q in zip(kasar, kasar[1:]):
            s.append(s[-1] + math.dist(p, q))
        self.n = round(s[-1] / STEP)
        self.panjang = self.n * STEP
        self.xz: list[tuple[float, float]] = []
        for i in range(self.n):
            t = i / self.n * s[-1]
            k = min(bisect.bisect_right(s, t) - 1, len(kasar) - 2)
            u = (t - s[k]) / max(s[k + 1] - s[k], 1e-9)
            self.xz.append((kasar[k][0] + (kasar[k + 1][0] - kasar[k][0]) * u, kasar[k][1] + (kasar[k + 1][1] - kasar[k][1]) * u))
        n = self.n
        self.y = [14 * math.sin(i / n * math.tau + .6) + 6 * math.sin(i / n * 2 * math.tau + 2) for i in range(n)]
        lk = []
        for i in range(n):
            a, b, c = self.xz[i - 3], self.xz[i], self.xz[(i + 3) % n]
            h1, h2 = math.atan2(b[1] - a[1], b[0] - a[0]), math.atan2(c[1] - b[1], c[0] - b[0])
            lk.append(abs((h2 - h1 + math.pi) % math.tau - math.pi) / (3 * STEP))
        lk = [sum(lk[(i + j) % n] for j in range(-3, 4)) / 7 for i in range(n)]
        v = [min(91.0, math.sqrt(2.7 * G / max(k, 1e-4))) for k in lk]
        for _ in range(2):
            for i in range(n):
                v[i] = min(v[i], math.sqrt(v[i - 1] ** 2 + 2 * max(1.5, 13 - .135 * v[i - 1]) * STEP))
            for i in range(n - 1, -1, -1):
                v[i] = min(v[i], math.sqrt(v[(i + 1) % n] ** 2 + 2 * 38 * STEP))
        self.v = v
        self.waktu = [0.0]
        for q in v:
            self.waktu.append(self.waktu[-1] + STEP / q)
        self.dasar = self.waktu[-1]
        self.lurus = [q > 74 for q in v]
        self.tikungan = [i for i in range(n) if v[i] == min(v[(i + j) % n] for j in range(-16, 17)) and v[i] < 62]

    def di(self, s: float, geser: float = 0.0) -> tuple[float, float, float]:
        f = (s % self.panjang) / STEP
        i, u = int(f) % self.n, f - int(f)
        a, b = self.xz[i], self.xz[(i + 1) % self.n]
        dx, dz = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dz) or 1
        return a[0] + dx * u - dz / L * geser, self.y[i] + (self.y[(i + 1) % self.n] - self.y[i]) * u, a[1] + dz * u + dx / L * geser

    def laju(self, s: float) -> float:
        f = (s % self.panjang) / STEP
        i, u = int(f) % self.n, f - int(f)
        return self.v[i] + (self.v[(i + 1) % self.n] - self.v[i]) * u


@dataclass
class Mobil:
    idx: int
    nama: str
    tim: int
    pace: float
    s: float = 0.0
    ban: str = "M"
    aus: float = 0.0
    umur: int = 0
    lap: int = 1
    t_lap: float = 0.0
    akhir: int = 0
    terbaik: int = 0
    pit: int = 0
    pit_t: float = 0.0
    n_pit: int = 0
    mau_pit: str = ""
    lap_pit: int = 99
    ban_pit: str = "H"
    penalti: int = 0
    sektor: list[int] = field(default_factory=lambda: [0, 0])
    v: float = 0.0
    selesai: float = 0.0
    stint: list[list[Any]] = field(default_factory=list)
    posisi_lap: list[int] = field(default_factory=list)
    grid: int = 0


class Balapan:
    """Satu akhir pekan mini: balapan, hasil akhir, jeda, lalu balapan baru dengan benih berikutnya."""

    def __init__(self, benih: int = 7, lap_total: int = 12) -> None:
        self.trek = Sirkuit()
        self.lap_total = lap_total
        self.benih = benih
        self._mulai()

    def _mulai(self) -> None:
        self.rng = r = random.Random(self.benih)
        self.uid = 9_000_000 + self.benih
        self.t = 0.0
        self.fase = "balapan"
        self.t_fase = 0.0
        self.peristiwa: list[dict[str, Any]] = []
        self.radio: list[dict[str, Any]] = []
        urut = list(range(20))
        r.shuffle(urut)
        urut.remove(PEMAIN)
        urut.insert(5, PEMAIN)
        self.mobil = []
        for i in range(20):
            grid = urut.index(i)
            m = Mobil(i, NAMA[i], i // 2, pace=(grid * .052 + r.uniform(-.12, .12)) if i else .10, grid=grid + 1)
            m.s = -8.0 * grid - 12
            m.ban = "M" if i == PEMAIN else r.choice("MMMSSH")
            m.lap_pit = 99 if i == PEMAIN else r.randint(5, 9) if m.ban != "S" else r.randint(4, 6)
            m.ban_pit = "H" if m.ban != "H" else "M"
            m.stint = [[m.ban, 255]]
            self.mobil.append(m)
        self.sc = 0
        self.sc_n = [0, 0]
        self.t_sc = (self.trek.dasar * 7.35, self.trek.dasar * 7.35 + 95)
        self.t_vsc = (self.trek.dasar * 2.6, self.trek.dasar * 2.6 + 38)
        self.t_hujan = self.trek.dasar * 9.6
        self.rusak = {"front_left_wing": 0, "front_right_wing": 0, "rear_wing": 0, "floor": 0, "diffuser": 0, "sidepod": 0}
        self.ers, self.bbm, self.peringatan = 3.1e6, 1.62 * self.lap_total + .9, 0
        self.suhu = [92.0, 91.0, 96.0, 95.0]
        self.rem = [420.0] * 4
        self.panen = [0.0, 0.0, 0.0]
        self.delta: float | None = None
        self.jejak_terbaik: list[float] | None = None
        self.jejak: list[float] = []
        self._catat("SSTA", "Sesi dimulai")
        self._catat("LGOT", "Lampu padam, balapan dimulai")
        self._sekali: set[str] = set()

    # ---------- pembantu ----------
    def _catat(self, kode: str, ringkas: str, **rinci: Any) -> None:
        self.peristiwa.append({"session_time": round(self.t, 2), "frame_identifier": int(self.t * 60), "code": kode, "summary": ringkas, "details": rinci})

    def _bicara(self, aturan: str, p: dict[str, Any], prioritas: str = "UPDATE") -> None:
        """text tetap diisi seperti aplikasi lama; layar menyusun kalimatnya sendiri dari pesan."""
        self.radio.append({"rule": aturan, "priority": {"CRITICAL": 2, "UPDATE": 3, "INFO": 5}[prioritas], "priority_name": prioritas, "text": KALIMAT(p), "pesan": p, "bahasa": UTAMA, "session_time": round(self.t, 2), "lap_num": self.mobil[PEMAIN].lap})

    def _satu(self, kunci: str) -> bool:
        if kunci in self._sekali:
            return False
        self._sekali.add(kunci)
        return True

    @property
    def urutan(self) -> list[Mobil]:
        return sorted(self.mobil, key=lambda m: (m.selesai == 0, m.selesai or -m.s))

    @property
    def hujan(self) -> float:
        return max(0.0, min(1.0, (self.t - self.t_hujan) / 70))

    # ---------- langkah ----------
    def langkah(self, dt: float) -> None:
        self.t += dt
        self.t_fase += dt
        if self.fase == "selesai":
            if self.t_fase > 25:
                self.fase, self.t_fase = "jeda", 0.0
            return
        if self.fase == "jeda":
            if self.t_fase > 30:
                self.benih += 1
                self._mulai()
            return
        self._bendera()
        urut = self.urutan
        for i, m in enumerate(urut):
            self._gerak(m, urut[i - 1] if i else None, dt)
        self._pemain(dt)
        if all(m.selesai for m in self.mobil[:1]) and self.t - self.mobil[PEMAIN].selesai > 14:
            self._catat("SEND", "Sesi berakhir")
            self.fase, self.t_fase = "selesai", 0.0

    def _bendera(self) -> None:
        sc = 1 if self.t_sc[0] <= self.t < self.t_sc[1] else 2 if self.t_vsc[0] <= self.t < self.t_vsc[1] else 0
        if sc != self.sc:
            if sc:
                self.sc_n[sc - 1] += 1
                self._catat("SCAR", "Safety Car keluar" if sc == 1 else "Virtual Safety Car", safety_car_type=sc, event_type=0)
                self._bicara("safety_car", pesan("peringatan.sc_jaga" if sc == 1 else "peringatan.vsc_jaga"), "CRITICAL")
            else:
                self._catat("SCAR", "Safety Car masuk" if self.sc == 1 else "VSC berakhir", safety_car_type=self.sc, event_type=2)
                self._bicara("safety_car", pesan("peringatan.hijau"), "CRITICAL")
            self.sc = sc

    def _gerak(self, m: Mobil, depan: Mobil | None, dt: float) -> None:
        L = self.trek.panjang
        if m.selesai:
            m.v += (30 - m.v) * min(1, dt)
            m.s += m.v * dt
            return
        if m.pit:
            self._di_pit(m, dt)
            return
        _, _, selisih, _ = KOMPON[m.ban]
        rugi = m.pace + selisih + .028 * m.aus + (0 if m.ban == "I" else 7.5 * self.hujan) - (1.2 * self.hujan if m.ban == "I" else 0)
        if m.idx == PEMAIN:
            rugi += .012 * sum(self.rusak.values()) / 2
        rugi += .22 * math.sin(m.idx * 2.1 + m.lap * 1.7)
        v = self.trek.laju(m.s) * self.trek.dasar / (self.trek.dasar + rugi)
        mulai = min(1.0, (self.t + .3) / 7)
        v *= mulai if self.t < 7 else 1
        if self.sc == 2:
            v *= .64
        elif self.sc == 1:
            v = min(v, 46.0 if depan is None or depan.s - m.s < 45 else self.trek.laju(m.s) * .82)
        if depan and not depan.pit and not depan.selesai:
            jarak = depan.s - m.s
            aman = 9 + (.38 if not self.sc else .25) * v
            if 0 < jarak < aman and not (self.t > 10 and not self.sc and self.trek.lurus[int((m.s % L) / STEP) % self.trek.n] and v > depan.v * 1.004 and jarak < 22):
                v = min(v, depan.v * (.97 + .03 * jarak / aman))
        m.v += (v - m.v) * min(1, dt * 6)
        s0 = m.s
        m.s += m.v * dt
        m.t_lap += dt
        d = m.s % L
        for q, bat in enumerate((.335, .67)):
            if (s0 % L) < bat * L <= d and m.s > 0:
                m.sektor[q] = int(m.t_lap * 1000) - (m.sektor[0] if q else 0)
        if m.s >= 0 and math.floor(m.s / L) > math.floor(s0 / L) and s0 > 0:
            self._ganti_lap(m)
        # pemain menuruti pit wall: menahan ban sampai hujan. Lawan tidak, jadi sebagian dari mereka pit dua kali
        masuk = m.lap >= m.lap_pit or (self.sc == 1 and m.lap >= 5 and not m.n_pit and m.idx != PEMAIN) or (self.hujan > .35 and m.ban != "I")
        if masuk and not m.pit and d > L - 190 and m.lap < self.lap_total and not (m.n_pit and m.ban == "I"):
            m.ban_pit = "I" if self.hujan > .2 else m.ban_pit
            m.pit, m.pit_t, m.lap_pit = 1, 0.0, 99

    def _di_pit(self, m: Mobil, dt: float) -> None:
        """Pit lane 80 km/jam dari 190 m sebelum garis sampai 210 m sesudahnya, berhenti di tengah."""
        L, m.t_lap = self.trek.panjang, m.t_lap + dt
        d = m.s % L
        kotak = 40 + m.tim * 9
        di_kotak = d < 300 and d >= kotak
        if di_kotak and m.pit == 1:
            m.v, m.pit, m.pit_t = 0.0, 2, 2.3 + .5 * self.rng.random() + (4 if m.idx == PEMAIN and sum(self.rusak.values()) else 0)
        if m.pit == 2 and m.pit_t > 0:
            m.v, m.pit_t = 0.0, m.pit_t - dt
            if m.pit_t <= 0:
                m.stint[-1][1] = m.lap - 1
                m.stint.append([m.ban_pit, 255])
                m.ban, m.aus, m.umur, m.n_pit, m.v = m.ban_pit, 0.0, 0, m.n_pit + 1, 10.0
                if m.idx == PEMAIN:
                    self.rusak = {k: 0 for k in self.rusak}
                    self.suhu = [78.0] * 4
            return
        m.v += (22.2 - m.v) * min(1, dt * 3)
        s0, m.s = m.s, m.s + m.v * dt
        if math.floor(m.s / L) > math.floor(s0 / L):
            self._ganti_lap(m)
        if 210 < m.s % L < 400 and m.pit == 2:
            m.pit = 0

    def _ganti_lap(self, m: Mobil) -> None:
        m.akhir = int(m.t_lap * 1000)
        if m.idx == PEMAIN:
            if m.lap > 1 and (not m.terbaik or m.akhir < m.terbaik) and len(self.jejak) > self.trek.n * .9:
                self.jejak_terbaik = self.jejak
            self.jejak = []
            self.panen = [0.0, 0.0, 0.0]
        if m.lap > 1 and (not m.terbaik or m.akhir < m.terbaik):
            m.terbaik = m.akhir
        m.posisi_lap.append(self.urutan.index(m) + 1)
        if m.lap >= self.lap_total or any(x.selesai for x in self.mobil):
            m.selesai = self.t
            if not any(x.selesai and x is not m for x in self.mobil):
                self._catat("CHQF", "Bendera finis")
            return
        m.lap, m.t_lap, m.umur, m.sektor = m.lap + 1, 0.0, m.umur + 1, [0, 0]
        m.aus = min(100, m.aus + KOMPON[m.ban][3] * (.45 if self.sc == 1 else 1) * self.rng.uniform(.9, 1.12))
        if m.idx == PEMAIN:
            self._lap_pemain(m)

    def _lap_pemain(self, m: Mobil) -> None:
        if m.lap == 4 and self._satu("sayap"):
            self.rusak["front_left_wing"] = 18
            self._catat("COLL", "Kontak dengan mobil lain")
            self._bicara("damage", pesan("peringatan.rusak_ringan", bagian="front_left_wing"))
        if m.lap == 6 and self._satu("penalti"):
            m.penalti, self.peringatan = 5, 3
            self._catat("PENA", "Penalti 5 detik: melebihi batas lintasan", penalty_type=4, time=5, vehicle_idx=PEMAIN, other_vehicle_idx=255)
            self._bicara("penalty", pesan("peringatan.penalti_jaga", detik=5), "CRITICAL")

    def _pemain(self, dt: float) -> None:
        m, L = self.mobil[PEMAIN], self.trek.panjang
        i = int((m.s % L) / STEP) % self.trek.n
        while len(self.jejak) <= i and len(self.jejak) < self.trek.n and m.s > 0:
            self.jejak.append(m.t_lap)
        if self.jejak_terbaik and i < len(self.jejak_terbaik) and m.s > 0:
            self.delta = round(m.t_lap - self.jejak_terbaik[i], 3)
        self.gas, self.injak = self._pedal(m)
        pakai = 120e3 * 3.2 * self.gas * (1 if self.trek.lurus[i] else 0)
        isi = 118e3 * 3.0 * self.injak + 46e3 * (self.injak > .02) + 30e3
        self.ers = max(2e5, min(4e6, self.ers + (isi - pakai) * dt))
        self.panen[0] += isi * dt
        self.panen[1] += 30e3 * dt
        self.panen[2] += pakai * dt
        self.bbm = max(0, self.bbm - 1.50 * dt / self.trek.dasar * (m.v / 62))
        for w in range(4):
            tuju = 93 + .16 * m.aus + (4 if w < 2 else 2) * (m.ban == "S") + (3.5 if w == 2 else 0) - 26 * self.hujan * (m.ban != "I") - (12 if self.sc else 0)
            self.suhu[w] += (tuju + 5 * self.gas * (w < 2) + 7 * self.injak * (w > 1) - self.suhu[w]) * dt * .06
            self.rem[w] += ((980 if w > 1 else 860) * self.injak + 190 - self.rem[w]) * dt * (.9 if self.injak else .32)

    def _pedal(self, m: Mobil) -> tuple[float, float]:
        if m.pit == 2 and m.v < 1:
            return 0.0, 1.0
        i = int((m.s % self.trek.panjang) / STEP) % self.trek.n
        a = (self.trek.v[(i + 2) % self.trek.n] ** 2 - self.trek.v[i - 1] ** 2) / (6 * STEP)
        return (min(1.0, max(0.0, .42 + a / 9)) if a > -2.5 else 0.0), (min(1.0, max(0.0, (-a - 3) / 30)))

    # ---------- keluaran ----------
    def snapshot(self) -> dict[str, Any]:
        L, urut, p = self.trek.panjang, self.urutan, self.mobil[PEMAIN]
        jeda = self.fase == "jeda"
        mobil = [] if jeda else [self._baris(m, i, urut) for i, m in enumerate(urut)]
        pos = urut.index(p) + 1
        i = int((p.s % L) / STEP) % self.trek.n
        gigi = 0 if p.v < 1 else max(1, min(8, int(p.v * 3.6 / 41) + 1))
        rpm = 4200 if p.v < 1 else int(7600 + 4700 * ((p.v * 3.6 / 41) % 1)) if gigi < 8 else int(min(12300, 9800 + p.v * 26))
        a, b, c = self.trek.xz[i - 2], self.trek.xz[i], self.trek.xz[(i + 2) % self.trek.n]
        belok = ((math.atan2(c[1] - b[1], c[0] - b[0]) - math.atan2(b[1] - a[1], b[0] - a[0]) + math.pi) % math.tau) - math.pi
        vis, nama_ban, _, _ = KOMPON[p.ban]
        aus = [round(p.aus * q, 1) for q in (.96, .92, 1.08, 1.0)]
        cuaca = 0 if self.t < self.t_hujan - 420 else 1 if self.t < self.t_hujan - 200 else 2 if self.hujan <= 0 else 3 if self.hujan < .8 else 4
        rem = max(0.0, (self.t_hujan - self.t) / 60)
        ramal = [{"session_type": 15, "time_offset": o, "weather": 3 if q >= 50 else 2 if q >= 25 else 1, "weather_name": CUACA[3 if q >= 50 else 2 if q >= 25 else 1],
                  "track_temperature": 34 - round(q / 12), "track_temperature_change": 1 if q > 20 else 2, "air_temperature": 25 - round(q / 30), "air_temperature_change": 1 if q > 40 else 2, "rain_percentage": q}
                 for o in (0, 5, 10, 15, 30) for q in [max(3, min(92, round(88 / (1 + math.exp((rem - o) / 2.2)))))]]
        sisa = max(0.0, self.lap_total - p.lap + 1 - (p.s % L) / L if p.s > 0 else self.lap_total)
        lebih = self.bbm / 1.50 - sisa
        kosong = jeda
        return {
            "connected": not jeda, "packets_processed": int(self.t * 60) + 1,
            "session": {
                "session_uid": "0" if kosong else str(self.uid), "packet_format": 2025, "session_time": round(self.t, 3), "track_id": -1, "track_name": "Teluk Kencana",
                "session_type": 0 if kosong else 15, "session_type_name": "Unknown" if kosong else "Race", "formula": 0, "total_laps": self.lap_total, "track_length": int(L),
                "weather": cuaca, "weather_name": CUACA[cuaca], "track_temperature": 34 - round(9 * self.hujan), "air_temperature": 25 - round(3 * self.hujan), "session_time_left": max(0, int(sisa * self.trek.dasar)),
                "session_duration": int(self.lap_total * self.trek.dasar), "pit_speed_limit": 80, "game_paused": False, "safety_car_status": self.sc,
                "safety_car_name": {0: "None", 1: "Full SC", 2: "VSC"}[self.sc], "num_safety_car_periods": self.sc_n[0], "num_virtual_safety_car_periods": self.sc_n[1], "num_red_flag_periods": 0,
                "pit_stop_window_ideal_lap": 7, "pit_stop_window_latest_lap": 9, "pit_stop_rejoin_position": min(20, pos + 5),
                "sector2_lap_distance_start": round(L * .335, 1), "sector3_lap_distance_start": round(L * .67, 1), "forecast_accuracy": 1, "weather_forecast": [] if kosong else ramal},
            "player": {
                "car_index": PEMAIN, "driver_name": p.nama, "position": 0 if kosong else pos, "lap_num": 0 if kosong else p.lap, "lap_distance": round(p.s % L if p.s > 0 else p.s, 1), "speed": round(p.v * 3.6),
                "gear": gigi, "suggested_gear": 0, "rpm": rpm, "max_rpm": 13000, "rev_lights_percent": max(0, min(100, round((rpm - 8600) / 37))), "rev_lights_bit_value": 0,
                "throttle": round(getattr(self, "gas", 0), 3), "brake": round(getattr(self, "injak", 0), 3), "steer": round(max(-1, min(1, belok * 3.2)), 3),
                "drs": self._drs(p, urut), "drs_allowed": self._drs(p, urut), "drs_activation_distance": 0, "engine_temp": 108,
                "current_lap_time_ms": int(p.t_lap * 1000), "last_lap_time_ms": p.akhir, "best_lap_ms": p.terbaik or None, "sector1_ms": p.sektor[0], "sector2_ms": p.sektor[1], "sector": 0 if not p.sektor[0] else 1 if not p.sektor[1] else 2,
                "current_lap_invalid": p.lap == 6 and p.t_lap > 40, "live_delta_s": self.delta, "pit_status": min(p.pit, 2), "num_pit_stops": p.n_pit, "penalties_s": p.penalti, "warnings": self.peringatan,
                "ers_store_energy": round(self.ers), "ers_max_energy": 4e6, "ers_pct": round(self.ers / 4e4, 1), "ers_deploy_mode": 3 if self._drs(p, urut) else 1, "ers_deploy_mode_name": "Overtake" if self._drs(p, urut) else "Medium",
                "ers_harvested_mguk": round(self.panen[0]), "ers_harvested_mguh": round(self.panen[1]), "ers_deployed": round(self.panen[2]),
                "fuel_in_tank": round(self.bbm, 2), "fuel_capacity": 110.0, "fuel_remaining_laps": round(lebih, 2), "fuel_mix": 1, "fuel_mix_name": "Standard", "front_brake_bias": 56,
                "tyre_compound": vis, "tyre_compound_name": nama_ban, "tyre_age_laps": p.umur,
                "wheels": {"order": ["RL", "RR", "FL", "FR"], "surface_temp": [round(x + 6 * math.sin(self.t * .7 + k)) for k, x in enumerate(self.suhu)], "inner_temp": [round(x) for x in self.suhu],
                           "pressure": [round(21.4 + .03 * (x - 90), 2) if k < 2 else round(23.6 + .03 * (x - 90), 2) for k, x in enumerate(self.suhu)], "brake_temp": [round(x) for x in self.rem], "wear": aus,
                           "tyre_damage": [round(x) for x in aus], "brake_damage": [min(9, p.lap // 2)] * 4, "tyre_blisters": [0, 0, max(0, round(p.aus - 18)), 0]},
                "damage": {**self.rusak, "drs_fault": False, "ers_fault": False, "gearbox": min(6, p.lap // 2), "engine": min(8, p.lap // 2), "engine_mguh_wear": 11, "engine_es_wear": 7, "engine_ce_wear": 5, "engine_ice_wear": 14 + p.lap // 3, "engine_mguk_wear": 9, "engine_tc_wear": 12, "engine_blown": False, "engine_seized": False},
                "setup": {"front_wing": 28, "rear_wing": 24, "next_front_wing": 29.0, "on_throttle": 55, "off_throttle": 48, "front_camber": -3.2, "rear_camber": -1.8, "front_toe": .05, "rear_toe": .2, "front_suspension": 33, "rear_suspension": 12, "front_anti_roll_bar": 12, "rear_anti_roll_bar": 5, "front_suspension_height": 20, "rear_suspension_height": 45, "brake_pressure": 97, "brake_bias": 56, "engine_braking": 50, "tyre_pressure": [21.0, 21.0, 23.2, 23.2], "ballast": 0, "fuel_load": round(1.62 * self.lap_total + .9, 2)},
                "motion_ex": {"suspension_position": [round(18 + 3 * math.sin(self.t * 5 + k), 2) for k in range(4)], "suspension_velocity": [round(11 * math.cos(self.t * 5 + k), 2) for k in range(4)], "wheel_speed": [round(p.v, 1)] * 4,
                              "wheel_slip_ratio": [round(.03 * getattr(self, "gas", 0), 3)] * 2 + [round(-.05 * getattr(self, "injak", 0), 3)] * 2, "wheel_slip_angle": [round(belok, 3)] * 4, "wheel_vert_force": [4200.0] * 4,
                              "front_aero_height": .032, "rear_aero_height": .061, "front_roll_angle": round(belok * .2, 4), "rear_roll_angle": round(belok * .24, 4), "front_wheels_angle": round(belok * 2, 3)},
                "tyre_sets": {"fitted_idx": p.n_pit, "sets": self._set_ban(p)},
                "stints": [{"stint": k + 1, "end_lap": e, "actual_compound": KOMPON[b][0], "visual_compound": KOMPON[b][0], "compound_name": KOMPON[b][1]} for k, (b, e) in enumerate(p.stint)]},
            "cars": mobil,
            "track_outline": [] if kosong or p.lap < 2 else [[round(x, 1), round(z, 1)] for x, z in self.trek.xz[:: -(-self.trek.n // 200)]],
            "events": self.peristiwa[-40:][::-1],
            "final_classification": self._hasil() if self.fase == "selesai" else [],
            "lap_positions": self._posisi_lap(),
            "time_trial": None, "lobby": [],
            "coach": self._pelatih(p),
            "alerts": {"enabled": True, "last_alert": self.radio[-1] if self.radio else None, "recent_alerts": self.radio[-15:][::-1]},
            "voice": None,
        }

    def _drs(self, m: Mobil, urut: list[Mobil]) -> bool:
        i = urut.index(m)
        if not i or self.sc or self.hujan > .2 or m.lap < 2 or m.pit:
            return False
        return 0 < urut[i - 1].s - m.s < m.v * 1.0 and self.trek.lurus[int((m.s % self.trek.panjang) / STEP) % self.trek.n]

    def _baris(self, m: Mobil, i: int, urut: list[Mobil]) -> dict[str, Any]:
        def gap(a: Mobil) -> int:
            return max(0, int((a.s - m.s) / max(24.0, (self.trek.panjang / self.trek.dasar) * (.62 if self.sc else 1)) * 1000))
        geser = 11.0 if m.pit else 1.6 * math.sin(m.idx * 1.9 + m.s / 260)
        x, y, z = self.trek.di(m.s, geser)
        vis, nama, _, _ = KOMPON[m.ban]
        singkat = "".join(c for c in m.nama.split()[-1] if c.isalpha())[:3].upper()
        return {"car_index": m.idx, "is_player": m.idx == PEMAIN, "is_teammate": m.idx == 1, "driver_name": m.nama, "driver_short": singkat, "team_id": 104 if m.tim == 0 else 60 + m.tim, "team_name": TIM[m.tim][0], "team_color": TIM[m.tim][1],
                "race_number": 7 + m.idx * 3, "position": i + 1, "lap_num": m.lap, "lap_distance": round(m.s % self.trek.panjang if m.s > 0 else m.s, 1), "gap_front_ms": gap(urut[i - 1]) if i else 0, "gap_leader_ms": gap(urut[0]) if i else 0,
                "last_lap_ms": m.akhir, "current_lap_ms": int(m.t_lap * 1000), "tyre_compound": vis, "tyre_compound_name": nama, "tyre_age_laps": m.umur, "pit_status": min(m.pit, 2), "num_pit_stops": m.n_pit, "penalties_s": m.penalti,
                "warnings": self.peringatan if m.idx == PEMAIN else (m.idx * 7) % 3, "drs": self._drs(m, urut), "x": round(x, 1), "z": round(z, 1), "y": round(y, 1)}

    def _set_ban(self, p: Mobil) -> list[dict[str, Any]]:
        out = []
        for k, (b, dipakai) in enumerate((("M", True), ("H", False), ("H", False), ("S", False), ("M", False), ("I", False))):
            pasang = k == {"M": 0, "H": 1, "I": 5, "S": 3}[p.ban]
            out.append({"index": k, "actual_compound": KOMPON[b][0], "visual_compound": KOMPON[b][0], "compound_name": KOMPON[b][1], "wear": round(p.aus) if pasang else 0, "available": not pasang and not (k == 0 and p.n_pit),
                        "life_span": max(0, {"S": 9, "M": 14, "H": 20, "I": 15}[b] - (p.umur if pasang else 0)), "usable_life": {"S": 9, "M": 14, "H": 20, "I": 15}[b], "lap_delta_ms": int(KOMPON[b][2] * 1000), "fitted": pasang})
        return out

    def _posisi_lap(self) -> dict[str, Any] | None:
        n = max(len(m.posisi_lap) for m in self.mobil)
        if not n:
            return None
        return {"num_laps": n, "lap_start": 0, "series": [{"car_index": m.idx, "driver_name": m.nama, "is_player": m.idx == PEMAIN, "positions": m.posisi_lap + [0] * (n - len(m.posisi_lap))} for m in self.mobil]}

    def _hasil(self) -> list[dict[str, Any]]:
        poin = [25, 18, 15, 12, 10, 8, 6, 4, 2, 1]
        return [{"car_index": m.idx, "is_player": m.idx == PEMAIN, "driver_name": m.nama, "position": i + 1, "grid_position": m.grid, "num_laps": m.lap, "points": poin[i] if i < 10 else 0, "num_pit_stops": m.n_pit, "result_status": 3,
                 "best_lap_time_ms": m.terbaik, "total_race_time": round(m.selesai or self.t, 3), "penalties_time": m.penalti,
                 "stints": [{"visual_compound": KOMPON[b][0], "compound_name": KOMPON[b][1], "end_lap": e} for b, e in m.stint]} for i, m in enumerate(self.urutan)]

    def _pelatih(self, p: Mobil) -> dict[str, Any]:
        tik, met = [], []
        for k, i in enumerate(self.trek.tikungan[:14]):
            apex, v = i * STEP, self.trek.v[i] * 3.6
            tik.append({"corner_number": k + 1, "name": f"T{k + 1}", "brake_start_m": max(0, apex - 95), "apex_m": apex, "throttle_on_m": apex + 25, "exit_end_m": apex + 125})
            if p.lap < 3:
                continue
            q = math.sin(k * 3.7 + p.lap * 1.3)
            met.append({"corner_number": k + 1, "name": f"T{k + 1}", "brake_start_m": apex - 95 + 6 * q, "ref_brake_start_m": apex - 95, "brake_delta_m": round(6 * q, 1), "brake_peak": .93, "ref_brake_peak": .96, "brake_duration_m": 80, "min_speed_kph": round(v - 3 * abs(q), 1), "ref_min_speed_kph": round(v, 1),
                        "min_speed_delta_kph": round(-3 * abs(q), 1), "throttle_on_m": apex + 25 + 8 * abs(q), "ref_throttle_on_m": apex + 25, "throttle_delta_m": round(8 * abs(q), 1), "exit_speed_kph": round(v * 1.35 - 4 * abs(q), 1), "ref_exit_speed_kph": round(v * 1.35, 1), "exit_speed_delta_kph": round(-4 * abs(q), 1),
                        "min_gear": max(2, int(v / 41) + 1), "ref_min_gear": max(2, int(v / 41) + 1), "time_loss_s": round(.16 * q * q * (1 if q > 0 else .3) - .01, 3)})
        buruk = sorted(met, key=lambda m: -m["time_loss_s"])[:3]
        aba = [{"corner_number": m["corner_number"], "corner_name": m["name"], "reason": "brake_early", "time_loss_s": m["time_loss_s"], "text": KALIMAT(q := pesan("aba.rem_lambat", t=m["name"])), "pesan": q, "bahasa": UTAMA, "trigger_distance_m": 250.0, "source_lap": p.lap - 1, "delivered_lap": None, "delivered_at_session_time": None, "delivered_at_distance_m": None} for m in buruk if m["time_loss_s"] > .08]
        return {"enabled": True, "reference_mode": "best", "min_time_loss_s": .12, "cue_lead_m": 250, "quiet_gap_s": 1.0, "quiet_reason": "safety_car" if self.sc else None, "track_id": -1,
                "reference": {"mode": "best", "lap_id": None, "lap_time_ms": p.terbaik, "source_lap_ids": []} if p.terbaik else None, "corners": tik, "last_analyzed_lap_number": p.lap - 1 if met else None,
                "worst_corners": buruk, "corner_metrics": met, "pending_cues": aba, "last_cue": {**aba[0], "delivered_lap": p.lap} if aba else None, "recent_cues": [{**a, "delivered_lap": p.lap} for a in aba], "voice_queue": []}
