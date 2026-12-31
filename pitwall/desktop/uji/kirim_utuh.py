"""Mengirim sesi buatan ke port UDP uji dengan kecepatan dua kali aslinya, sampai dihentikan. Pakai: python kirim_utuh.py <sesi.bin> <port>"""
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "backend"))
from app.udp.recorder import iter_recorded_packets  # noqa: E402

port = int(sys.argv[2])
assert port != 20777, "port game asli tidak boleh dipakai"
s, t0, awal = socket.socket(socket.AF_INET, socket.SOCK_DGRAM), time.perf_counter(), None
for r in iter_recorded_packets(Path(sys.argv[1])):
    awal = awal or r.timestamp_ns
    if (jeda := (r.timestamp_ns - awal) / 2e9 - (time.perf_counter() - t0)) > 0:
        time.sleep(jeda)
    s.sendto(r.data, ("127.0.0.1", port))
