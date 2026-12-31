"""Pembaca MP3 pengganti dibandingkan dengan PyAV asli: bunyinya harus sama walau datanya datang sepotong-sepotong.

Pakai: .venv/Scripts/python.exe pitwall/pemasangan/uji_av.py <folder berisi miniaudio>
"""
import importlib.util
import io
import random
import sys
from pathlib import Path

import av
import numpy as np

sys.path.insert(0, sys.argv[1])
s = importlib.util.spec_from_file_location("av_ringan", Path(__file__).parent / "pengganti" / "av" / "__init__.py")
ringan = importlib.util.module_from_spec(s)
s.loader.exec_module(ringan)


def buka(pustaka, mp3: bytes, potongan: list[int]) -> np.ndarray:
    c, out, i = pustaka.CodecContext.create("mp3", "r"), [], 0
    for n in potongan:
        for p in c.parse(mp3[i:i + n]):
            out += c.decode(p)
        i += n
    for p in c.parse(b""):
        out += c.decode(p)
    out += c.decode(None)
    x = [np.asarray(f.to_ndarray(), dtype=np.float64).ravel() / (1 if f.to_ndarray().dtype.kind == "f" else 32768) for f in out]
    return np.concatenate(x)


random.seed(1)
for laju, bit in ((24000, 48000), (44100, 128000)):
    t = np.arange(laju * 4) / laju
    asli = (0.4 * np.sin(2 * np.pi * (180 + 300 * t) * t) * (np.sin(9 * t) > -.3) + 0.05 * np.random.default_rng(1).standard_normal(t.size)).astype(np.float32)
    b = io.BytesIO()
    with av.open(b, "w", format="mp3", options={"write_xing": "0", "id3v2_version": "0"}) as w:
        a = w.add_stream("libmp3lame", rate=laju, layout="mono")
        a.bit_rate = bit
        f = av.AudioFrame.from_ndarray((asli * 32767).astype(np.int16)[None], format="s16", layout="mono")
        f.sample_rate = laju
        for p in [*a.encode(f), *a.encode(None)]:
            w.mux(p)
    mp3, pot = b.getvalue(), []
    while sum(pot) < len(mp3):
        pot.append(random.choice((100, 720, 720, 1440, 33)))
    x, y = buka(av, mp3, pot), buka(ringan, mp3, pot)
    n = min(x.size, y.size)
    geser = min(range(-2400, 2401), key=lambda g: float(np.mean((x[3000:n - 6000] - y[3000 + g:n - 6000 + g]) ** 2)))
    beda = np.sqrt(np.mean((x[3000:n - 6000] - y[3000 + geser:n - 6000 + geser]) ** 2)) / np.sqrt(np.mean(x**2))
    ok = beda < .01 and abs(x.size - y.size) <= 3456
    print("lolos" if ok else "GAGAL", f"{laju} Hz: beda {beda:.5f}, geser {geser}, panjang {x.size} dan {y.size}")
    assert ok
