"""Menjalankan aplikasi telemetri yang sebenarnya dengan setir, mikrofon, dan speaker tiruan. Hanya untuk uji.

UJI_ALAT   folder pertukaran: tombol radio ditekan selama berkas `tekan` ada (isinya nama WAV yang "diucapkan"),
           dan setiap suara yang seharusnya terdengar ditulis menjadi suara-<n>.wav. Tidak ada yang diputar.
UJI_ASLI   berkas yang dijalankan sesudahnya; kosong berarti `-m app.main`.
"""
import os
import runpy
import sys
import threading
import time
import wave
from pathlib import Path

ALAT = Path(os.environ["UJI_ALAT"])
asli = os.environ.get("UJI_ASLI")
if asli:
    sys.path.insert(0, str(Path(asli).resolve().parents[2] / "backend"))
import numpy as np  # noqa: E402
import pygame  # noqa: E402
import sounddevice as sd  # noqa: E402

nomor, kunci = [0], threading.Lock()


def tulis(potongan, laju, kanal=1):
    if not potongan:
        return
    x = (np.clip(np.concatenate(potongan), -1, 1) * 32767).astype("<i2")
    with kunci:
        nomor[0] += 1
        f = ALAT / f"suara-{nomor[0]:03}.wav"
    with wave.open(str(f.with_suffix(".tmp")), "wb") as w:
        w.setnchannels(kanal)
        w.setsampwidth(2)
        w.setframerate(int(laju))
        w.writeframes(x.tobytes())
    f.with_suffix(".tmp").replace(f)


class Speaker:
    def __init__(self, samplerate=24000, channels=1, **_):
        self.r, self.k, self.isi, self.active = samplerate, channels, [], True

    def start(self): ...
    def write(self, x):
        self.isi.append(np.asarray(x, dtype="float32").reshape(-1).copy())

    def stop(self):
        tulis(self.isi, self.r, self.k)
        self.isi, self.active = [], False

    abort = close = stop


class Mikrofon:
    def __init__(self, samplerate=16000, callback=None, **_):
        self.r, self.cb = samplerate, callback

    def start(self):
        try:
            nama = (ALAT / "tekan").read_text().strip()
        except OSError:
            return
        with wave.open(str(ALAT / nama), "rb") as w:
            x, r = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype("float32"), w.getframerate()
        x = np.interp(np.arange(0, len(x), r / self.r), np.arange(len(x)), x).astype("<i2")
        self.cb(x.tobytes(), len(x), None, None)

    def stop(self): ...
    close = stop


class Setir:
    """Satu setir bernama "Setir Uji" dengan dua belas tombol; tombol 5 mengikuti berkas `tekan`."""

    def __init__(self, i=0): ...
    def init(self): ...
    def quit(self): ...
    def get_name(self):
        return "Setir Uji"

    def get_numbuttons(self):
        return 12

    def get_button(self, i):
        return i == 4 and (ALAT / "tekan").exists()


class Joystick:
    Joystick = Setir
    init = quit = staticmethod(lambda: None)
    get_init = staticmethod(lambda: True)
    get_count = staticmethod(lambda: 1)


sd.play = lambda x, samplerate=24000, **_: tulis([np.asarray(x, dtype="float32").reshape(-1)], samplerate)
sd.stop = lambda *a, **k: None
sd.get_stream = lambda: None
sd.OutputStream, sd.RawInputStream, sd.query_devices = Speaker, Mikrofon, lambda *a, **k: {"name": "Mikrofon Uji", "max_input_channels": 1}
pygame.joystick = Joystick
print("perangkat tiruan siap", time.strftime("%H:%M:%S"), sys.executable, flush=True)
if asli:
    sys.argv = [asli]
    runpy.run_path(asli, run_name="__main__")
else:
    runpy.run_module("app.main", run_name="__main__", alter_sys=True)
