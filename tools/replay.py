"""Pemutar ulang file rekaman paket UDP (.bin) ke socket UDP."""

from __future__ import annotations

import argparse
import asyncio
import logging
import socket
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.udp.recorder import iter_recorded_packets  # noqa: E402

logger = logging.getLogger(__name__)


def parse_speed(speed_spec: str | float | int | None) -> float | None:
    """Konversi spesifikasi kecepatan ('1x', '4x', 'max', 2.0) ke faktor pengali atau None (maks)."""
    if speed_spec is None:
        return None
    if isinstance(speed_spec, (int, float)):
        if speed_spec <= 0:
            return None
        return float(speed_spec)

    text = speed_spec.strip().lower()
    if text in ("max", "maks", "maksimal", "0", "inf", "unlimited"):
        return None
    if text.endswith("x"):
        text = text[:-1].strip()
    value = float(text)
    if value <= 0:
        raise ValueError(f"Kecepatan replay harus > 0 atau 'max', dapat: {speed_spec!r}")
    return value


async def replay_recording(
    file_path: Path | str,
    host: str = "127.0.0.1",
    port: int = 20777,
    speed: str | float | int | None = "1x",
    loop: bool = False,
    max_loops: int | None = None,
    batch_yield: int = 16,
) -> int:
    """Putar ulang file .bin ke host:port UDP. Mengembalikan total paket terkirim."""
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File rekaman tidak ditemukan: {path}")

    multiplier = parse_speed(speed)
    sent_total = 0
    loops_done = 0

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        while True:
            prev_ts_ns: int | None = None
            batch_count = 0
            for pkt in iter_recorded_packets(path):
                if multiplier is not None and prev_ts_ns is not None:
                    delta_ns = pkt.timestamp_ns - prev_ts_ns
                    if delta_ns > 0:
                        await asyncio.sleep((delta_ns / 1_000_000_000.0) / multiplier)
                prev_ts_ns = pkt.timestamp_ns

                sock.sendto(pkt.data, (host, port))
                sent_total += 1
                batch_count += 1

                if multiplier is None and batch_count >= batch_yield:
                    batch_count = 0
                    await asyncio.sleep(0.0005)

            loops_done += 1
            if not loop:
                break
            if max_loops is not None and loops_done >= max_loops:
                break
    finally:
        sock.close()

    logger.info(
        "Replay selesai dari %s ke %s:%d (%d paket, speed=%s)",
        path,
        host,
        port,
        sent_total,
        speed,
    )
    return sent_total


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Putar ulang file rekaman UDP F1 25 (.bin).")
    parser.add_argument("file", type=Path, help="Path ke file rekaman .bin")
    parser.add_argument("--host", default="127.0.0.1", help="Host tujuan UDP (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=20777, help="Port tujuan UDP (default: 20777)")
    parser.add_argument(
        "--speed",
        default="1x",
        help="Kecepatan putar ulang: 1x, 4x, atau max (default: 1x)",
    )
    parser.add_argument("--loop", action="store_true", help="Ulangi terus sampai dihentikan")
    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    args = build_arg_parser().parse_args(argv)
    try:
        asyncio.run(
            replay_recording(
                file_path=args.file,
                host=args.host,
                port=args.port,
                speed=args.speed,
                loop=args.loop,
            )
        )
    except KeyboardInterrupt:
        logger.info("Replay dihentikan pengguna.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
