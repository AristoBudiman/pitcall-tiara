"""Antarmuka kecil untuk penyedia AI. Sekarang hanya Gemini; penyedia lain cukup menulis kelas dengan empat kemampuan ini.

  tanya(teks)        kru/gemini.py  GeminiKru.ask           di aplikasi telemetri, bersama data balapan
  kenali(suara)      kru/gemini.py  GeminiKru.ask_audio     mengenali ucapan sekaligus menjawabnya
  rapat(prompt)      server/gemini.py  PenulisGemini.tulis  di server pit wall
  coba()             di bawah ini                           tanpa menghasilkan teks, jadi tidak memakan jatah jawaban

Yang memilih kapan penyedia dipakai adalah kru/otak.py dan server/inti.py. Angka dan strategi tidak pernah berasal dari sini.
"""
from __future__ import annotations

import logging
import traceback
from collections.abc import Callable
from typing import Any, Protocol

HASIL = ("berhasil", "salah", "dibatasi", "kuota", "sibuk", "internet", "antivirus", "lain")
logger = logging.getLogger(__name__)


class Penyedia(Protocol):
    def tanya(self, teks: str) -> Any: ...
    def kenali(self, suara: bytes) -> Any: ...
    def rapat(self, prompt: str) -> dict[str, Any]: ...
    def coba(self) -> str: ...


def rapikan_key(x: Any) -> str:
    """Key yang ditempel sering membawa spasi, tanda kutip, atau awalan GEMINI_API_KEY=. Kosong bila bentuknya tidak mungkin sebuah key."""
    k = str(x or "").strip().removeprefix("GEMINI_API_KEY=").strip().strip("\"'").strip()
    return k if 20 <= len(k) <= 300 and k.isascii() and k.isprintable() and not any(c.isspace() for c in k) else ""


def sebab(e: BaseException) -> str:
    rantai: list[BaseException] = []
    kini: BaseException | None = e
    while kini is not None and kini not in rantai and len(rantai) < 8:
        rantai.append(kini)
        kini = kini.__cause__ or kini.__context__
    t = " ".join(f"{type(x).__name__} {x}" for x in rantai).lower()
    kode = next((c for x in rantai for c in (getattr(x, "code", None), getattr(x, "status_code", None)) if isinstance(c, int)), None)
    if "certificate" in t:
        return "antivirus"
    if kode == 429 or "resource_exhausted" in t:
        return "kuota"
    if kode == 401 or "api key not valid" in t or "api key expired" in t or "api_key_invalid" in t or "unauthenticated" in t:
        return "salah"
    if kode == 403 or "permission_denied" in t:
        return "dibatasi"
    if kode is not None and 500 <= kode < 600:
        return "sibuk"
    if any(isinstance(x, (ConnectionError, TimeoutError, OSError)) for x in rantai) or any(q in t for q in ("connecterror", "connecttimeout", "readtimeout", "getaddrinfo")):
        return "internet"
    return "lain"


def coba_gemini(key: str, batas_s: float = 10.0, klien: Callable[..., Any] | None = None) -> str:
    """Meminta daftar model: membuktikan key dan sambungan tanpa meminta satu kata pun."""
    k: Any = None
    try:
        if klien is None:
            from google import genai
            klien = genai.Client
        from google.genai import types
        k = klien(api_key=key, http_options=types.HttpOptions(timeout=int(batas_s * 1000)))   # disimpan: klien yang dibuang menutup sambungannya sebelum jawabannya datang
        next(iter(k.models.list(config={"page_size": 1})), None)
        return "berhasil"
    except Exception as e:  # noqa: BLE001
        hasil = sebab(e)
        if hasil == "lain":
            logger.warning("Uji sambungan Gemini gagal: %s: %s", type(e).__name__, str(e).replace(key, "[key]")[:500])
        return hasil
    finally:
        if callable(tutup := getattr(k, "close", None)):
            tutup()


# ---------- catatan tidak pernah memuat key ----------
_RAHASIA: set[str] = set()


def rahasiakan(key: str) -> None:
    """Semua baris log proses ini disaring dari key itu, termasuk rincian galat pustaka lain."""
    if len(key) < 12:
        return
    if not _RAHASIA:
        asli = logging.getLogRecordFactory()

        def buat(*a: Any, **k: Any) -> logging.LogRecord:
            r = asli(*a, **k)
            try:
                t = r.getMessage()
            except Exception:  # noqa: BLE001
                return r
            if any(x in t for x in _RAHASIA):
                r.msg, r.args = _sensor(t), None
            if r.exc_info and r.exc_info[0] is not None:
                g = "".join(traceback.format_exception(*r.exc_info)).rstrip()
                if any(x in g for x in _RAHASIA):
                    r.exc_text = _sensor(g)
            return r
        logging.setLogRecordFactory(buat)
    _RAHASIA.add(key)


def _sensor(t: str) -> str:
    for x in _RAHASIA:
        t = t.replace(x, "[key]")
    return t
