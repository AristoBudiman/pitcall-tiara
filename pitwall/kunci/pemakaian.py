"""Hitungan permintaan ke Gemini hari ini, menurut aplikasi. Tiap proses menulis berkasnya sendiri, jadi tidak pernah berebut:
suara.json oleh aplikasi telemetri (push-to-talk), rapat.json oleh server pit wall. Batas hariannya di batas.json.
"""
from __future__ import annotations

import json
import os
import threading
from collections.abc import Callable
from datetime import date
from pathlib import Path

BAWAAN, TERKECIL, TERBESAR = 150, 0, 5000


def folder_data() -> Path:
    pw = Path(__file__).resolve().parents[1]
    return (pw / (os.environ.get("PITWALL_DATA") or "server/data")).resolve() / "gemini"   # folder relatif dihitung dari pitwall/, sama dengan server


class Pemakaian:
    def __init__(self, milik: str, folder: Path | None = None, hari: Callable[[], str] = lambda: date.today().isoformat()) -> None:
        self.folder, self.milik, self._hari, self._kunci = folder or folder_data(), milik, hari, threading.Lock()

    def _baca(self, f: Path) -> dict[str, object]:
        try:
            x = json.loads(f.read_text(encoding="utf-8"))
            return x if isinstance(x, dict) else {}
        except (OSError, ValueError):
            return {}

    def _tulis(self, f: Path, x: dict[str, object]) -> None:
        try:
            f.parent.mkdir(parents=True, exist_ok=True)
            sementara = f.with_suffix(".tmp")
            sementara.write_text(json.dumps(x), encoding="utf-8")
            sementara.replace(f)
        except OSError:   # disk penuh atau terkunci: hitungan boleh meleset, balapan jalan terus
            pass

    def _n(self, f: Path) -> int:
        x = self._baca(f)
        return int(x.get("n") or 0) if x.get("hari") == self._hari() else 0   # type: ignore[call-overload]

    def catat(self) -> None:
        f = self.folder / f"{self.milik}.json"
        with self._kunci:
            self._tulis(f, {"hari": self._hari(), "n": self._n(f) + 1})

    def hari_ini(self) -> int:
        return sum(self._n(f) for f in self.folder.glob("*.json") if f.name != "batas.json") if self.folder.exists() else 0

    @property
    def batas(self) -> int:
        b = self._baca(self.folder / "batas.json").get("hari", BAWAAN)
        return b if isinstance(b, int) and not isinstance(b, bool) and TERKECIL <= b <= TERBESAR else BAWAAN

    def pakai_batas(self, n: int) -> int:
        self._tulis(self.folder / "batas.json", {"hari": max(TERKECIL, min(TERBESAR, int(n)))})
        return self.batas

    def habis(self) -> bool:
        return self.hari_ini() >= self.batas
