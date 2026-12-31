"""Tes end-to-end Fase 1: synth -> replay -> receiver + recorder + forwarder."""

from __future__ import annotations

import asyncio
from pathlib import Path

from app.config import AppConfig, ForwarderConfig, RecorderConfig, UdpConfig
from app.udp.forwarder import UdpForwarder
from app.udp.receiver import UdpReceiver
from app.udp.recorder import (
    PacketRecorder,
    iter_recorded_packets,
    write_recorded_packets,
)
from tools.replay import parse_speed, replay_recording
from tools.run_receiver import run_receiver_service
from tools.synth import generate_header_stream


def test_parse_speed_variants() -> None:
    assert parse_speed("1x") == 1.0
    assert parse_speed("4x") == 4.0
    assert parse_speed("max") is None
    assert parse_speed(0) is None
    assert parse_speed(2.5) == 2.5


async def test_synth_to_replay_to_receiver_and_identical_rerecording(tmp_path: Path) -> None:
    src_packets = generate_header_stream(count=80, packet_format=2025, seed=101)
    src_bin = tmp_path / "source.bin"
    assert write_recorded_packets(src_bin, src_packets) == 80

    # Siapkan sink untuk forwarder agar ikut teruji
    forwarded_payloads: list[bytes] = []

    class _ForwardSink(asyncio.DatagramProtocol):
        def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
            forwarded_payloads.append(data)

    loop = asyncio.get_running_loop()
    sink_transport, _ = await loop.create_datagram_endpoint(
        _ForwardSink, local_addr=("127.0.0.1", 0)
    )
    sink_port = sink_transport.get_extra_info("sockname")[1]

    rec_dir = tmp_path / "captured"
    recorder = PacketRecorder(folder=rec_dir, enabled=True)
    forwarder = UdpForwarder(targets=[f"127.0.0.1:{sink_port}"], enabled=True)
    receiver = UdpReceiver(
        host="127.0.0.1",
        port=0,
        expected_format=2025,
        forwarder=forwarder,
        recorder=recorder,
        stats_interval_s=0.0,
    )

    await receiver.start()
    try:
        sent = await replay_recording(
            src_bin,
            host="127.0.0.1",
            port=receiver.bound_port,
            speed="max",
        )
        await asyncio.sleep(0.08)
    finally:
        await receiver.stop()
        recorder.close()
        forwarder.close()
        sink_transport.close()

    assert sent == 80
    assert sum(receiver.counts_by_id.values()) == 80
    assert len(forwarded_payloads) == 80

    captured_path = recorder.current_path
    assert captured_path is not None and captured_path.exists()

    re_read = list(iter_recorded_packets(captured_path))
    assert len(re_read) == len(src_packets) == 80
    assert [pkt.data for pkt in re_read] == [pkt.data for pkt in src_packets]


async def test_replay_4x_and_loop_and_run_receiver_service(tmp_path: Path) -> None:
    # 5 paket @ 100 Hz -> ~40 ms asli, @ 4x -> ~10 ms per loop
    src_packets = generate_header_stream(count=5, packet_format=2025, hz=100.0)
    src_bin = tmp_path / "short.bin"
    write_recorded_packets(src_bin, src_packets)

    receiver = UdpReceiver(host="127.0.0.1", port=0, expected_format=2025, stats_interval_s=0.0)
    await receiver.start()
    try:
        sent = await replay_recording(
            src_bin,
            host="127.0.0.1",
            port=receiver.bound_port,
            speed="4x",
            loop=True,
            max_loops=2,
        )
        await asyncio.sleep(0.05)
        assert sent == 10
        assert sum(receiver.counts_by_id.values()) == 10
    finally:
        await receiver.stop()

    cfg = AppConfig(
        udp=UdpConfig(listen_host="127.0.0.1", listen_port=0, format=2025),
        forwarder=ForwarderConfig(enabled=False, targets=[]),
        recorder=RecorderConfig(enabled=True, folder=str(tmp_path / "svc_rec")),
        root_dir=tmp_path,
    )
    svc_receiver = await run_receiver_service(cfg, duration_s=0.05)
    assert svc_receiver.total_datagrams == 0
