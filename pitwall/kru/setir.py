"""Mencari tombol setir untuk radio: pemakai menekan tombolnya, nama perangkat dan nomor tombolnya dicatat.

Pencariannya berjalan di proses sendiri. SDL tidak tahan dipakai dua thread, dan pemantau tombol yang aktif juga memakainya.
Dijalankan langsung (`python setir.py <detik>`) berkas ini menulis satu JSON: {"nama": ..., "tombol": ..., "perangkat": [...]}.
"""
from __future__ import annotations

import json
import logging
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)
BATAS = 12.0


def cari(detik: float) -> dict[str, Any]:
    import os
    os.environ.update(SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS="1", PYGAME_HIDE_SUPPORT_PROMPT="1")
    import pygame
    pygame.init()
    pygame.joystick.init()
    alat = [pygame.joystick.Joystick(i) for i in range(pygame.joystick.get_count())]
    for a in alat:
        a.init()
    out: dict[str, Any] = {"nama": None, "tombol": None, "perangkat": [a.get_name() for a in alat]}
    t = time.monotonic()
    pygame.event.pump()
    time.sleep(.2)
    pygame.event.pump()
    lama = [[a.get_button(i) for i in range(a.get_numbuttons())] for a in alat]   # saklar yang memang selalu menyala tidak dihitung
    while alat and time.monotonic() - t < detik:
        pygame.event.pump()
        for a, sebelum in zip(alat, lama, strict=True):
            for i in range(a.get_numbuttons()):
                kini = a.get_button(i)
                if kini and not sebelum[i]:
                    return {**out, "nama": a.get_name(), "tombol": i}
                sebelum[i] = kini
        time.sleep(.02)
    return out


def cari_terpisah(detik: float = BATAS) -> dict[str, Any]:
    try:
        r = subprocess.run([sys.executable, str(Path(__file__).resolve()), str(detik)], capture_output=True, timeout=detik + 15, check=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        x = json.loads(r.stdout.decode("utf-8").strip().splitlines()[-1])
        return x if isinstance(x, dict) else {"nama": None, "tombol": None, "perangkat": []}
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired) as e:
        logger.warning("Pencarian tombol setir gagal: %s", type(e).__name__)
        return {"nama": None, "tombol": None, "perangkat": []}


if __name__ == "__main__":
    print(json.dumps(cari(float(sys.argv[1]) if len(sys.argv) > 1 else BATAS)))
