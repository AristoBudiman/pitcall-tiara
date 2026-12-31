"""Tes UdpForwarder dan PacketRecorder."""

from __future__ import annotations

import asyncio
from pathlib import Path

from app.udp.forwarder import UdpForwarder, parse_target
from app.udp.recorder import (
    RECORD_FRAME_HEADER_SIZE,
    RECORD_FRAME_STRUCT,
    PacketRecorder,
    iter_recorded_packets,
)


async def test_udp_forwarder_enabled_and_disabled() -> None:
    received: list[bytes] = []

    class _SinkProtocol(asyncio.DatagramProtocol):
        def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
            received.append(data)

    loop = asyncio.get_running_loop()
    transport, _ = await loop.create_datagram_endpoint(
        _SinkProtocol, local_addr=("127.0.0.1", 0)
    )
    sink_port = transport.get_extra_info("sockname")[1]

    fwd = UdpForwarder(targets=[f"127.0.0.1:{sink_port}"], enabled=False)
    try:
        assert parse_target(f"127.0.0.1:{sink_port}") == ("127.0.0.1", sink_port)
        assert fwd.forward(b"disabled_pkt") == 0
        await asyncio.sleep(0.03)
        assert received == []

        fwd.enabled = True
        assert fwd.forward(b"hello_aimotor") == 1
        await asyncio.sleep(0.05)
        assert received == [b"hello_aimotor"]
        assert fwd.forwarded_packets == 1
    finally:
        fwd.close()
        transport.close()


def test_packet_recorder_binary_format_and_readback(tmp_path: Path) -> None:
    assert RECORD_FRAME_STRUCT.size == RECORD_FRAME_HEADER_SIZE == 10

    with PacketRecorder(folder=tmp_path, enabled=True) as rec:
        rec.write_packet(b"\x01\x02\x03", timestamp_ns=1_000_000_000, session_uid=0xABCD)
        rec.write_packet(b"\x04\x05\x06\x07", timestamp_ns=1_016_666_667, session_uid=0xABCD)
        out_path = rec.current_path

    assert out_path is not None and out_path.exists()
    assert "000000000000abcd.bin" in out_path.name
    assert out_path.stat().st_size == (10 + 3) + (10 + 4)

    items = list(iter_recorded_packets(out_path))
    assert len(items) == 2
    assert items[0].timestamp_ns == 1_000_000_000
    assert items[0].data == b"\x01\x02\x03"
    assert items[1].timestamp_ns == 1_016_666_667
    assert items[1].data == b"\x04\x05\x06\x07"


def test_recorder_flushes_each_frame_and_iter_ignores_truncated_tail(tmp_path: Path, caplog) -> None:
    """Reproduksi Bug 2: recorder flush tiap frame & iter_recorded_packets abaikan frame terakhir terpotong."""
    rec = PacketRecorder(folder=tmp_path, enabled=True)
    try:
        rec.write_packet(b"frame_1", timestamp_ns=100, session_uid=0x1234)
        out_path = rec.current_path
        assert out_path is not None
        # Harus langsung ter-flush ke disk sebelum close()
        live_items = list(iter_recorded_packets(out_path))
        assert len(live_items) == 1
        assert live_items[0].data == b"frame_1"
    finally:
        rec.close()

    # Kasus A: header 10 byte lengkap, payload terpotong (0 byte dari 1239 byte)
    trunc_payload = tmp_path / "trunc_payload.bin"
    raw = (
        RECORD_FRAME_STRUCT.pack(100, 4)
        + b"ABCD"
        + RECORD_FRAME_STRUCT.pack(200, 1239)
    )
    trunc_payload.write_bytes(raw)
    with caplog.at_level("WARNING"):
        items = list(iter_recorded_packets(trunc_payload))
    assert len(items) == 1
    assert items[0].data == b"ABCD"
    assert any("terpotong" in r.message.lower() for r in caplog.records)

    # Kasus B: header terakhir terpotong (< 10 byte)
    caplog.clear()
    trunc_hdr = tmp_path / "trunc_hdr.bin"
    trunc_hdr.write_bytes(RECORD_FRAME_STRUCT.pack(100, 3) + b"XYZ" + b"\x01\x02\x03")
    with caplog.at_level("WARNING"):
        items_b = list(iter_recorded_packets(trunc_hdr))
    assert len(items_b) == 1
    assert items_b[0].data == b"XYZ"
    assert any("terpotong" in r.message.lower() for r in caplog.records)

