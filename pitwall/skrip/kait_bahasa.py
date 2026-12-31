"""Plugin pytest: jalankan test lama dengan kait bahasa terpasang (Indonesia), dan pastikan katalog menghasilkan kalimat bawaan yang persis sama.

Pakai: PYTHONPATH=pitwall/skrip .venv/Scripts/python.exe -m pytest -q -p senyap -p kait_bahasa backend/tests/test_xxx.py
Beda dan kunci yang tercakup ditulis ke berkas PITWALL_KAIT bila diisi.
"""
import json
import os
import sys
from pathlib import Path

AKAR = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(AKAR / "backend"), str(AKAR / "pitwall" / "bahasa")]
import susun  # noqa: E402
from app import bahasa  # noqa: E402

asli, beda, kunci = bahasa.u, [], set()


def u(k, bawaan, **n):
    x = asli(k, bawaan, **n)
    kunci.add(k)
    if x != bawaan:
        beda.append((k, bawaan, str(x)))
    return x


bahasa.u = u
bahasa.pasang(lambda: "id", lambda b, p: susun.penyusun(b, True)(p))


def pytest_sessionfinish(session, exitstatus):
    if f := os.environ.get("PITWALL_KAIT"):
        with open(f, "a", encoding="utf-8") as o:
            o.write(json.dumps({"beda": beda, "kunci": sorted(kunci)}, ensure_ascii=False) + "\n")
