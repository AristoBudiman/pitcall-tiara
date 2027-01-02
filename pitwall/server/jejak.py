"""Jejak lap sendiri: waktu dan laju tiap 25 m. Lap bersih tercepat menjadi acuan untuk membandingkan laju dan mencari tempat waktu hilang."""
from __future__ import annotations

from typing import Any

from .bahasa import pesan
from .tulis import dibulatkan

LANGKAH = 25.0


class Jejak:
    def __init__(self) -> None:
        self.ulang()

    def ulang(self) -> None:
        self.kini: dict[int, tuple[int, float, float, float]] = {}   # nomor petak -> waktu lap ms, laju km/jam, gas, rem
        self.lap, self.bersih = -1, False
        self.acuan: dict[int, tuple[int, float, float, float]] = {}
        self.acuan_ms = 0
        self.rugi: dict[str, Any] | None = None
        self.selesai: dict[str, Any] | None = None    # kabar lap yang baru selesai, untuk ditawarkan perbandingannya

    def mundur(self) -> None:
        """Flashback: lap berjalan tidak bisa dipakai lagi sebagai jejak."""
        self.kini, self.bersih = {}, False

    def terima(self, s: dict[str, Any]) -> None:
        se, p = s["session"], s["player"]
        if p["lap_num"] != self.lap:
            self._tutup(s)
            self.lap, self.kini, self.bersih = p["lap_num"], {}, p["lap_num"] > 1
        if p["pit_status"] or se["safety_car_status"]:
            self.bersih = False
        if p["lap_distance"] >= 0:
            self.kini.setdefault(int(p["lap_distance"] / LANGKAH), (p["current_lap_time_ms"], float(p["speed"]), float(p["throttle"]), float(p["brake"])))

    def _tutup(self, s: dict[str, Any]) -> None:
        ms, L = s["player"]["last_lap_time_ms"], s["session"]["track_length"]
        if not self.bersih or ms <= 0 or not L or not self._utuh(L):
            return
        if self.acuan:
            self.rugi = self._bandingkan(s, L)
        beda = (ms - self.acuan_ms) / 1000 if self.acuan_ms else None
        self.selesai = {"lap": self.lap, "ms": ms, "selisih": beda if beda is None else round(beda, 3), "di": self.rugi["di"] if self.rugi and beda and beda > 0 else None, "meter": self.rugi["meter"] if self.rugi else None, "rugi": self.rugi["rugi"] if self.rugi else None}
        if not self.acuan_ms or ms < self.acuan_ms:
            self.acuan, self.acuan_ms = self.kini, ms

    def _utuh(self, L: float) -> bool:
        """Dari awal sampai akhir lap tanpa lubang besar. Lap yang mulai direkam di tengah jalan tidak boleh menjadi acuan."""
        q = sorted(self.kini)
        return bool(q) and len(q) >= L / LANGKAH * .8 and all(b - a <= 150 / LANGKAH for a, b in zip([0, *q], [*q, int(L / LANGKAH)], strict=True))

    def _bandingkan(self, s: dict[str, Any], L: float) -> dict[str, Any] | None:
        """Ruas dengan kehilangan waktu terbesar dibanding acuan. Pembagiannya sama dengan grafik: satu ruas per tikungan, sejak keluar tikungan sebelumnya."""
        sudut = sorted((s.get("coach") or {}).get("corners") or [], key=lambda c: c["apex_m"])
        akhir, ruas, a = L - LANGKAH, [], 0.0
        for k, c in enumerate(sudut):
            b = akhir if k == len(sudut) - 1 else min(akhir, c["exit_end_m"])
            ruas.append((a, b, c["name"], c["apex_m"]))
            a = b
        if not ruas:   # tanpa daftar tikungan, dipakai ruas sekitar 450 m dan disebut kilometernya
            n = max(1, round(L / 450))
            ruas = [(i * akhir / n, (i + 1) * akhir / n, pesan("tempat.km", x=dibulatkan((i + .5) * akhir / n / 1000)), (i + .5) * akhir / n) for i in range(n)]
        terburuk = None
        for a, b, nama, puncak in ruas:
            i, j = int(a / LANGKAH), int(b / LANGKAH)
            t = [self.kini.get(i), self.kini.get(j), self.acuan.get(i), self.acuan.get(j)]
            if j - i < 2 or None in t:
                continue
            r = ((t[1][0] - t[0][0]) - (t[3][0] - t[2][0])) / 1000   # type: ignore[index]
            if terburuk is None or r > terburuk[0]:
                terburuk = (r, i, j, nama, puncak)
        if terburuk is None or terburuk[0] < .05:
            return None
        r, i, j, nama, puncak = terburuk
        beda = [self.kini[q][1] - self.acuan[q][1] for q in range(i, j) if q in self.kini and q in self.acuan]
        return {"rugi": round(r, 3), "di": nama, "meter": round(puncak), "laju": round(sum(beda) / len(beda), 1) if beda else 0.0}

    def laju_acuan(self) -> dict[str, Any] | None:
        """Laju lap terbaik tiap petak untuk pembanding di layar; -1 berarti petaknya kosong."""
        if not self.acuan:
            return None
        n = range(max(self.acuan) + 1)
        return {"langkah": LANGKAH, "ms": self.acuan_ms, "laju": [round(self.acuan[i][1]) if i in self.acuan else -1 for i in n], "gas": [round(self.acuan[i][2] * 100) if i in self.acuan else -1 for i in n], "rem": [round(self.acuan[i][3] * 100) if i in self.acuan else -1 for i in n]}
