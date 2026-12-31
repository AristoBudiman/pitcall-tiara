"""Memilih panggung: lintasan dengan semua mobil, atau mobil pemain saat ia butuh perhatian. Tenang, tidak bolak-balik."""
from __future__ import annotations

from typing import Any

JEDA = 8.0          # detik terpendek satu panggung
PAHAM = {"mobil": 13.0, "berat": 18.0, "ban": 13.0, "energi": 12.0}
MENJELANG = .72     # bagian lap; setelah ini lap box berarti menjelang pit
TUNDA = 20.0        # ban panas atau bensin menunggu duel selesai, paling lama sekian detik
TENANG = 25.0       # masalah yang sama harus hilang selama ini sebelum dianggap baru
Data = dict[str, Any]


class Panggung:
    def __init__(self) -> None:
        self.uid, self.t = "", -1.0
        self._ulang()

    def _ulang(self) -> None:
        self.mode, self.sejak, self.sebab, self.sampai = "lintasan", -99.0, "", -99.0
        self.rusak: dict[str, int] | None = None
        self.nyala: dict[str, float] = {}
        self.tunda: tuple[str, float, float] | None = None

    def _baru(self, kunci: str, ada: bool) -> bool:
        """True sekali saat masalahnya muncul; berkedip di ambang tidak dihitung masalah baru."""
        lalu = self.nyala.get(kunci, -99.0)
        if ada:
            self.nyala[kunci] = self.t
        return ada and self.t - lalu > TENANG

    def pilih(self, s: Data, h: Data, arti: Data) -> Data:
        se, p, J = s["session"], s["player"], {x["kunci"]: x for x in arti["jawab"]}
        t = float(se["session_time"])
        if se["session_uid"] != self.uid or t < self.t - .5:   # sesi baru atau flashback
            self.uid = se["session_uid"]
            self._ulang()
        self.t = t
        kini = {x["bagian"]: x["pct"] for x in h["rusak"]}
        minta: list[tuple[str, float, bool]] = []   # sebab, lama, dan apakah boleh menyela duel
        if self.rusak is not None and any(v >= self.rusak.get(k, 0) + 5 for k, v in kini.items()):
            berat = max(kini.values()) >= 40
            minta.append(("mobil", PAHAM["berat" if berat else "mobil"], True))   # kerusakan baru selalu ditunjukkan, juga saat duel
        if self.rusak is None or minta or any(kini.get(k, 0) < v for k, v in self.rusak.items()):
            self.rusak = kini
        ban = J["ban"]
        if self._baru("ban", ban["tingkat"] == 2 or ban["tingkat"] == 1 and ban["jawab"]["k"] == "arti.ban.panas"):
            minta.append(("ban", PAHAM["ban"], ban["tingkat"] == 2))
        if self._baru("energi", J["energi"]["tingkat"] == 2):
            minta.append(("energi", PAHAM["energi"], False))
        jalan = p["lap_distance"] / se["track_length"] if se["track_length"] else 0
        pit = bool(p["pit_status"]) or bool(h["pit"]) and h["pit"]["aksi"] == "box" and jalan >= MENJELANG
        duel = se["safety_car_status"] not in (1, 2) and not p["pit_status"] and any(J[k]["tingkat"] == 2 for k in ("keadaan", "ancaman"))
        if self.tunda and not minta:
            if t > self.tunda[2] or not duel:
                minta.append((self.tunda[0], self.tunda[1], True))
        for sebab, lama, menyela in minta[:1]:
            if duel and not menyela:
                self.tunda = (sebab, lama, t + TUNDA)
            else:
                self.sebab, self.sampai, self.tunda = sebab, t + lama, None
        if pit:
            if p["pit_status"] or t >= self.sampai:   # kerusakan yang baru terjadi selesai dijelaskan dulu
                self.sebab = "pit"
            self.sampai = max(self.sampai, t + 4)
        ingin = "mobil" if t < self.sampai else "lintasan"
        if ingin != self.mode and t - self.sejak >= JEDA:
            self.mode, self.sejak = ingin, t
            if ingin == "mobil":
                self.sampai = max(self.sampai, t + JEDA)
        # yang ditunjuk garis: hanya bagian badan mobil yang sungguh dibahas, penyebabnya lebih dulu
        bagian = sorted((k for k in ("mobil", "ban", "energi") if J[k]["tingkat"]), key=lambda k: (k != self.sebab, -J[k]["bobot"]))
        return {"mode": self.mode, "sebab": self.sebab if self.mode == "mobil" else "", "bagian": bagian[:3]}
