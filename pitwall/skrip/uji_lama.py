"""Jalankan pytest backend lama per berkas secara paralel dan ringkas hasilnya.

Pakai: .venv/Scripts/python.exe pitwall/skrip/uji_lama.py [jumlah-pekerja]
Berkas yang gagal diulang sendirian supaya gagal karena berebut port tidak dihitung.

Test lama yang memanggil Gemini sungguhan hanya melihat ada-tidaknya API key, bukan RUN_LIVE_TESTS.
Untuk berkas itu key dikosongkan lewat lingkungan proses, jadi test-nya di-skip dan kuota tidak terpakai.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

AKAR = Path(__file__).resolve().parents[2]
# Berkas terlama dipecah per fungsi test supaya selesai lebih cepat.
PECAH = {"test_state_and_store_fase3.py", "test_packets_fase2a.py", "test_bug35_radio_chatter.py", "test_api_ws_fase4.py", "test_bug18_gemini_audio_stt.py"}
POLA = re.compile(r"(\d+) (passed|failed|skipped|error|errors|xfailed|xpassed)")


def jalankan(tugas: tuple[Path, str]) -> tuple[tuple[Path, str], dict[str, int], float, str]:
    berkas, fungsi = tugas
    env = {k: v for k, v in os.environ.items() if k != "RUN_LIVE_TESTS"}
    if "GEMINI_API_KEY tidak tersedia" in berkas.read_text(encoding="utf-8"):
        env["GEMINI_API_KEY"] = " "
    env["PYTHONPATH"] = str(Path(__file__).parent)   # senyap.py: beberapa test lama memutar suara sungguhan
    t = time.time()
    with tempfile.TemporaryDirectory(prefix="ujilama_", ignore_cleanup_errors=True) as tmp:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "senyap", "--basetemp", f"{tmp}/b", str(berkas) + fungsi],
                           cwd=AKAR, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    akhir = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
    hasil = {k.rstrip("s") if k == "errors" else k: int(n) for n, k in POLA.findall(akhir)}
    if r.returncode not in (0, 5) and not hasil:
        hasil = {"error": 1}
    return tugas, hasil, time.time() - t, r.stdout


def main() -> int:
    berkas = sorted([*(AKAR / "backend/tests").glob("test_*.py"), *(AKAR / "tests").glob("test_*.py")], key=lambda p: -p.stat().st_size)
    tugas = []
    for b in berkas:
        if b.name in PECAH:
            tugas += [(b, f"::{f}") for f in re.findall(r"^(?:async )?def (test_\w+)", b.read_text(encoding="utf-8"), re.M)]
    tugas += [(b, "") for b in berkas if b.name not in PECAH]
    t = time.time()
    with ThreadPoolExecutor(int(sys.argv[1]) if len(sys.argv) > 1 else 10) as ex:
        semua = list(ex.map(jalankan, tugas))
    total: dict[str, int] = {}
    buruk = 0
    for b, h, _, _ in semua:
        if h.get("failed") or h.get("error"):
            b, h, _, keluar = jalankan(b)
            if h.get("failed") or h.get("error"):
                buruk += 1
                print("GAGAL", b[0].name + b[1], h, *[x for x in keluar.splitlines() if x.startswith(("FAILED", "ERROR"))][:12], sep="\n  ")
        for k, v in h.items():
            total[k] = total.get(k, 0) + v
    lambat = ", ".join(f"{b[0].name}{b[1]} {d:.0f}s" for b, _, d, _ in sorted(semua, key=lambda x: -x[2])[:3])
    print(f"BASELINE {total} dari {len(berkas)} berkas, {time.time() - t:.0f} s. Terlama: {lambat}")
    return 1 if buruk else 0


if __name__ == "__main__":
    raise SystemExit(main())
