"""Mesin kejadian: menentukan kapan sesuatu cukup penting, dengan ambang, histeresis, dan cooldown."""
from __future__ import annotations

from typing import Any

from .bahasa import pesan
from .hitung import penalti_berlaku

NAMA_SC = {1: "Safety Car", 2: "VSC", 3: "Formation Lap"}


class MesinKejadian:
    """Panggil `periksa` tiap ada hitungan baru. Hasilnya daftar kejadian; `rapat: True` berarti layak dirapatkan."""

    def __init__(self, aus_kritis: float = 60.0, hujan_persen: float = 45.0, gap_undercut: float = 2.5) -> None:
        self.aus_kritis, self.hujan_persen, self.gap_undercut = aus_kritis, hujan_persen, gap_undercut
        self.ulang("")

    def ulang(self, uid: str) -> None:
        self.uid = uid
        self.t = -1.0
        self.menyala: set[str] = set()          # kondisi yang sudah dilaporkan dan belum pulih
        self.sampai: dict[str, float] = {}      # cooldown per kunci, dalam session_time
        self.lalu: dict[str, Any] = {}
        self.calon_posisi: tuple[int, float] | None = None
        self.no = 0

    def _boleh(self, kunci: str, jeda: float) -> bool:
        if self.t < self.sampai.get(kunci, -1):
            return False
        self.sampai[kunci] = self.t + jeda
        return True

    def _tepi(self, kunci: str, nyala: bool, padam: bool, jeda: float) -> bool:
        """True sekali saat kondisi menyala; baru bisa menyala lagi setelah benar-benar padam dan cooldown lewat."""
        if kunci in self.menyala:
            if padam:
                self.menyala.discard(kunci)
            return False
        if nyala and self._boleh(kunci, jeda):
            self.menyala.add(kunci)
            return True
        return False

    def periksa(self, s: dict[str, Any], h: dict[str, Any]) -> list[dict[str, Any]]:
        se, p = s["session"], s["player"]
        if not s.get("connected") or se["session_uid"] == "0":
            return []
        if se["session_uid"] != self.uid:
            self.ulang(se["session_uid"])
        t = float(se["session_time"])
        if t < self.t - 0.5:   # flashback: cooldown dari masa yang dibatalkan tidak berlaku
            self.sampai = {k: v for k, v in self.sampai.items() if v <= t + 5}
            self.lalu.clear()
            self.calon_posisi = None
        awal = self.t < 0
        self.t = t
        out: list[dict[str, Any]] = []

        def lapor(jenis: str, judul: dict[str, Any] | None, tingkat: str, agent: list[str], rapat: bool, **data: Any) -> None:
            self.no += 1
            out.append({"id": f"{self.uid}-{self.no}", "jenis": jenis, "judul": judul or pesan(f"kejadian.{jenis}"), "waktu": round(t, 1), "lap": p["lap_num"], "tingkat": tingkat, "agent": agent, "rapat": rapat, "data": data})

        sc = se["safety_car_status"]
        if sc != self.lalu.get("sc", sc if awal else 0):
            if sc in (1, 2):
                lapor("safety_car", pesan("kejadian.safety_car", tipe=NAMA_SC[sc]), "genting", ["strategi", "ban", "engineer"], self._boleh("sc", 30) and not p["pit_status"], tipe=NAMA_SC[sc])
            elif self.lalu.get("sc") in (1, 2):
                lapor("hijau", None, "penting", ["engineer"], False)
        self.lalu["sc"] = sc

        r = h["hujan"]
        if r:
            basah, siap = r["tingkat"] == "hujan", r["menit"] is not None and 0 < r["menit"]["v"] <= 15
            if self._tepi("hujan_turun", basah and p["tyre_compound_name"] not in ("Inters", "Wet"), not basah, 240):
                lapor("hujan_turun", None, "genting", ["cuaca", "ban", "strategi"], True, menit=0)
            elif self._tepi("hujan_dekat", siap and not basah, r["persen"]["v"] < self.hujan_persen - 15, 300):
                lapor("hujan", None, "penting", ["cuaca", "strategi", "ban"], True, menit=r["menit"]["v"], persen=r["persen"]["v"])

        b = h["ban"]
        if b and b["aus"]:
            a = b["aus"]["v"]
            if self._tepi("ban", a >= self.aus_kritis, a < self.aus_kritis - 20, 180):
                lapor("ban_kritis", None, "genting", ["ban", "strategi", "performa"], True, aus=a, sisa=b["sisa"]["v"] if b["sisa"] else None)

        rusak = max((x["pct"] for x in h["rusak"]), default=0)
        lama = self.lalu.get("rusak", rusak if awal else 0)
        if rusak >= lama + 8:
            x = h["rusak"][0]
            lapor("kerusakan", pesan("kejadian.kerusakan", bagian=x["bagian"], pct=x["pct"]), "genting" if rusak >= 40 else "penting", ["performa", "ban", "strategi"], self._boleh("rusak", 60), bagian=x["bagian"], pct=x["pct"])
            self.lalu["rusak"] = rusak
        elif rusak < lama:
            self.lalu["rusak"] = rusak
        else:
            self.lalu.setdefault("rusak", rusak)

        d = penalti_berlaku(p["penalties_s"])
        if d is not None:
            if d > self.lalu.get("penalti", d if awal else 0):
                lapor("penalti", pesan("kejadian.penalti", detik=d), "penting", ["engineer", "strategi"], self._boleh("penalti", 60), detik=d - self.lalu.get("penalti", 0), total=d)
            self.lalu["penalti"] = d

        pit, lap = h["pit"], p["lap_num"]
        if pit and not p["pit_status"] and not sc:
            i, j = se["pit_stop_window_ideal_lap"], se["pit_stop_window_latest_lap"]
            if i and self._tepi("jendela", i - 1 <= lap <= max(i, j), lap < i - 1 or lap > max(i, j), 120):
                lapor("jendela_pit", None, "penting", ["strategi", "ban", "cuaca" if pit["sebab"] == "hujan" else "performa"], True, ideal=i, terakhir=j or None)
            u, g = pit["undercut"], h["gap"]["depan"]
            # undercut hanya dirapatkan bila penentu strategi memang memilihnya; hujan atau sisa ban bisa membatalkannya
            layak = bool(u and g and g["ms"] and pit["sebab"] == "undercut")
            if self._tepi("undercut", layak and True, not layak, 200):
                lapor("undercut", pesan("kejadian.undercut", kode=u["kode"]), "penting", ["strategi", "ban", "engineer"], True, lawan=u["kode"], car_index=u["car_index"], gap=g["ms"]["v"] / 1000, untung=u["untung"]["v"])

        bbm = h["bbm"]
        if bbm and se["total_laps"] and lap > 1 and self._tepi("bbm", bbm["status"] == "kurang", bbm["lebih"]["v"] > 0.25, 300):
            lapor("bbm", None, "penting", ["performa", "engineer"], True, lebih=bbm["lebih"]["v"])

        # posisi harus bertahan tiga detik supaya saling salip sesaat tidak dihitung
        pos, dasar = p["position"], self.lalu.setdefault("posisi", p["position"])
        if pos and pos != dasar and lap > 1 and not p["pit_status"]:
            if self.calon_posisi is None or self.calon_posisi[0] != pos:
                self.calon_posisi = (pos, t)
            elif t - self.calon_posisi[1] >= 3:
                naik = pos < dasar
                self.lalu["posisi"], self.calon_posisi = pos, None
                penting = pos <= 3 or abs(pos - dasar) >= 3
                lapor("posisi", pesan("kejadian.naik" if naik else "kejadian.turun", ke=pos), "penting" if penting else "info", ["engineer", "strategi"], False, dari=dasar, ke=pos)
        else:
            self.calon_posisi = None
            if p["pit_status"] or lap <= 1:
                self.lalu["posisi"] = pos
        return out
