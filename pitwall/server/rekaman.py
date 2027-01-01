"""Dua perekam yang berbeda, dijelaskan dan diatur di satu tempat.

Replay garasi: beberapa MB per balapan, ditulis server ini, bawaannya nyala.
Rekaman mentah: semua paket UDP, sekitar 1 GB per jam, ditulis aplikasi telemetri dan dinyalakan lewat setelannya sendiri (config.toml).
Tidak ada yang dihapus otomatis sebelum pemakai memilihnya.
"""
from __future__ import annotations

import json
import logging
import re
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

from .rekam import OTOMATIS, rapikan
from .setelan import Setelan

logger = logging.getLogger(__name__)
MENTAH = re.compile(r"^\d{8}_\d{6}_.*\.bin$")
PILIH_SIMPAN = (0, 5, 10, 20, 50)   # jumlah terbaru yang disimpan; 0 = simpan semua


class Rekaman:
    def __init__(self, st: Setelan) -> None:
        self.st, self.berkas = st, st.data / "rekaman.json"
        self.garasi, self.simpan = True, {"garasi": 0, "mentah": 0}
        try:
            j = json.loads(self.berkas.read_text(encoding="utf-8"))
            self.garasi = j.get("garasi") is not False
            for k in self.simpan:
                if j.get("simpan", {}).get(k) in PILIH_SIMPAN:
                    self.simpan[k] = j["simpan"][k]
        except FileNotFoundError:
            pass
        except (OSError, ValueError, AttributeError):
            logger.warning("Pilihan rekaman tidak terbaca; dipakai bawaan, tidak ada yang dihapus")

    @property
    def nyala(self) -> bool:
        return self.st.rekam and self.garasi

    def folder_mentah(self) -> Path:
        f = "recordings"
        try:
            f = tomllib.loads(self.st.config_lama.read_text(encoding="utf-8")).get("recorder", {}).get("folder") or f
        except (OSError, ValueError):
            pass
        return self.st.config_lama.parent / f

    def _ukur(self, folder: Path, pola: re.Pattern[str]) -> dict[str, Any]:
        b = []
        for x in folder.iterdir() if folder.exists() else ():
            if pola.match(x.name):
                try:   # perapi di latar bisa menghapusnya tepat di antara dua baris ini
                    b.append(x.stat().st_size)
                except FileNotFoundError:
                    continue
        return {"jumlah": len(b), "ukuran": sum(b)}

    def ringkas(self) -> dict[str, Any]:
        return {"garasi": {**self._ukur(self.st.replay, OTOMATIS), "aktif": self.nyala, "simpan": self.simpan["garasi"]},
                "mentah": {**self._ukur(self.folder_mentah(), MENTAH), "simpan": self.simpan["mentah"]}, "pilihan": PILIH_SIMPAN}

    def ganti(self, m: dict[str, Any]) -> None:
        if isinstance(m.get("garasi"), bool):
            self.garasi = m["garasi"]
        for k in self.simpan:
            if (m.get("simpan") or {}).get(k) in PILIH_SIMPAN:
                self.simpan[k] = m["simpan"][k]
        self.berkas.parent.mkdir(parents=True, exist_ok=True)
        s = self.berkas.with_suffix(".sementara")
        s.write_text(json.dumps({"garasi": self.garasi, "simpan": self.simpan}), encoding="utf-8")
        s.replace(self.berkas)

    def rapikan(self) -> None:
        """Hanya berkas yang dinamai perekam sendiri, dan hanya bila pemakai sudah memilih jumlahnya."""
        rapikan(self.st.replay, self.simpan["garasi"])
        rapikan(self.folder_mentah(), self.simpan["mentah"], MENTAH)


def pasang(app: FastAPI, inti: Any, galat: Callable[..., JSONResponse]) -> None:
    @app.get("/pitwall/rekaman")
    def lihat() -> dict[str, Any]:
        return inti.rekaman.ringkas()

    @app.post("/pitwall/rekaman")
    async def ganti(req: Request) -> Response:
        try:
            m = await req.json()
        except ValueError:
            m = None
        if not isinstance(m, dict):
            return galat("setelan_asing", 422)
        inti.rekaman.ganti(m)
        inti.saklar_rekaman()
        return JSONResponse(inti.rekaman.ringkas())
