"""Pengganti kecil untuk PyAV di dalam installer, hanya yang dipakai PitCall: membuka MP3 dari Edge TTS sepotong demi sepotong.

PyAV membawa FFmpeg yang dirakit dengan x264 dan x265 (GPL), padahal yang dibutuhkan hanya pembaca MP3. Di sini dipakai miniaudio (MIT).
faster-whisper ikut mengimpor nama ini, tetapi PitCall selalu memberinya deretan angka, bukan berkas.
"""
from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import miniaudio
import numpy as np

LAJU = {0: (11025, 12000, 8000), 2: (22050, 24000, 16000), 3: (44100, 48000, 32000)}   # kode versi MPEG
BIT = {1: (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320), 2: (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)}
ULANG = 12   # bingkai yang dibuka ulang supaya sambungannya mulus: MP3 meminjam bit dari bingkai sebelumnya


class Bingkai:
    format = SimpleNamespace(is_planar=False)

    def __init__(self, isi: Any, laju: int) -> None:
        self._isi, self.sample_rate = isi, laju

    def to_ndarray(self) -> Any:
        return self._isi


def _kepala(b: bytes | bytearray, i: int) -> tuple[int, int, int] | None:
    """(panjang bingkai, laju, sampel per bingkai) bila di i ada kepala MPEG Layer III yang sah."""
    if i + 4 > len(b) or b[i] != 0xFF or b[i + 1] & 0xE0 != 0xE0:
        return None
    versi, lapis, bit, laju, isi = b[i + 1] >> 3 & 3, b[i + 1] >> 1 & 3, b[i + 2] >> 4, b[i + 2] >> 2 & 3, b[i + 2] >> 1 & 1
    if versi == 1 or lapis != 1 or bit in (0, 15) or laju == 3:
        return None
    sampel, hz = 1152 if versi == 3 else 576, LAJU[versi][laju]
    return sampel // 8 * BIT[1 if versi == 3 else 2][bit] * 1000 // hz + isi, hz, sampel


class CodecContext:
    @classmethod
    def create(cls, nama: str, arah: str = "r") -> "CodecContext":
        if nama != "mp3" or arah != "r":
            raise ValueError("Hanya pembaca MP3 yang tersedia")
        return cls()

    def __init__(self) -> None:
        self._sisa, self._lama = bytearray(), []   # type: bytearray, list[bytes]

    def parse(self, data: bytes) -> list[list[bytes]]:
        """Bingkai MP3 utuh yang sudah lengkap, dalam satu paket."""
        self._sisa += data
        out, i = [], 0
        while i + 4 <= len(self._sisa):
            k = _kepala(self._sisa, i)
            if k is None:
                i += 1
            elif i + k[0] > len(self._sisa):
                break
            else:
                out.append(bytes(self._sisa[i:i + k[0]]))
                i += k[0]
        del self._sisa[:i]
        return [out] if out else []

    def decode(self, paket: list[bytes] | None) -> list[Bingkai]:
        if not paket:
            return []
        k = _kepala(paket[0], 0)
        assert k is not None
        d = miniaudio.decode(b"".join([*self._lama, *paket]), output_format=miniaudio.SampleFormat.SIGNED16, nchannels=1, sample_rate=k[1])
        self._lama = [*self._lama, *paket][-ULANG:]
        baru = np.frombuffer(d.samples, dtype=np.int16)[-len(paket) * k[2]:]
        return [Bingkai(baru.copy(), k[1])] if baru.size else []


def open(*_: Any, **__: Any) -> Any:  # noqa: A001
    raise RuntimeError("Membuka berkas audio tidak tersedia di aplikasi terpasang")
