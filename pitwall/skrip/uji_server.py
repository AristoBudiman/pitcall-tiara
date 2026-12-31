"""Test pit wall, satu proses per berkas dan berkas panjang dipecah per test, paling banyak 6 sekaligus. Pakai: python skrip/uji_server.py [pola]"""
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

PW = Path(__file__).resolve().parents[1]
PY = PW / "server" / ".venv" / "Scripts" / "python.exe"
PECAH = {"test_inti.py", "test_kebenaran.py", "test_strategi.py", "test_panggung.py"}   # berisi balapan simulasi penuh
pola = sys.argv[1] if len(sys.argv) > 1 else ""


def kerja() -> list[str]:
    k: list[str] = []
    for f in sorted((PW / "server" / "uji").glob("test_*.py")):
        if pola not in f.name:
            continue
        nama = f"server/uji/{f.name}"
        k += [f"{nama}::{t}" for t in re.findall(r"^(?:async )?def (test_\w+)", f.read_text(encoding="utf-8"), re.M)] if f.name in PECAH else [nama]
    return k


def satu(k: str) -> tuple[str, int, str, float]:
    t = time.time()
    r = subprocess.run([PY, "-m", "pytest", "-q", "-p", "no:cacheprovider", k], cwd=PW, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return k, r.returncode, r.stdout, time.time() - t


t0, lulus, gagal, lama = time.time(), 0, 0, []
with ThreadPoolExecutor(6) as p:
    for k, kode, isi, t in p.map(satu, kerja()):
        lulus += sum(int(x) for x in re.findall(r"(\d+) passed", isi))
        lama.append((t, k))
        if kode:
            gagal += 1
            print("GAGAL", k, "\n".join(isi.splitlines()[-25:]))
print(f"{lulus} lulus, {gagal} kelompok gagal, {time.time() - t0:.0f} dtk; terlama: " + ", ".join(f"{k.split('::')[-1]} {t:.0f}" for t, k in sorted(lama)[-3:][::-1]))
sys.exit(bool(gagal))
