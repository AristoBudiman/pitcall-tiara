"""Mengambil bahan dari sumber resminya menurut bahan.json. Ukuran dan SHA-256 dicocokkan; yang tidak cocok dibuang.

Dipakai perakit installer (rakit.py), penyiapan dari kode (siapkan.py), dan server saat pemakai mengunduh pengenal ucapan.
Hanya pustaka bawaan Python, supaya bisa dijalankan sebelum paket lain terpasang.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import os
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

DAFTAR: dict[str, dict[str, Any]] = json.loads((Path(__file__).parent / "bahan.json").read_text(encoding="utf-8"))


def ukuran(nama: str) -> int:
    return sum(b["ukuran"] for b in DAFTAR[nama]["berkas"])


def _sidik(f: Path) -> str:
    h = hashlib.sha256()
    with f.open("rb") as x:
        while potong := x.read(1 << 20):
            h.update(potong)
    return h.hexdigest()


def lengkap(nama: str, folder: Path, *, teliti: bool = False) -> bool:
    """Semua berkasnya ada dengan ukuran yang benar; teliti = isinya juga dicocokkan."""
    for b in DAFTAR[nama]["berkas"]:
        f = folder / b["nama"]
        if not f.is_file() or f.stat().st_size != b["ukuran"] or teliti and _sidik(f) != b["sha256"]:
            return False
    return True


def ambil(nama: str, folder: Path, *, maju: Callable[[int], None] = lambda _: None, batal: Callable[[], bool] = lambda: False) -> None:
    """Unduh ke folder. `maju` menerima jumlah byte yang sudah ada. Gagal: OSError atau ValueError, tanpa meninggalkan berkas setengah jadi."""
    folder.mkdir(parents=True, exist_ok=True)
    asal, sudah = os.environ.get("PITWALL_BAHAN_ASAL") or DAFTAR[nama]["asal"], 0   # uji memakai server tiruan
    for b in DAFTAR[nama]["berkas"]:
        f = folder / b["nama"]
        if f.is_file() and f.stat().st_size == b["ukuran"] and _sidik(f) == b["sha256"]:
            sudah += b["ukuran"]
            maju(sudah)
            continue
        sementara, h, n = f.with_name(f.name + ".unduh"), hashlib.sha256(), 0
        try:
            with sementara.open("wb") as keluar:
                gagal = 0
                while True:   # sambungan yang putus di tengah dilanjutkan dari byte terakhir
                    awal = n
                    try:
                        r = urllib.request.Request(asal + b["dari"], headers={"User-Agent": "pitcall", **({"Range": f"bytes={n}-"} if n else {})})
                        with urllib.request.urlopen(r, timeout=30) as masuk:
                            if n and masuk.status != 206:   # tidak bisa dilanjutkan, jadi dari awal
                                h, n = hashlib.sha256(), 0
                                keluar.seek(0)
                                keluar.truncate()
                            while n <= b["ukuran"] and (potong := masuk.read(1 << 18)):
                                if batal():
                                    raise InterruptedError("dibatalkan")
                                n += len(potong)
                                h.update(potong)
                                keluar.write(potong)
                                maju(sudah + n)
                        if n >= b["ukuran"]:
                            break
                        gagal = 1 if n > awal else gagal + 1   # ditutup server sebelum lengkap
                        if gagal > 2:
                            break
                    except InterruptedError:
                        raise
                    except (OSError, http.client.HTTPException) as e:
                        gagal = 1 if n > awal else gagal + 1
                        if gagal > 2 or not n or isinstance(e, urllib.error.HTTPError) and e.code < 500 or getattr(e, "errno", None) == 28:
                            raise e if isinstance(e, OSError) else OSError(str(e)) from e
                    if batal():
                        raise InterruptedError("dibatalkan")
                    time.sleep(gagal)
            if n != b["ukuran"] or h.hexdigest() != b["sha256"]:
                raise ValueError(f"{b['nama']} tidak cocok dengan daftar")
            sementara.replace(f)
        finally:
            sementara.unlink(missing_ok=True)
        sudah += b["ukuran"]


def main() -> int:
    """python ambil.py <nama> <folder>: dipakai siapkan.ps1."""
    import sys
    try:
        import truststore
        truststore.inject_into_ssl()   # antivirus yang memeriksa HTTPS memakai sertifikat dari Windows
    except ImportError:
        pass
    nama, folder = sys.argv[1], Path(sys.argv[2])
    if lengkap(nama, folder, teliti=True):
        print(f"Sudah ada: {nama}")
        return 0
    print(f"Mengunduh {nama}, {ukuran(nama) / 1e6:.0f} MB, {DAFTAR[nama]['lisensi']}", flush=True)
    try:
        ambil(nama, folder)
    except (OSError, ValueError) as e:
        print(f"Gagal: {e}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
