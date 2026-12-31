"""Tes PacketHeader dan UdpReceiver (listener asyncio + penghitung laju paket)."""

from __future__ import annotations

import asyncio
import logging
import socket

import pytest

from app.parser.header import (
    HEADER_SIZE,
    HEADER_STRUCT,
    WHEEL_ORDER,
    PacketHeader,
    PacketId,
    pack_header,
    parse_header,
)
from app.udp.receiver import UdpReceiver


def test_header_struct_size_and_roundtrip() -> None:
    assert HEADER_STRUCT.size == HEADER_SIZE == 29
    assert WHEEL_ORDER == ("RL", "RR", "FL", "FR")

    hdr = PacketHeader(
        packet_format=2025,
        game_year=25,
        game_major_version=1,
        game_minor_version=4,
        packet_version=1,
        packet_id=PacketId.CAR_TELEMETRY,
        session_uid=0x1122334455667788,
        session_time=12.5,
        frame_identifier=300,
        overall_frame_identifier=350,
        player_car_index=0,
        secondary_player_car_index=255,
    )
    raw = pack_header(hdr)
    assert len(raw) == 29
    parsed = parse_header(raw)
    assert parsed == hdr


async def test_udp_receiver_listens_counts_and_ignores_unknown_format(
    caplog: pytest.LogCaptureFixture,
) -> None:
    received: list[PacketHeader] = []
    receiver = UdpReceiver(
        host="127.0.0.1",
        port=0,
        expected_format=2025,
        on_packet=lambda h, _d, _ts: received.append(h),
        stats_interval_s=0.05,
    )
    caplog.set_level(logging.INFO)
    await receiver.start()
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            for i in range(5):
                pkt = pack_header(
                    PacketHeader(
                        packet_format=2025,
                        game_year=25,
                        game_major_version=1,
                        game_minor_version=0,
                        packet_version=1,
                        packet_id=PacketId.MOTION,
                        session_uid=99,
                        session_time=float(i) * 0.05,
                        frame_identifier=i,
                        overall_frame_identifier=i,
                        player_car_index=0,
                    )
                )
                sock.sendto(pkt, ("127.0.0.1", receiver.bound_port))

            # Kirim 3 paket format tak dikenal (2023): harus dicatat sekali saja dan diabaikan
            for i in range(3):
                bad_pkt = pack_header(
                    PacketHeader(
                        packet_format=2023,
                        game_year=23,
                        game_major_version=1,
                        game_minor_version=0,
                        packet_version=1,
                        packet_id=PacketId.MOTION,
                        session_uid=99,
                        session_time=1.0,
                        frame_identifier=i,
                        overall_frame_identifier=i,
                        player_car_index=0,
                    )
                )
                sock.sendto(bad_pkt, ("127.0.0.1", receiver.bound_port))
        finally:
            sock.close()

        await asyncio.sleep(0.12)
        assert len(received) == 5
        assert receiver.counts_by_id[PacketId.MOTION] == 5
        assert receiver.ignored_format_packets == 3

        unknown_warnings = [
            rec for rec in caplog.records if "packetFormat tak dikenal (2023)" in rec.message
        ]
        assert len(unknown_warnings) == 1
        assert any("Laju paket UDP:" in rec.message for rec in caplog.records)
    finally:
        await receiver.stop()
