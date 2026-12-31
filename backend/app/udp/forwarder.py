"""UDP forwarder mentah untuk meneruskan paket ke aplikasi lain (mis. AiMotor)."""

from __future__ import annotations

import logging
import socket
from collections.abc import Sequence

logger = logging.getLogger(__name__)


def parse_target(target: str | tuple[str, int]) -> tuple[str, int]:
    """Ubah string 'host:port' menjadi tuple (host, port)."""
    if isinstance(target, tuple):
        host, port = target
        if not (1 <= int(port) <= 65535):
            raise ValueError(f"Port target tidak valid: {port}")
        return str(host), int(port)

    if ":" not in target:
        raise ValueError(f"Format target forwarder harus 'host:port', dapat: {target!r}")
    host, port_str = target.rsplit(":", 1)
    host = host.strip()
    port = int(port_str.strip())
    if not host or not (1 <= port <= 65535):
        raise ValueError(f"Target forwarder tidak valid: {target!r}")
    return host, port


class UdpForwarder:
    """Meneruskan setiap datagram UDP mentah ke satu atau lebih target."""

    def __init__(
        self,
        targets: Sequence[str | tuple[str, int]] = (),
        enabled: bool = False,
    ) -> None:
        self.targets: list[tuple[str, int]] = [parse_target(t) for t in targets]
        self.enabled: bool = enabled
        self.forwarded_packets: int = 0
        self.send_errors: int = 0
        self._sock: socket.socket | None = None

    def _ensure_socket(self) -> socket.socket:
        if self._sock is None:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setblocking(False)
            self._sock = sock
        return self._sock

    def forward(self, data: bytes) -> int:
        """Kirim data mentah ke semua target jika enabled. Mengembalikan jumlah target sukses."""
        if not self.enabled or not self.targets:
            return 0

        sock = self._ensure_socket()
        sent_count = 0
        for target in self.targets:
            try:
                sock.sendto(data, target)
                sent_count += 1
            except OSError as exc:
                self.send_errors += 1
                logger.debug("Gagal meneruskan paket ke %s:%d: %s", target[0], target[1], exc)
        if sent_count > 0:
            self.forwarded_packets += 1
        return sent_count

    def close(self) -> None:
        if self._sock is not None:
            self._sock.close()
            self._sock = None
