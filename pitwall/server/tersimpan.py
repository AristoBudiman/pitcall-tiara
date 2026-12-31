"""Lap tersimpan dan pengaturan saat aplikasi telemetri mati. Memakai rute aplikasi lama apa adanya, tetapi databasenya dibuka hanya baca."""
from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import sqlite3
import sys
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI

from .gemini import konfigurasi_lama
from .setelan import REPO

logger = logging.getLogger(__name__)
BOLEH = re.compile(r"^(sessions|laps|tracks/\d+/corners|config/thresholds|settings|events|coach/analyze)(/.*)?$")


class Tersimpan:
    def __init__(self, config: Path) -> None:
        self.config, self.klien, self.kunci = config, None, asyncio.Lock()

    async def siapkan(self) -> None:
        """Modul lama butuh beberapa detik untuk dimuat, jadi dimuat di latar saat server baru menyala."""
        with contextlib.suppress(Exception):
            await asyncio.to_thread(self._muat)

    @staticmethod
    def _muat() -> tuple[Any, Any]:
        if str(REPO / "backend") not in sys.path:
            sys.path.append(str(REPO / "backend"))
        from app.api.routes import router  # type: ignore[import-not-found]
        from app.store.db import TelemetryStore  # type: ignore[import-not-found]
        return router, TelemetryStore

    def _buka(self) -> httpx.AsyncClient | None:
        """Dibuka saat pertama dibutuhkan. None bila database atau modul lamanya tidak ada."""
        cfg = konfigurasi_lama(self.config)
        if cfg is None:
            return None
        router, TelemetryStore = self._muat()
        berkas = Path(cfg.database_path())
        if not berkas.exists():
            return None
        # tanpa berkas -wal, SQLite akan membuat berkas pendamping walau hanya membaca; immutable mencegahnya
        wal = berkas.with_name(berkas.name + "-wal")
        buka = f"{berkas.resolve().as_uri()}?mode=ro" + ("" if wal.exists() and wal.stat().st_size else "&immutable=1")

        class HanyaBaca(TelemetryStore):  # type: ignore[misc]
            def init_db(self) -> None:
                self._conn = sqlite3.connect(buka, uri=True, check_same_thread=False)
                self._conn.row_factory = sqlite3.Row

        simpanan = HanyaBaca(berkas)
        simpanan.init_db()
        app = FastAPI(openapi_url=None)
        app.include_router(router)
        app.state.store, app.state.config = simpanan, cfg
        return httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False), base_url="http://tersimpan")

    async def jawab(self, jalur: str, params: Any) -> httpx.Response | None:
        if not BOLEH.match(jalur):
            return None
        async with self.kunci:
            if self.klien is None:
                try:
                    self.klien = await asyncio.to_thread(self._buka)
                except Exception as e:  # noqa: BLE001
                    logger.warning("Lap tersimpan tidak bisa dibuka: %s", type(e).__name__)
        if self.klien is None:
            return None
        r = await self.klien.get(f"/api/{jalur}", params=params)
        return r if r.status_code < 500 else None

    async def tutup(self) -> None:
        """Dilepas saat aplikasi telemetri hidup lagi, supaya databasenya tidak dipegang dua proses."""
        if self.klien is not None:
            await self.klien.aclose()
            self.klien = None
