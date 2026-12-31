"""Kuota Gemini milik pit wall. Disimpan di berkas supaya bertahan lintas restart."""
from __future__ import annotations

import json
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

from .bahasa import pesan


class Kuota:
    def __init__(self, berkas: Path, batas_balapan: int = 8, batas_hari: int = 40, hari: Callable[[], str] = lambda: date.today().isoformat(), jam: Callable[[], float] = time.time, pakai: Any = None) -> None:
        self.pakai = pakai   # hitungan semua permintaan Gemini hari ini, termasuk push-to-talk
        self.berkas, self.batas_balapan, self.batas_hari, self._hari, self._jam = berkas, batas_balapan, batas_hari, hari, jam
        self.isi = {"hari": hari(), "n": 0, "balapan": {}, "istirahat": 0.0, "alasan": ""}
        try:
            self.isi.update(json.loads(berkas.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass

    def _segar(self) -> None:
        if self.isi["hari"] != self._hari():
            self.isi.update(hari=self._hari(), n=0, balapan={})

    def _simpan(self) -> None:
        self.berkas.parent.mkdir(parents=True, exist_ok=True)
        sementara = self.berkas.with_suffix(".tmp")
        sementara.write_text(json.dumps(self.isi), encoding="utf-8")
        sementara.replace(self.berkas)

    def alasan_tolak(self, uid: str) -> dict[str, Any] | None:
        """None berarti boleh memanggil; selain itu pesan berisi alasan singkat untuk ditampilkan."""
        self._segar()
        if self._jam() < self.isi["istirahat"]:
            return self.isi["alasan"] or pesan("kuota.istirahat")
        if self.isi["balapan"].get(uid, 0) >= self.batas_balapan:
            return pesan("kuota.balapan")
        if self.isi["n"] >= self.batas_hari or self.pakai is not None and self.pakai.habis():
            return pesan("kuota.hari")
        return None

    def catat(self, uid: str) -> None:
        """Dihitung sebelum memanggil, jadi panggilan yang gagal pun tetap memakan jatah."""
        self._segar()
        self.isi["n"] += 1
        self.isi["balapan"][uid] = self.isi["balapan"].get(uid, 0) + 1
        self._simpan()

    def istirahatkan(self, detik: float, alasan: dict[str, Any]) -> None:
        self.isi.update(istirahat=self._jam() + detik, alasan=alasan)
        self._simpan()

    def ringkas(self, uid: str) -> dict[str, object]:
        self._segar()
        return {"balapan": self.isi["balapan"].get(uid, 0), "batas_balapan": self.batas_balapan, "hari": self.isi["n"], "batas_hari": self.batas_hari, "status": self.alasan_tolak(uid) or pesan("kuota.siap")}
