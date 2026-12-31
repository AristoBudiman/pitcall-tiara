"""Mobil di sekitar pemain di lintasan, terpisah dari urutan klasemen: siapa yang akan disusul satu lap, dan siapa yang akan menyusul satu lap.

Klasemen hanya tahu lawan posisi. Pemimpin balapan bisa punya "tidak ada mobil di depan" menurut klasemen padahal lima mobil yang tertinggal satu lap
sedang berjalan tepat di depannya. Di sini jaraknya dihitung dari jarak tempuh total dan jarak fisik di lintasan.

beda = berapa lap mobil itu tertinggal dari pemain bila ia di depan, atau unggul atas pemain bila ia di belakang. 0 berarti lawan posisi biasa.
Bendera biru hanya disebut bila game mengirimkannya (vehicle_fia_flags bernilai 2). Yang dihitung dari posisi disebut "tertinggal satu lap".
"""
from __future__ import annotations

from typing import Any

from .bahasa import pesan

Data = dict[str, Any]
BALAP, LATIHAN = range(15, 18), range(1, 15)
BIRU = 2
DEKAT = 2.5         # detik; mobil tertinggal lap dikabarkan mulai jarak ini
MELAP = 3.0         # detik; peringatan awal bila yang satu lap lebih cepat mendekat
TAMPAK = 12.0       # detik; lebih jauh dari ini jalannya memang kosong
BERIRING = 1.6      # detik antar mobil supaya dianggap satu rombongan
RAPAT = 3.0         # detik; pesaing di belakang sedekat ini ikut disebut
CEPAT = .18         # latihan: jarak yang habis tiap detik supaya disebut mendekat cepat
LANGKAH = 25.0


def total(c: Data, L: float) -> float:
    return (c["lap_num"] - 1) * L + c["lap_distance"]


class Lintas:
    def __init__(self) -> None:
        self.ulang("")

    def ulang(self, uid: str) -> None:
        self.uid, self.t, self.total_lap = uid, -1.0, 0
        self.sisi: dict[int, float] = {}                          # car -> jarak bertanda ke pemain, meter; positif di depan
        self.jejak: dict[int, list[tuple[float, float]]] = {}     # car -> (waktu, jarak tempuh total) beberapa detik terakhir
        self.jarak: dict[int, list[tuple[float, float]]] = {}     # car -> (waktu, detik ke pemain) untuk laju mendekat
        self.dilap: dict[int, float] = {}                         # car -> kapan pertama kali tertinggal satu lap dari pemain
        self.melewati: list[tuple[float, int, int]] = []          # waktu, car, beda lap: yang disusul di lintasan
        self.kabar_terakhir: dict[tuple[str, int], tuple[int, float]] = {}   # (jenis, car) -> lap pemain dan waktunya
        self.salip: dict[int, float] = {}                         # nomor frame event overtake -> waktu, untuk posisi
        self.disalip: dict[int, float] = {}
        self.penyusul: dict[int, float] = {}                      # car yang sudah diperingatkan akan melewati pemain
        self.pit: dict[int, float] = {}                           # car -> waktu berhenti terlama di kunjungan pit yang sedang berjalan
        self.pit_selesai: list[tuple[float, int, float]] = []     # waktu, car, detik berhenti
        self.biru = False
        self.kini: Data | None = None
        self.nama: dict[int, tuple[str, str]] = {}

    def _mundur(self, t: float) -> None:
        self.sisi, self.jejak, self.jarak, self.pit, self.penyusul = {}, {}, {}, {}, {}
        self.dilap = {k: v for k, v in self.dilap.items() if v <= t}
        self.melewati = [x for x in self.melewati if x[0] <= t]
        self.kabar_terakhir = {k: v for k, v in self.kabar_terakhir.items() if v[1] <= t}
        self.salip = {k: v for k, v in self.salip.items() if v <= t}
        self.disalip = {k: v for k, v in self.disalip.items() if v <= t}
        self.pit_selesai = [x for x in self.pit_selesai if x[0] <= t]

    # ---------- tiap snapshot ----------
    def terima(self, s: Data) -> None:
        se, cars = s["session"], s["cars"]
        t, L = float(se["session_time"]), float(se["track_length"] or 0)
        if se["session_uid"] != self.uid:
            self.ulang(se["session_uid"])
        if t < self.t - .5:
            self._mundur(t)
        for c in cars:   # sebelum jeda diperiksa: di awal sesi mobil bisa datang saat waktunya belum bergerak
            self.nama[c["car_index"]] = (c.get("driver_short") or c["driver_name"][:3].upper(), c["driver_name"])
        if t == self.t:   # permainan dijeda: tidak ada yang bergerak
            return
        self.t = t
        self.total_lap = se["total_laps"] if se["session_type"] in BALAP else 0
        saya = next((c for c in cars if c["is_player"]), None)
        if saya is None or not L:
            return
        for c in cars:
            i = c["car_index"]
            r = self.jejak.setdefault(i, [])
            x = total(c, L)
            if r and x < r[-1][1] - 50:   # nomor lap dan jaraknya sesaat tidak cocok, atau mobilnya dipindah game
                r.clear()
            r.append((t, x))
            while len(r) > 2 and t - r[0][0] > 4:
                r.pop(0)
            self._pit(t, c)
        for e in s.get("events") or []:
            if e["code"] == "OVTK":
                d = e["details"]
                if d.get("overtaking_vehicle_idx") == saya["car_index"]:
                    self.salip.setdefault(e["frame_identifier"], e["session_time"])
                elif d.get("being_overtaken_vehicle_idx") == saya["car_index"]:
                    self.disalip.setdefault(e["frame_identifier"], e["session_time"])
        if se["session_type"] in BALAP and not saya["pit_status"]:
            self._catat_lewat(t, L, cars, saya)
        else:
            self.sisi = {}

    def _pit(self, t: float, c: Data) -> None:
        i, ms = c["car_index"], c.get("pit_stop_ms") or 0
        if c["pit_status"]:
            self.pit[i] = max(self.pit.get(i, 0.0), ms / 1000)
        elif i in self.pit:
            d = self.pit.pop(i)
            if 1.5 <= d <= 90:
                self.pit_selesai.append((t, i, d))

    def _catat_lewat(self, t: float, L: float, cars: list[Data], saya: Data) -> None:
        aku = total(saya, L)
        for c in cars:
            i = c["car_index"]
            if c is saya:
                continue
            j = (c["lap_distance"] - saya["lap_distance"] + L / 2) % L - L / 2
            lama = self.sisi.get(i)
            self.sisi[i] = j
            if c["pit_status"] or not self.jalan(c):
                continue
            if aku - total(c, L) >= L and i not in self.dilap:
                self.dilap[i] = t
            if lama is not None and lama > 0 >= j and max(abs(lama), abs(j)) < 400 and aku - total(c, L) >= L * .9:
                self.melewati.append((t, i, max(1, round((aku - total(c, L)) / L))))

    def jalan(self, c: Data) -> bool:
        """Mobilnya sungguh berjalan dan belum finis atau keluar dari balapan; tidak berhenti di pinggir atau di garasi."""
        if c.get("result_status") not in (None, 0, 2) or self.total_lap and c["lap_num"] > self.total_lap:
            return False
        r = self.jejak.get(c["car_index"], [])
        return len(r) < 2 or r[-1][0] - r[0][0] < 2.5 or (r[-1][1] - r[0][1]) / (r[-1][0] - r[0][0]) > 8

    # ---------- hasil ----------
    def hasil(self, s: Data, h: Data, acuan: dict[int, tuple[Any, ...]] | None = None) -> Data | None:
        """None di luar sesi, sebelum lap pertama berjalan, dan setelah finis."""
        se, p, cars = s["session"], s["player"], s["cars"]
        L, saya = float(se["track_length"] or 0), next((c for c in cars if c["is_player"]), None)
        self.kini = None
        if saya is None or not L or s.get("final_classification") or not saya["lap_num"] or se["session_type"] not in (*BALAP, *LATIHAN):
            return None
        balap = se["session_type"] in BALAP
        if balap and se["total_laps"] and saya["lap_num"] > se["total_laps"] or saya.get("result_status") not in (None, 0, 2):
            return None
        ms_lap = p["best_lap_ms"] or p["last_lap_time_ms"] or L / 62 * 1000
        aku, dl = total(saya, L), saya["lap_distance"] % L

        def detik(m: float, mulai: float) -> float:
            """Waktu untuk menempuh m meter mulai titik itu, menurut lap acuan pemain; tanpa acuan memakai laju rata-rata."""
            if acuan:
                a, b = acuan.get(int(mulai % L // LANGKAH)), acuan.get(int((mulai + m) % L // LANGKAH))
                if a and b:
                    d = (b[0] - a[0]) / 1000
                    if d < 0:
                        d += ms_lap / 1000
                    if .4 < (d + .05) / (m / L * ms_lap / 1000 + .05) < 2.5:
                        return d
            return m / L * ms_lap / 1000

        depan, belakang = [], []
        for c in cars if self.jalan(saya) else ():   # pemain berhenti: semua orang lewat, bukan kabar
            if c is saya or c["pit_status"] or not self.jalan(c):
                continue
            m = (c["lap_distance"] - saya["lap_distance"]) % L
            x = total(c, L)
            depan.append(self._satu(c, m, detik(m, dl), round((aku + m - x) / L)))
            belakang.append(self._satu(c, L - m, detik(L - m, dl - (L - m)), round((x + (L - m) - aku) / L)))
        depan.sort(key=lambda x: x["meter"])
        belakang.sort(key=lambda x: x["meter"])
        for x in [*depan[:6], *belakang[:6]]:
            if x["meter"] > L / 2:   # satu mobil hanya dicatat dari sisi yang lebih dekat
                continue
            r = self.jarak.setdefault(x["car_index"], [])
            if r and abs(r[-1][1] - x["detik"]) > 3:
                r.clear()
            r.append((self.t, x["detik"]))
            while len(r) > 2 and self.t - r[0][0] > 4:
                r.pop(0)
        out: Data = {"depan": None, "belakang": None, "beriring": 0, "biru": saya.get("fia_flag") == BIRU, "jenis": "balap" if balap else "latihan",
                     "dilap": len(self.dilap), "melewati": len(self.melewati), "salip": len(self.salip), "disalip": len(self.disalip), "pit_tercepat": self._pit_tercepat(saya["car_index"])}
        if depan and depan[0]["detik"] <= TAMPAK:
            out["depan"] = depan[0]
            if balap and depan[0]["beda"] >= 1:
                n = 1
                while n < len(depan) and depan[n]["beda"] >= 1 and depan[n]["detik"] - depan[n - 1]["detik"] <= BERIRING:
                    n += 1
                out["beriring"] = n
                c = next(c for c in cars if c["car_index"] == depan[0]["car_index"])
                rugi = (c["last_lap_ms"] - ms_lap) / 1000 if c["last_lap_ms"] and p["best_lap_ms"] else None
                out["rugi"] = round(rugi, 1) if rugi is not None and .3 <= rugi <= 20 else None
        if balap:   # yang akan melewati pemain didahulukan dari lawan posisi di antaranya
            x = next((x for x in belakang if x["beda"] >= 1 and x["detik"] <= TAMPAK), None)
            out["belakang"] = x
            out["tempat"] = self._tempat(dl, L, acuan) if x and x["detik"] <= 5 else None
        else:
            x = next((x for x in belakang[:3] if x["detik"] <= TAMPAK), None)
            out["belakang"] = x if x and self._cepat(x, cars, saya) else None
        self.kini = out
        return out

    def _satu(self, c: Data, meter: float, detik: float, beda: int) -> Data:
        kode, nama = self.nama[c["car_index"]]
        return {"kode": kode, "nama": nama, "car_index": c["car_index"], "posisi": c["position"], "beda": beda, "meter": round(meter), "detik": round(detik, 1)}

    def _mendekat(self, i: int) -> float:
        """Detik jarak yang habis tiap detik; positif berarti makin dekat."""
        r = self.jarak.get(i, [])
        return (r[0][1] - r[-1][1]) / (r[-1][0] - r[0][0]) if len(r) > 1 and r[-1][0] - r[0][0] >= 1.5 else 0.0

    def _cepat(self, x: Data, cars: list[Data], saya: Data) -> bool:
        """Latihan dan kualifikasi: hanya bila pemain sendiri tidak sedang lap cepat dan yang di belakang jelas lebih kencang."""
        c = next(c for c in cars if c["car_index"] == x["car_index"])
        if saya.get("driver_status") == 1 or saya["pit_status"] or c.get("driver_status") not in (None, 1):
            return False
        return self._mendekat(x["car_index"]) >= CEPAT

    @staticmethod
    def _tempat(dl: float, L: float, acuan: dict[int, tuple[Any, ...]] | None) -> int | None:
        """Meter sampai lintasan lurus berikutnya menurut lap acuan sendiri (gas penuh minimal 250 m); 0 bila sedang di sana, None bila belum tahu."""
        if not acuan or len(acuan) < L / LANGKAH * .8:
            return None
        n = int(L // LANGKAH)
        mulai = int(dl // LANGKAH)

        def lurus(k: int) -> bool:
            a = acuan.get(k % n)
            return bool(a) and a[2] >= .95 and a[3] <= .02
        for d in range(0, n // 2):
            if all(lurus(mulai + d + j) for j in range(10)):
                return round(d * LANGKAH)
        return None

    def _pit_tercepat(self, saya: int) -> Data | None:
        if not self.pit_selesai:
            return None
        _, i, d = min(self.pit_selesai, key=lambda x: x[2])
        aku = min((x[2] for x in self.pit_selesai if x[1] == saya), default=None)
        return {"kode": self.nama[i][0], "nama": self.nama[i][1], "detik": round(d, 1), "aku": i == saya, "punyaku": round(aku, 1) if aku is not None else None}

    # ---------- kabar ----------
    def _sekali(self, jenis: str, car: int, lap: int) -> bool:
        lama = self.kabar_terakhir.get((jenis, car))
        if lama and (lama[0] == lap or self.t - lama[1] < 60):
            return False
        self.kabar_terakhir[jenis, car] = (lap, self.t)
        return True

    def kabar(self, s: Data, h: Data) -> list[tuple[str, Data, bool]]:
        """(jenis, pesan, genting) yang layak diucapkan sekarang. Dipanggil tiap ada hitungan baru, sesudah hasil()."""
        x, p, out = self.kini, s["player"], []
        if x is None or p["pit_status"]:
            self.penyusul = {}
            return out
        lap, sc = p["lap_num"], s["session"]["safety_car_status"] in (1, 2)
        b, d = x["belakang"], x["depan"]
        if x["jenis"] == "latihan":
            if b and b["detik"] <= MELAP and self._sekali("cepat", b["car_index"], lap):
                out.append(("mobil_cepat", pesan("lintas.cepat", nama=b["nama"], detik=b["detik"], car=b["car_index"]), True))
            return out
        # yang sudah diperingatkan lalu kini di depan pemain berarti sudah lewat
        for i in list(self.penyusul):
            j = self.sisi.get(i, 0)
            if 0 < j < 600:
                del self.penyusul[i]
                lagi = b if b and b["car_index"] != i and b["detik"] <= 4 else None
                if lagi:
                    self.penyusul[lagi["car_index"]] = self.t
                    self._sekali("melap", lagi["car_index"], lap)
                out.append(("sudah_lewat", pesan("lintas.sudah_lewat", nama=self.nama[i][1], lagi=lagi["nama"] if lagi else None, detik=lagi["detik"] if lagi else None), bool(lagi)))
            elif self.t - self.penyusul[i] > 90:
                del self.penyusul[i]
        baru_biru, self.biru = x["biru"] and not self.biru, x["biru"]
        if b and (baru_biru or b["detik"] <= MELAP) and not sc:
            baru = b["car_index"] not in self.penyusul
            self.penyusul[b["car_index"]] = self.t
            # bendera dari game sudah diucapkan aplikasi telemetri lengkap dengan namanya; di sini cukup dicatat
            if baru_biru:
                self._sekali("melap", b["car_index"], lap)
                out.append(("blue_flag", pesan("lintas.biru", nama=b["nama"], detik=b["detik"]), False))
            elif baru and self._sekali("melap", b["car_index"], lap):
                out.append(("akan_dilap", pesan("lintas.akan_dilap", nama=b["nama"], detik=b["detik"], car=b["car_index"], tempat=None if x["tempat"] is None else "kini" if x["tempat"] <= 50 else "nanti", meter=round(x["tempat"] or 0, -2)), True))
        if d and x["beriring"] and d["detik"] <= DEKAT and not sc and lap > 1:
            # yang sedang jauh menjauh tidak akan tersusul; mobil yang baru dilewati pesaing tetap boleh
            if self._mendekat(d["car_index"]) > -.02 and self._sekali("lap_depan", d["car_index"], lap):
                r = h["gap"]["belakang"]
                rapat = r if r and r["ms"] and r["ms"]["v"] <= RAPAT * 1000 else None
                if x["beriring"] > 1:
                    for y in self._rombongan(s, x):
                        self._sekali("lap_depan", y, lap)
                    out.append(("lap_depan", pesan("lintas.rombongan", n=x["beriring"], detik=d["detik"], car=d["car_index"], belakang=rapat["nama"] if rapat else None), False))
                else:
                    out.append(("lap_depan", pesan("lintas.depan", nama=d["nama"], detik=d["detik"], beda=d["beda"], car=d["car_index"], belakang=rapat["nama"] if rapat else None, gap=round(rapat["ms"]["v"] / 1000, 1) if rapat else None), False))
        return out

    def _rombongan(self, s: Data, x: Data) -> list[int]:
        L = float(s["session"]["track_length"])
        saya = next(c for c in s["cars"] if c["is_player"])
        r = sorted((c for c in s["cars"] if c is not saya and not c["pit_status"] and self.jalan(c)), key=lambda c: (c["lap_distance"] - saya["lap_distance"]) % L)
        return [c["car_index"] for c in r[:x["beriring"]]]
