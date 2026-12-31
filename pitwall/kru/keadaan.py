"""Yang dikirim server pit wall ke sini: bahasa kru, pilihan suara, dan rencana strategi yang sedang tampil di layar."""
from __future__ import annotations

import importlib.util
import sys
import threading
import time
from pathlib import Path
from typing import Any

PITWALL = Path(__file__).resolve().parents[1]


def muat(nama: str, berkas: Path) -> Any:
    """Modul bersama di pitwall/ dimuat dari berkasnya, supaya folder pitwall tidak perlu masuk sys.path."""
    if nama in sys.modules:
        return sys.modules[nama]
    s = importlib.util.spec_from_file_location(nama, berkas)
    assert s and s.loader
    m = importlib.util.module_from_spec(s)
    sys.modules[nama] = m
    s.loader.exec_module(m)
    return m


susun = muat("pitwall_susun", PITWALL / "bahasa" / "susun.py")
periksa = muat("pitwall_periksa", PITWALL / "bahasa" / "periksa.py")
UMUR_RENCANA = 30.0   # detik; server mengirim ulang tiap 10 detik, jadi lebih lama dari ini berarti server mati


class Keadaan:
    def __init__(self) -> None:
        self._kunci = threading.Lock()
        self._bahasa = susun.UTAMA
        self._rencana: tuple[float, dict[str, Any]] | None = None
        self._lintas: tuple[float, dict[str, Any]] | None = None
        self.tenang = False   # "diam dulu": hanya yang genting dan jawaban yang diucapkan

    @property
    def bahasa(self) -> str:
        return self._bahasa

    def pakai_bahasa(self, kode: str) -> bool:
        if kode not in susun.KATALOG or kode == self._bahasa:
            return False
        self._bahasa = kode
        return True

    def terima_rencana(self, x: dict[str, Any]) -> None:
        with self._kunci:
            self._rencana = (time.monotonic(), x)

    def terima_lintas(self, x: dict[str, Any]) -> None:
        with self._kunci:
            self._lintas = (time.monotonic(), x)

    def lintas(self, uid: str = "") -> dict[str, Any] | None:
        """Mobil di sekitar pemain menurut server, sama dengan yang tampil di layar. None bila sudah lama atau dari sesi lain."""
        with self._kunci:
            r = self._lintas
        return None if r is None or time.monotonic() - r[0] > UMUR_LINTAS or uid and r[1].get("uid") not in (None, "", uid) else r[1].get("isi")

    def rencana(self, uid: str = "") -> dict[str, Any] | None:
        """Rencana yang sedang tampil di layar, atau None bila sudah lama atau dari sesi lain."""
        with self._kunci:
            r = self._rencana
        if r is None or time.monotonic() - r[0] > UMUR_RENCANA or uid and r[1].get("uid") not in (None, "", uid):
            return None
        return r[1]


UMUR_LINTAS = 4.0   # detik; server mengirimnya tiap detik


def aksi_rencana(x: dict[str, Any] | None) -> str:
    """"box" bila layar sedang menyuruh masuk, "jadwal" untuk rencana lain, kosong bila tidak ada rencana."""
    k = str(((x or {}).get("rencana") or {}).get("k", "")).rsplit(".", 1)[-1]
    return "" if not k else "box" if k.startswith("box_") and k != "box_lap" else "jadwal"


def ucapkan(bahasa: str, pesan: dict[str, Any]) -> str:
    return str(susun.penyusun(bahasa, True)(pesan))
