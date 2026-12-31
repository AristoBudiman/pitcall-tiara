"""python -m server [--mode live|simulasi] [--port 8100] [--jaringan]"""
import argparse
import logging

import uvicorn

from .aplikasi import buat
from .setelan import Setelan

p = argparse.ArgumentParser(description="Server PitCall")
p.add_argument("--mode", choices=("live", "simulasi"))
p.add_argument("--port", type=int)
p.add_argument("--jaringan", action="store_true", help="bisa dibuka dari HP di Wi-Fi yang sama (hanya melihat)")
a = p.parse_args()
st = Setelan.dari_lingkungan()
st.mode, st.port, st.host = a.mode or st.mode, a.port or st.port, "0.0.0.0" if a.jaringan else st.host
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s", datefmt="%H:%M:%S")
logging.getLogger("httpx").setLevel(logging.WARNING)
uvicorn.run(buat(st), host=st.host, port=st.port, log_level="warning", ws_max_size=2**20, timeout_graceful_shutdown=3)
