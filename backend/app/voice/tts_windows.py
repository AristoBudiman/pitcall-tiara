"""Suara bawaan Windows lewat WinRT. Dibuat di laptop, tanpa internet, dan tanpa paket suara tambahan dari PitCall."""

from __future__ import annotations

import ctypes
import logging
import os
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.voice.tts import BaseTtsEngine, _play_wav_bytes, make_silent_wav

logger = logging.getLogger(__name__)
CARI_LAGI_S = 10.0  # jeda memeriksa apakah suaranya baru ditambahkan pemakai


def _pustaka_c_windows() -> None:
    """Muat msvcp140.dll milik Windows sebelum winrt memuat salinan lama di paketnya.

    Satu proses hanya memakai satu salinan. Dengan yang lama, Whisper yang dimuat sesudahnya menjatuhkan seluruh proses.
    """
    try:
        ctypes.WinDLL(str(Path(os.environ["SystemRoot"]) / "System32" / "msvcp140.dll"))
    except (KeyError, OSError) as e:
        logger.warning("msvcp140.dll milik Windows tidak bisa dimuat: %s", e)


class WindowsTtsEngine(BaseTtsEngine):
    """Membacakan satu bahasa dengan suara Windows untuk bahasa itu. Bila belum ada, diam dan tidak meminjam suara bahasa lain."""

    is_mock = False
    engine_name = "windows"

    def __init__(self, bahasa: str = "id", *, rate: float = 1.15) -> None:
        self.bahasa, self.rate = bahasa, rate
        self._pembicara: Any = None
        self._dicari = -1e9
        self.nama = ""
        self._kunci = threading.Lock()
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._speaking = False

    @staticmethod
    def daftar() -> list[tuple[str, str, Any]]:
        """Nama, bahasa, dan objek tiap suara yang terpasang di Windows."""
        _pustaka_c_windows()
        from winrt.windows.media.speechsynthesis import SpeechSynthesizer

        return [(v.display_name, v.language, v) for v in SpeechSynthesizer.all_voices]

    def _siap(self) -> Any:
        with self._kunci:
            if self._pembicara is None and time.monotonic() - self._dicari > CARI_LAGI_S:
                self._dicari = time.monotonic()
                try:
                    cocok = [v for v in self.daftar() if v[1].lower().split("-")[0] == self.bahasa]
                    if cocok:
                        from winrt.windows.media.speechsynthesis import SpeechSynthesizer

                        p = SpeechSynthesizer()
                        p.voice = cocok[0][2]
                        p.options.speaking_rate = self.rate
                        self._pembicara, self.nama = p, cocok[0][0]
                        logger.info("Suara Windows untuk bahasa %s: %s", self.bahasa, cocok[0][0])
                except (ImportError, OSError) as e:
                    logger.warning("Suara Windows tidak bisa dipakai: %s", e)
            return self._pembicara

    @property
    def tersedia(self) -> bool:
        return self._siap() is not None

    def periksa(self) -> bool:
        """Cari sekarang juga, atas permintaan pemakai yang baru menambahkan suaranya."""
        with self._kunci:
            self._dicari = -1e9
        return self.tersedia

    def warmup(self) -> bool:
        if self.tersedia:
            self.synthesize("ok")
        self.is_warmed_up = True
        return self.tersedia

    @property
    def is_speaking(self) -> bool:
        with self._lock:
            return self._speaking

    def synthesize(self, text: str) -> bytes:
        p = self._siap()
        if p is None or not text.strip():
            return make_silent_wav(20)
        from winrt.windows.storage.streams import Buffer, InputStreamOptions

        with self._kunci:  # satu kalimat dalam satu waktu
            aliran = p.synthesize_text_to_stream_async(text.strip()).get()
            try:
                isi = Buffer(aliran.size)
                return bytes(memoryview(aliran.read_async(isi, aliran.size, InputStreamOptions.NONE).get()))
            finally:
                aliran.close()

    def speak(self, text: str, *, volume: float = 1.0, on_audio_start: Callable[[], None] | None = None) -> float:
        if not self.tersedia:
            logger.info("Belum ada suara Windows untuk bahasa %s; hanya tampil sebagai teks.", self.bahasa)
            return 0.0
        self._stop_event.clear()
        wav = self.synthesize(text)
        with self._lock:
            self._speaking = True
        try:
            return _play_wav_bytes(wav, volume=volume, stop_event=self._stop_event, on_audio_start=on_audio_start)
        finally:
            with self._lock:
                self._speaking = False

    def stop(self) -> None:
        self._stop_event.set()
        try:
            import sounddevice as sd

            sd.stop()
        except Exception:
            pass
