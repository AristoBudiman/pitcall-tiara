"""Menjalankan UDP receiver + forwarder + recorder dalam satu perintah."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import AppConfig, load_config  # noqa: E402
from app.parser.dispatcher import PacketDispatcher  # noqa: E402
from app.udp.forwarder import UdpForwarder  # noqa: E402
from app.udp.receiver import UdpReceiver  # noqa: E402
from app.udp.recorder import PacketRecorder  # noqa: E402

logger = logging.getLogger(__name__)


async def run_receiver_service(
    config: AppConfig,
    duration_s: float | None = None,
) -> UdpReceiver:
    """Jalankan pipeline UDP (receiver + forwarder + recorder + dispatcher) hingga dihentikan."""
    forwarder = UdpForwarder(
        targets=config.forwarder.targets,
        enabled=config.forwarder.enabled,
    )
    recorder = PacketRecorder(
        folder=config.recordings_dir(),
        enabled=config.recorder.enabled,
    )
    dispatcher = PacketDispatcher(
        expected_format=config.udp.format,
        lapdata_swap_status_grid=config.udp.lapdata_swap_status_grid,
    )
    receiver = UdpReceiver(
        host=config.udp.listen_host,
        port=config.udp.listen_port,
        expected_format=config.udp.format,
        forwarder=forwarder,
        recorder=recorder,
        on_packet=lambda _hdr, raw, _ts: dispatcher.dispatch(raw),
        stats_interval_s=5.0,
    )

    await receiver.start()
    try:
        if duration_s is not None:
            await asyncio.sleep(duration_s)
        else:
            stop_event = asyncio.Event()
            await stop_event.wait()
    finally:
        await receiver.stop()
        recorder.close()
        forwarder.close()

    return receiver


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Jalankan F1 25 UDP receiver + forwarder + recorder."
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path ke config.toml (opsional)",
    )
    parser.add_argument(
        "--duration",
        type=float,
        default=None,
        help="Berhenti otomatis setelah N detik (untuk pengujian)",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    args = build_arg_parser().parse_args(argv)
    cfg = load_config(config_path=args.config)
    try:
        asyncio.run(run_receiver_service(cfg, duration_s=args.duration))
    except KeyboardInterrupt:
        logger.info("Layanan UDP receiver dihentikan pengguna.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
