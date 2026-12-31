"""Memperbaiki .venv setelah folder proyeknya diganti nama atau dipindah. Pakai: <folder .venv>\\Scripts\\python.exe perbaiki_venv.py <folder .venv>

python.exe di .venv tidak menyimpan alamat proyek, jadi tetap jalan. Yang basi: skrip activate, program kecil di Scripts (pip.exe),
dan penunjuk paket yang dipasang langsung dari folder proyek. Semuanya hanya diganti alamatnya; tidak ada yang diunduh.
Keluar 0 bila sudah benar atau berhasil diperbaiki.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path


def ganti(isi: bytes, lama: str, baru: str) -> bytes:
    for a, b in ((lama, baru), (lama.replace("\\", "\\\\"), baru.replace("\\", "\\\\")), (lama.replace("\\", "/"), baru.replace("\\", "/"))):
        isi = re.sub(re.escape(a.encode()) + rb"(?=[\\/\"'\s]|$)", lambda _m, b=b: b.encode(), isi, flags=re.IGNORECASE)
    return isi


def perbaiki(venv: Path) -> int:
    """Jumlah berkas yang diperbaiki."""
    skrip = venv / "Scripts"
    m = re.search(r"VIRTUAL_ENV=(.+?)\"?\s*$", (skrip / "activate.bat").read_text(encoding="utf-8"), re.MULTILINE)
    if m is None:
        raise ValueError("alamat lama .venv tidak ditemukan")
    lama = m[1].strip()
    if lama == str(venv):
        return 0
    # dua tingkat: alamat .venv-nya sendiri, dan folder proyek yang disebut penunjuk paket
    ekor = 0
    a, b = Path(lama), venv
    while a.name.lower() == b.name.lower() and a.parent != a and b.parent != b:
        a, b, ekor = a.parent, b.parent, ekor + 1
    pasangan = [(lama, str(venv))] + ([(str(a), str(b))] if ekor and len(a.parts) > 1 else [])
    n = 0
    for f in [*skrip.iterdir(), venv / "pyvenv.cfg", *(venv / "Lib" / "site-packages").glob("__editable__*"), *(venv / "Lib" / "site-packages").glob("*.dist-info/direct_url.json")]:
        if not f.is_file() or f.name.lower() in ("python.exe", "pythonw.exe") or f.stat().st_size > 2_000_000:
            continue
        isi = baru = f.read_bytes()
        for x, y in pasangan:
            baru = ganti(baru, x, y)
        if baru != isi:
            f.write_bytes(baru)
            n += 1
    return n


if __name__ == "__main__":
    print(perbaiki(Path(sys.argv[1]).resolve()), "berkas diperbaiki")
