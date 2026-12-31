"""Asyncio UDP listener, penghitung paket per ID per detik, dan integrasi pipeline."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections import Counter
from collections.abc import Callable
from typing import TYPE_CHECKING

from app.parser.header import (
    HEADER_SIZE,
    PACKET_NAMES,
    SUPPORTED_FORMATS,
    PacketHeader,
    parse_header,
)

if TYPE_CHECKING:
    from app.udp.forwarder import UdpForwarder
    from app.udp.recorder import PacketRecorder

logger = logging.getLogger(__name__)

PacketHandler = Callable[[PacketHeader, bytes, int], None]


class _ReceiverProtocol(asyncio.DatagramProtocol):
    def __init__(self, receiver: UdpReceiver) -> None:
        self._receiver = receiver

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        self._receiver.handle_datagram(data, addr)

    def error_received(self, exc: Exception) -> None:
        logger.warning("UDP socket error: %s", exc)


class UdpReceiver:
    """Penerima paket UDP F1 25 / 2026 berbasis asyncio."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 20777,
        expected_format: int = 2025,
        forwarder: UdpForwarder | None = None,
        recorder: PacketRecorder | None = None,
        on_packet: PacketHandler | None = None,
        stats_interval_s: float = 5.0,
    ) -> None:
        self.host = host
        self.port = port
        self.expected_format = expected_format
        self.forwarder = forwarder
        self.recorder = recorder
        self.on_packet = on_packet
        self.stats_interval_s = stats_interval_s

        self._transport: asyncio.DatagramTransport | None = None
        self._stats_task: asyncio.Task[None] | None = None
        self._last_stats_monotonic: float = 0.0

        self.total_datagrams: int = 0
        self.short_datagrams: int = 0
        self.ignored_format_packets: int = 0
        self.counts_by_id: Counter[int] = Counter()
        self._window_counts_by_id: Counter[int] = Counter()
        self.last_rates_per_sec: dict[int, float] = {}
        self._warned_formats: set[int] = set()

    @property
    def bound_port(self) -> int:
        if self._transport is None:
            return self.port
        sockname = self._transport.get_extra_info("sockname")
        if sockname and len(sockname) >= 2:
            return int(sockname[1])
        return self.port

    async def start(self) -> None:
        if self._transport is not None:
            return
        loop = asyncio.get_running_loop()
        transport, _ = await loop.create_datagram_endpoint(
            lambda: _ReceiverProtocol(self),
            local_addr=(self.host, self.port),
        )
        sock = transport.get_extra_info("socket")
        if sock is not None:
            import socket

            with contextlib.suppress(OSError):
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1_048_576)
        self._transport = transport
        self._last_stats_monotonic = time.monotonic()
        if self.stats_interval_s > 0:
            self._stats_task = asyncio.create_task(self._stats_loop())
        logger.info(
            "UDP receiver mendengarkan di %s:%d (format=%d)",
            self.host,
            self.bound_port,
            self.expected_format,
        )

    async def stop(self) -> None:
        if self._stats_task is not None:
            self._stats_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._stats_task
            self._stats_task = None

        if self._transport is not None:
            self._transport.close()
            self._transport = None

    def handle_datagram(self, data: bytes, addr: tuple[str, int] | None = None) -> None:
        """Proses satu datagram UDP: forward -> validasi header -> rekam -> hitung -> callback."""
        now_ns = time.time_ns()
        self.total_datagrams += 1

        if self.forwarder is not None and self.forwarder.enabled:
            self.forwarder.forward(data)

        if len(data) < HEADER_SIZE:
            self.short_datagrams += 1
            logger.debug("Datagram terlalu pendek (%d byte) dari %s", len(data), addr)
            return

        header = parse_header(data)

        if header.packet_format not in SUPPORTED_FORMATS:
            self.ignored_format_packets += 1
            if header.packet_format not in self._warned_formats:
                self._warned_formats.add(header.packet_format)
                logger.warning(
                    "Paket dengan packetFormat tak dikenal (%d) diterima; mengabaikan paket format ini.",
                    header.packet_format,
                )
            return

        if header.packet_format != self.expected_format:
            self.ignored_format_packets += 1
            if header.packet_format not in self._warned_formats:
                self._warned_formats.add(header.packet_format)
                logger.warning(
                    "Paket packetFormat=%d tidak cocok dengan konfigurasi format=%d; mengabaikan.",
                    header.packet_format,
                    self.expected_format,
                )
            return

        # Paket yang belum diparsing tetap diterima, direkam, dan dihitung
        if self.recorder is not None and self.recorder.enabled:
            self.recorder.write_packet(data, timestamp_ns=now_ns, session_uid=header.session_uid)

        self.counts_by_id[header.packet_id] += 1
        self._window_counts_by_id[header.packet_id] += 1

        if self.on_packet is not None:
            try:
                self.on_packet(header, data, now_ns)
            except Exception:
                logger.exception("Kesalahan pada handler paket ID=%d", header.packet_id)

    def flush_stats_snapshot(self, now_monotonic: float | None = None) -> dict[int, float]:
        """Hitung laju paket per ID per detik sejak jendela terakhir dan catat ke log."""
        now = now_monotonic if now_monotonic is not None else time.monotonic()
        elapsed = max(now - self._last_stats_monotonic, 1e-6)
        self._last_stats_monotonic = now

        rates: dict[int, float] = {
            pid: count / elapsed
            for pid, count in sorted(self._window_counts_by_id.items())
            if count > 0
        }
        self._window_counts_by_id.clear()
        self.last_rates_per_sec = rates

        if rates:
            summary = ", ".join(
                f"{PACKET_NAMES.get(pid, f'ID{pid}')}({pid}): {rate:.1f}/s"
                for pid, rate in rates.items()
            )
            logger.info("Laju paket UDP: %s", summary)
        else:
            logger.debug("Laju paket UDP: 0 paket dalam %.1fs terakhir", elapsed)
        return rates

    async def _stats_loop(self) -> None:
        while True:
            await asyncio.sleep(self.stats_interval_s)
            self.flush_stats_snapshot()
