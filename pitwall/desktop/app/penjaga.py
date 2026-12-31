"""Penjaga proses PitCall: satu-satunya induk aplikasi telemetri dan server pit wall.

Aplikasi desktop berbicara dengannya lewat stdin dan stdout, satu JSON per baris. Bila stdin tertutup, entah karena
jendela ditutup, aplikasi crash, atau dimatikan paksa, penjaga menghentikan semua anaknya dengan sopan supaya rekaman
sempat ditutup. Bila penjaga sendiri yang mati, Job Object Windows mematikan sisanya.

Masuk:  {"perintah": "nyala", "nama": "server", "argumen": [...], "folder": "...", "lingkungan": {...}, "log": "..."}
        {"perintah": "matikan", "nama": "server"}   {"perintah": "selesai"}
Keluar: {"kejadian": "nyala"|"berhenti"|"gagal"|"selesai", "nama": ..., "pid": ..., "kode": ..., "diminta": ...}
"""
from __future__ import annotations

import ctypes
import json
import os
import signal
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from typing import Any

SOPAN = 15.0       # detik untuk menutup rekaman sebelum dipaksa
K = ctypes.WinDLL("kernel32", use_last_error=True)
kunci = threading.RLock()
anak: dict[str, subprocess.Popen[bytes]] = {}
diminta: set[int] = set()


class _Dasar(ctypes.Structure):
    _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("LimitFlags", wintypes.DWORD), ("c", ctypes.c_size_t), ("d", ctypes.c_size_t),
                ("e", wintypes.DWORD), ("f", ctypes.c_size_t), ("g", wintypes.DWORD), ("h", wintypes.DWORD)]


class _Luas(ctypes.Structure):
    _fields_ = [("Dasar", _Dasar), ("io", ctypes.c_uint64 * 6), ("a", ctypes.c_size_t), ("b", ctypes.c_size_t), ("c", ctypes.c_size_t), ("d", ctypes.c_size_t)]


def pasang_job() -> None:
    """Penjaga masuk ke job yang mematikan seluruh isinya saat pegangan terakhir tertutup; anaknya otomatis ikut."""
    K.CreateJobObjectW.restype = wintypes.HANDLE
    K.GetCurrentProcess.restype = wintypes.HANDLE
    K.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    K.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job = K.CreateJobObjectW(None, None)
    x = _Luas()
    x.Dasar.LimitFlags = 0x2000   # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not (job and K.SetInformationJobObject(job, 9, ctypes.byref(x), ctypes.sizeof(x)) and K.AssignProcessToJobObject(job, K.GetCurrentProcess())):
        kirim(kejadian="peringatan", pesan=f"Job Object tidak terpasang ({ctypes.get_last_error()})")


def kirim(**isi: Any) -> None:
    with kunci:
        try:
            sys.stdout.write(json.dumps(isi, ensure_ascii=False) + "\n")
            sys.stdout.flush()
        except (OSError, ValueError):   # aplikasinya sudah tidak ada; pembersihan tetap berjalan
            pass


def nyalakan(p: dict[str, Any]) -> None:
    nama = p["nama"]
    with kunci:
        lama = anak.get(nama)
        if lama is not None and lama.poll() is None:
            kirim(kejadian="nyala", nama=nama, pid=lama.pid)
            return
    try:
        with open(p["log"], "ab") as log:
            log.write(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} {nama} dinyalakan ---\n".encode())
            log.flush()
            # grup sendiri supaya Ctrl+Break bisa dikirim ke satu anak; konsolnya ikut konsol tersembunyi penjaga
            x = subprocess.Popen(p["argumen"], cwd=p["folder"], env={**os.environ, **p.get("lingkungan", {}), "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"},
                                 stdin=subprocess.DEVNULL, stdout=log, stderr=log, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    except OSError as e:
        kirim(kejadian="gagal", nama=nama, pesan=str(e))
        return
    with kunci:
        anak[nama] = x
    kirim(kejadian="nyala", nama=nama, pid=x.pid)
    threading.Thread(target=tunggu, args=(nama, x), daemon=True).start()


def tunggu(nama: str, x: subprocess.Popen[bytes]) -> None:
    kode = x.wait()
    kirim(kejadian="berhenti", nama=nama, pid=x.pid, kode=kode, diminta=x.pid in diminta)


def hentikan(nama: str) -> None:
    x = anak.get(nama)
    if x is None or x.poll() is not None:
        return
    diminta.add(x.pid)
    try:
        os.kill(x.pid, signal.CTRL_BREAK_EVENT)
        x.wait(SOPAN)
    except (OSError, subprocess.TimeoutExpired):
        kirim(kejadian="peringatan", nama=nama, pesan="tidak berhenti sendiri, dipaksa")
        # python.exe milik venv hanya peluncur; pohonnya dimatikan utuh
        subprocess.run(["taskkill", "/PID", str(x.pid), "/T", "/F"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, check=False)


def hentikan_semua() -> None:
    t = [threading.Thread(target=hentikan, args=(n,)) for n in list(anak)]
    for x in t:
        x.start()
    for x in t:
        x.join(SOPAN + 6)


def main() -> None:
    signal.signal(signal.SIGBREAK, signal.SIG_IGN)   # Ctrl+Break ditujukan ke anak, bukan ke penjaga
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")
    pasang_job()
    kirim(kejadian="siap", pid=os.getpid())
    for baris in sys.stdin:
        try:
            p = json.loads(baris)
            if p["perintah"] == "nyala":
                nyalakan(p)
            elif p["perintah"] == "matikan":
                threading.Thread(target=hentikan, args=(p["nama"],), daemon=True).start()
            elif p["perintah"] == "selesai":
                break
        except (ValueError, KeyError) as e:
            kirim(kejadian="peringatan", pesan=f"Perintah tidak dimengerti: {type(e).__name__}")
    hentikan_semua()
    kirim(kejadian="selesai")


def lepas() -> int:
    """Electron dan python.exe milik venv menaruh anak langsungnya di job yang mati seketika bersama induknya. Cucunya tidak
    ikut, jadi penjaga yang sebenarnya dijalankan sebagai cucu: saat aplikasi crash ia tetap hidup dan sempat menutup rekaman."""
    exe = getattr(sys, "_base_executable", "") or sys.executable
    return subprocess.run([exe, "-X", "utf8", __file__, "--inti", *sys.argv[1:]], stdin=sys.stdin, stdout=sys.stdout, stderr=sys.stderr, creationflags=subprocess.CREATE_NO_WINDOW, check=False).returncode


if __name__ == "__main__":
    if "--inti" in sys.argv:
        main()
    else:
        sys.exit(lepas())
