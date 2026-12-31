"""Parser dan packer Packet 9 — Lobby Info Data (format 2025: 954 byte, 2026: 1062 byte)."""

from __future__ import annotations

import struct
from dataclasses import dataclass

from app.parser.header import (
    HEADER_SIZE,
    MAX_CARS_2025,
    MAX_CARS_2026,
    PacketHeader,
    PacketId,
    max_cars_for_format,
    pack_header,
    parse_header,
)

MAX_NAME_LEN: int = 32

# 2025: m_teamId = uint8; 2026: m_teamId = uint16
LOBBY_INFO_FORMAT_2025 = "<4B32s3BHB"
LOBBY_INFO_STRUCT_2025 = struct.Struct(LOBBY_INFO_FORMAT_2025)
LOBBY_INFO_SIZE_2025: int = 42

LOBBY_INFO_FORMAT_2026 = "<BHBB32s3BHB"
LOBBY_INFO_STRUCT_2026 = struct.Struct(LOBBY_INFO_FORMAT_2026)
LOBBY_INFO_SIZE_2026: int = 43

PACKET_LOBBY_INFO_SIZE_2025: int = 954
PACKET_LOBBY_INFO_SIZE_2026: int = 1062


@dataclass(slots=True, frozen=True)
class LobbyInfoData:
    ai_controlled: int
    team_id: int
    nationality: int
    platform: int
    name: str
    car_number: int
    your_telemetry: int
    show_online_names: int
    tech_level: int
    ready_status: int


@dataclass(slots=True, frozen=True)
class PacketLobbyInfoData:
    header: PacketHeader
    num_players: int
    lobby_players: tuple[LobbyInfoData, ...]


def _decode_name(raw: bytes) -> str:
    return raw.split(b"\x00", 1)[0].decode("utf-8", errors="replace")


def _encode_name(name: str) -> bytes:
    encoded = name.encode("utf-8")[:MAX_NAME_LEN]
    return encoded.ljust(MAX_NAME_LEN, b"\x00")


def _unpack_lobby_info(v: tuple[int | bytes, ...]) -> LobbyInfoData:
    return LobbyInfoData(
        ai_controlled=int(v[0]),
        team_id=int(v[1]),
        nationality=int(v[2]),
        platform=int(v[3]),
        name=_decode_name(v[4]),  # type: ignore[arg-type]
        car_number=int(v[5]),
        your_telemetry=int(v[6]),
        show_online_names=int(v[7]),
        tech_level=int(v[8]),
        ready_status=int(v[9]),
    )


def parse_lobby_info_packet(data: bytes | memoryview) -> PacketLobbyInfoData:
    """Urai PacketLobbyInfoData (ID 9) untuk format 2025 atau 2026."""
    header = parse_header(data)
    if header.packet_id != PacketId.LOBBY_INFO:
        raise ValueError(f"Bukan paket LobbyInfo: packet_id={header.packet_id}")

    if header.packet_format == 2025:
        expected = PACKET_LOBBY_INFO_SIZE_2025
        max_cars = MAX_CARS_2025
        item_struct = LOBBY_INFO_STRUCT_2025
        item_size = LOBBY_INFO_SIZE_2025
    elif header.packet_format == 2026:
        expected = PACKET_LOBBY_INFO_SIZE_2026
        max_cars = MAX_CARS_2026
        item_struct = LOBBY_INFO_STRUCT_2026
        item_size = LOBBY_INFO_SIZE_2026
    else:
        raise ValueError(f"Format tidak didukung untuk LobbyInfo: {header.packet_format}")

    if len(data) < expected:
        raise ValueError(f"Ukuran PacketLobbyInfoData tidak valid: {len(data)} < {expected}")

    num_players = int(data[HEADER_SIZE])
    offset = HEADER_SIZE + 1
    players = tuple(
        _unpack_lobby_info(item_struct.unpack_from(data, offset + i * item_size))
        for i in range(max_cars)
    )
    return PacketLobbyInfoData(header=header, num_players=num_players, lobby_players=players)


def pack_lobby_info_packet(packet: PacketLobbyInfoData) -> bytes:
    """Kemas PacketLobbyInfoData menjadi bytes little-endian."""
    max_cars = max_cars_for_format(packet.header.packet_format)
    if len(packet.lobby_players) != max_cars:
        raise ValueError(f"Jumlah pemain harus {max_cars}, dapat {len(packet.lobby_players)}")

    item_struct = (
        LOBBY_INFO_STRUCT_2025
        if packet.header.packet_format == 2025
        else LOBBY_INFO_STRUCT_2026
    )
    parts = [pack_header(packet.header), bytes((packet.num_players,))]
    for p in packet.lobby_players:
        parts.append(
            item_struct.pack(
                p.ai_controlled,
                p.team_id,
                p.nationality,
                p.platform,
                _encode_name(p.name),
                p.car_number,
                p.your_telemetry,
                p.show_online_names,
                p.tech_level,
                p.ready_status,
            )
        )
    return b"".join(parts)
