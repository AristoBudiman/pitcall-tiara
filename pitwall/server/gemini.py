"""Penulis naskah lewat Gemini. Model dan pola failover mengikuti config aplikasi lama; key dimuat oleh pemuat yang sama."""
from __future__ import annotations

import json
import logging
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

from .rapat import SKEMA
from .setelan import REPO

logger = logging.getLogger(__name__)


class Kelebihan(RuntimeError):
    """Server Gemini menolak karena kuota (429)."""


class Penulis(Protocol):
    def tulis(self, prompt: str) -> dict[str, Any]: ...


def konfigurasi_lama(berkas: Path) -> Any | None:
    """Muat config aplikasi lama tanpa membuat atau mengubah apa pun. None bila berkasnya tidak ada."""
    if not berkas.exists():
        return None
    p = str(REPO / "backend")
    if p not in sys.path:
        sys.path.append(p)
    from app.config import load_config  # type: ignore[import-not-found]
    from app.sertifikat import pakai_sertifikat_windows  # type: ignore[import-not-found]
    pakai_sertifikat_windows()   # sebelum klien Gemini dibuat
    return load_config(config_path=berkas)


class PenulisGemini:
    def __init__(self, cfg: Any, key: str = "", catat: Callable[[], None] = lambda: None) -> None:
        e = cfg.engineer
        self._key, self._catat = key or cfg.gemini_api_key.strip(), catat
        self.model = [m for i, m in enumerate([e.model, *e.fallback_models]) if m and m not in [e.model, *e.fallback_models][:i]]
        self.batas = float(e.timeout_s)
        self._klien: Any = None

    @property
    def ada(self) -> bool:
        return bool(self._key)

    def tulis(self, prompt: str) -> dict[str, Any]:
        """Satu rapat, satu jawaban. Pindah model hanya bila model sebelumnya penuh atau tidak menjawab."""
        from google import genai
        from google.genai import types
        if self._klien is None:
            self._klien = genai.Client(api_key=self._key, http_options=types.HttpOptions(timeout=int(self.batas * 1000)))
        akhir: Exception | None = None
        t0 = time.monotonic()
        for i, m in enumerate(self.model):
            if time.monotonic() - t0 > self.batas:
                break
            # yang masih punya cadangan hanya boleh memakai separuh waktunya; Google menolak tenggat di bawah 10 detik, jadi batas ini hanya di sisi laptop
            pendek = types.HttpOptions(timeout=int(self.batas * 500), headers={"X-Server-Timeout": "10"}) if i + 1 < len(self.model) else None
            try:
                self._catat()
                r = self._klien.models.generate_content(model=m, contents=prompt, config=types.GenerateContentConfig(temperature=.7, max_output_tokens=900, response_mime_type="application/json", response_schema=SKEMA, http_options=pendek))
                return json.loads(r.text or "")
            except Exception as e:  # noqa: BLE001
                akhir = e
                kode = getattr(e, "code", None) or getattr(e, "status_code", None)
                logger.warning("Gemini %s gagal: %s", m, type(e).__name__)
                if kode not in (429, 500, 503, 504) and not isinstance(e, (TimeoutError, ValueError)) and "timeout" not in type(e).__name__.lower():
                    break
        if akhir is not None and (getattr(akhir, "code", None) == 429 or "RESOURCE_EXHAUSTED" in str(akhir)):
            raise Kelebihan("Gemini penuh") from akhir
        raise RuntimeError(f"Gemini tidak menjawab ({type(akhir).__name__ if akhir else 'waktu habis'})") from akhir
