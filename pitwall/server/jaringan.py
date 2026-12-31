"""Pintu kedua untuk HP di Wi-Fi yang sama, dibuka dan ditutup tanpa memulai ulang server. HP hanya bisa melihat."""
from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import socket
from collections.abc import Iterator
from typing import Any

import uvicorn

from .bahasa import pesan

logger = logging.getLogger(__name__)


def alamat_lan() -> str | None:
    """Alamat komputer ini di jaringan lokal. Soket UDP yang "tersambung" hanya memilih rute; tidak ada paket yang dikirim."""
    if x := os.environ.get("PITWALL_ALAMAT_LAN"):
        return x
    with contextlib.suppress(OSError), socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(("10.255.255.255", 1))
        ip: str = s.getsockname()[0]
        return None if ip.startswith("127.") else ip
    return None


class _Tambahan(uvicorn.Server):
    @contextlib.contextmanager
    def capture_signals(self) -> Iterator[None]:   # sinyal diurus server utama
        yield


class Pintu:
    def __init__(self, app: Any, port: int, terbuka: bool) -> None:
        self.app, self.port, self.selalu = app, port, terbuka
        self._server: _Tambahan | None = None
        self._tugas: asyncio.Task[None] | None = None
        self._ip: str | None = None

    def ringkas(self) -> dict[str, Any]:
        ip = alamat_lan() if self.selalu else self._ip
        return {"nyala": self.selalu or self._tugas is not None, "alamat": f"http://{ip}:{self.port}/" if ip else None, "tetap": self.selalu}

    async def buka(self) -> dict[str, Any] | None:
        """None bila berhasil, atau pesan berisi penyebab gagalnya."""
        if self.selalu or self._tugas is not None:
            return None
        ip = alamat_lan()
        if ip is None:
            return pesan("jaringan.tanpa_wifi")
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.bind((ip, self.port))
        except OSError as e:
            s.close()
            return pesan("jaringan.port", port=self.port, ip=ip, sebab=str(e.strerror or e))
        self._ip = ip
        self._server = _Tambahan(uvicorn.Config(self.app, lifespan="off", log_level="warning", ws_max_size=2**20, timeout_graceful_shutdown=1))
        self._tugas = asyncio.create_task(self._server.serve(sockets=[s]))
        logger.info("Pintu HP dibuka")
        return None

    async def tutup(self) -> None:
        if self._server is None or self._tugas is None:
            return
        self._server.should_exit = True
        with contextlib.suppress(asyncio.TimeoutError, asyncio.CancelledError):
            await asyncio.wait_for(self._tugas, 4)
        self._server = self._tugas = self._ip = None
