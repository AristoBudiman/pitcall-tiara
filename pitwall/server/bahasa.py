"""Bahasa server pit wall: pilihan yang tersimpan, dan pintu ke penyusun kalimat bersama di pitwall/bahasa/susun.py.

Server mengirim arti (kunci dan nilai). Kalimat jadi hanya disusun di sini untuk suara, stream deck, catatan, dan perintah Gemini.
"""
from __future__ import annotations

import ctypes
import importlib.util
import json
import logging
import locale
import sys
from pathlib import Path
from typing import Any

from .setelan import AKAR

logger = logging.getLogger(__name__)
_spec = importlib.util.spec_from_file_location("pitwall_susun", AKAR / "bahasa" / "susun.py")
assert _spec and _spec.loader
susun = sys.modules.setdefault("pitwall_susun", importlib.util.module_from_spec(_spec))
if not hasattr(susun, "Penyusun"):
    _spec.loader.exec_module(susun)
_spec = importlib.util.spec_from_file_location("pitwall_periksa", AKAR / "bahasa" / "periksa.py")
assert _spec and _spec.loader
periksa = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(periksa)
pesan, penyusun, KATALOG, UTAMA = susun.pesan, susun.penyusun, susun.KATALOG, susun.UTAMA
adalah_pesan = susun.adalah_pesan
SUARA: dict[str, list[dict[str, str]]] = json.loads((AKAR / "bahasa" / "suara.json").read_text(encoding="utf-8"))   # pilihan suara Edge per bahasa, yang pertama bawaannya


def bahasa_windows() -> str:
    """Bahasa tampilan Windows, bila ada katalognya. Selain itu Inggris."""
    try:
        kode = (locale.windows_locale.get(ctypes.windll.kernel32.GetUserDefaultUILanguage()) or "")[:2]  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        kode = (locale.getlocale()[0] or "")[:2].lower()
    return kode if kode in KATALOG else "en"


class Bahasa:
    """layar: otomatis (ikuti Windows) atau kode bahasa. kru: sama (ikut layar) atau kode bahasa, dipakai suara dan push-to-talk."""

    def __init__(self, data: Path, tetap: str = "") -> None:
        self.berkas, self.windows = data / "bahasa.json", bahasa_windows()
        # yang sudah memakai aplikasi sebelum ada pilihan bahasa tetap Indonesia; pemasangan baru mengikuti Windows
        lama = (data / "kuota.json").exists() or any((data / "replay").glob("*.json.gz"))
        self.pilih, self.pilih_kru = "id" if lama else "otomatis", "sama"
        self.suara: dict[str, str] = {b: x[0]["id"] for b, x in SUARA.items()}
        try:
            j = json.loads(self.berkas.read_text(encoding="utf-8"))
            self._terima(j.get("layar"), j.get("kru"))
            for b, s in (j.get("suara") or {}).items():
                self._terima_suara(b, s)
        except FileNotFoundError:
            pass
        except (OSError, ValueError, AttributeError):
            logger.warning("Pilihan bahasa tidak terbaca; dipakai bawaan")
        self._terima(tetap or None, None)

    def _terima(self, layar: Any, kru: Any) -> None:
        if layar == "otomatis" or layar in KATALOG:
            self.pilih = layar
        if kru == "sama" or kru in KATALOG:
            self.pilih_kru = kru

    def _terima_suara(self, bahasa: str, suara: Any) -> None:
        if any(x["id"] == suara for x in SUARA.get(bahasa, ())):
            self.suara[bahasa] = suara

    @property
    def layar(self) -> str:
        return self.windows if self.pilih == "otomatis" else self.pilih

    @property
    def kru(self) -> str:
        return self.layar if self.pilih_kru == "sama" else self.pilih_kru

    def ganti(self, layar: Any = None, kru: Any = None, suara: Any = None) -> bool:
        """True bila ada yang berubah. Disimpan di folder data pit wall, tidak pernah di config.toml."""
        lama = (self.pilih, self.pilih_kru, dict(self.suara))
        self._terima(layar, kru)
        self._terima_suara(self.kru, suara)
        if lama == (self.pilih, self.pilih_kru, self.suara):
            return False
        try:
            self.berkas.parent.mkdir(parents=True, exist_ok=True)
            sementara = self.berkas.with_suffix(".tmp")
            sementara.write_text(json.dumps({"layar": self.pilih, "kru": self.pilih_kru, "suara": self.suara}), encoding="utf-8")
            sementara.replace(self.berkas)
        except OSError:
            logger.exception("Pilihan bahasa tidak bisa disimpan")
        return True

    def ringkas(self) -> dict[str, Any]:
        return {"pilih": self.pilih, "layar": self.layar, "pilih_kru": self.pilih_kru, "kru": self.kru, "windows": self.windows, "suara": self.suara.get(self.kru, "")}

    def tulis(self, x: Any) -> str:
        """Untuk dibaca di layar lain: stream deck dan balasan HTTP."""
        return str(penyusun(self.layar).teks(x))

    def ucap(self, x: Any) -> str:
        """Untuk dibacakan kru."""
        return str(penyusun(self.kru, True).teks(x))
