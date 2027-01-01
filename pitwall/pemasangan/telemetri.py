"""Aplikasi telemetri di dalam PitCall yang dipasang lewat installer. Kodenya sama; yang berbeda hanya letak data pemakai.

Semua yang ditulis (setelan, database, log, cache suara, rekaman) ada di folder data pemakai, bukan di folder pemasangan.
Dijalankan aplikasi desktop dengan PITWALL_CONFIG_LAMA (config.toml pemakai), PITWALL_MODEL, dan PITWALL_HULU (alamat API).
"""
from __future__ import annotations

import logging
import os
import shutil
import sys
from pathlib import Path

SINI = Path(__file__).resolve().parent
PITWALL = SINI.parent
sys.path.insert(0, str(PITWALL.parent / "backend"))

import uvicorn  # noqa: E402

from app.config import AppConfig, load_config  # noqa: E402
from app.main import create_app  # noqa: E402


def siapkan() -> AppConfig:
    f = Path(os.environ["PITWALL_CONFIG_LAMA"])
    if not f.exists():
        f.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SINI / "config.awal.toml", f)
    cfg = load_config(config_path=f, env_path=f.parent / ".env")
    # letak bahan mengikuti folder pemasangan yang sekarang, jadi tidak basi setelah diperbarui atau dipindah
    cfg.voice.piper_executable = sys.executable
    if cfg.voice.tts_engine not in ("windows", "mock"):   # setelan dari versi yang masih membawa Edge dan suara Piper Indonesia
        cfg.voice.tts_engine = "windows"
    cfg.voice.stt_model = str(Path(os.environ["PITWALL_MODEL"]) / "whisper-base")
    host, _, port = os.environ.get("PITWALL_HULU", "127.0.0.1:8000").rpartition(":")
    cfg.api.host, cfg.api.port = host, int(port)
    return cfg


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    cfg = siapkan()
    uvicorn.run(create_app(cfg, enable_udp=True), host=cfg.api.host, port=cfg.api.port, log_level="info")


if __name__ == "__main__":
    main()
