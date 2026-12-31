"""Parser dan packer Packet 4 — Participants Data (format 2025: 1284 byte, 2026: 1470 byte)."""

from __future__ import annotations

import struct
from dataclasses import dataclass

from app.parser.header import (
    HEADER_SIZE,
    MAX_CARS_2025,
    MAX_CARS_2026,
    MAX_PARTICIPANT_NAME_LEN,
    PacketHeader,
    PacketId,
    pack_header,
    parse_header,
)

PARTICIPANT_FORMAT_2025 = "<BBBBBBB32sBBHBB12B"
PARTICIPANT_STRUCT_2025 = struct.Struct(PARTICIPANT_FORMAT_2025)
PARTICIPANT_SIZE_2025: int = 57

PARTICIPANT_FORMAT_2026 = "<BHHHBBB32sBBHBB12B"
PARTICIPANT_STRUCT_2026 = struct.Struct(PARTICIPANT_FORMAT_2026)
PARTICIPANT_SIZE_2026: int = 60

PACKET_PARTICIPANTS_SIZE_2025: int = 1284
PACKET_PARTICIPANTS_SIZE_2026: int = 1470


@dataclass(slots=True, frozen=True)
class LiveryColour:
    red: int
    green: int
    blue: int


@dataclass(slots=True, frozen=True)
class ParticipantData:
    ai_controlled: int
    driver_id: int
    network_id: int
    team_id: int
    my_team: int
    race_number: int
    nationality: int
    name: str
    your_telemetry: int
    show_online_names: int
    tech_level: int
    platform: int
    num_colours: int
    livery_colours: tuple[LiveryColour, LiveryColour, LiveryColour, LiveryColour]


@dataclass(slots=True, frozen=True)
class PacketParticipantsData:
    header: PacketHeader
    num_active_cars: int
    participants: tuple[ParticipantData, ...]


def _unpack_participant(vals: tuple[int | bytes, ...]) -> ParticipantData:
    raw_name = vals[7]
    assert isinstance(raw_name, bytes)
    name = raw_name.split(b"\x00", 1)[0].decode("utf-8", errors="replace")
    colours = (
        LiveryColour(int(vals[13]), int(vals[14]), int(vals[15])),
        LiveryColour(int(vals[16]), int(vals[17]), int(vals[18])),
        LiveryColour(int(vals[19]), int(vals[20]), int(vals[21])),
        LiveryColour(int(vals[22]), int(vals[23]), int(vals[24])),
    )
    return ParticipantData(
        ai_controlled=int(vals[0]),
        driver_id=int(vals[1]),
        network_id=int(vals[2]),
        team_id=int(vals[3]),
        my_team=int(vals[4]),
        race_number=int(vals[5]),
        nationality=int(vals[6]),
        name=name,
        your_telemetry=int(vals[8]),
        show_online_names=int(vals[9]),
        tech_level=int(vals[10]),
        platform=int(vals[11]),
        num_colours=int(vals[12]),
        livery_colours=colours,
    )


def parse_participants_packet(data: bytes | memoryview) -> PacketParticipantsData:
    """Urai PacketParticipantsData (ID 4) untuk format 2025 atau 2026."""
    header = parse_header(data)
    if header.packet_id != PacketId.PARTICIPANTS:
        raise ValueError(f"Bukan paket Participants: packet_id={header.packet_id}")

    if header.packet_format == 2025:
        expected = PACKET_PARTICIPANTS_SIZE_2025
        max_cars = MAX_CARS_2025
        st = PARTICIPANT_STRUCT_2025
    elif header.packet_format == 2026:
        expected = PACKET_PARTICIPANTS_SIZE_2026
        max_cars = MAX_CARS_2026
        st = PARTICIPANT_STRUCT_2026
    else:
        raise ValueError(f"Format tidak didukung untuk Participants: {header.packet_format}")

    if len(data) < expected:
        raise ValueError(f"Ukuran PacketParticipantsData tidak valid: {len(data)} < {expected}")

    num_active = int(data[HEADER_SIZE])
    offset = HEADER_SIZE + 1
    participants = tuple(
        _unpack_participant(st.unpack_from(data, offset + i * st.size)) for i in range(max_cars)
    )
    return PacketParticipantsData(
        header=header,
        num_active_cars=num_active,
        participants=participants,
    )


def pack_participants_packet(packet: PacketParticipantsData) -> bytes:
    """Kemas PacketParticipantsData menjadi bytes little-endian."""
    fmt = packet.header.packet_format
    if fmt == 2025:
        max_cars = MAX_CARS_2025
        st = PARTICIPANT_STRUCT_2025
    elif fmt == 2026:
        max_cars = MAX_CARS_2026
        st = PARTICIPANT_STRUCT_2026
    else:
        raise ValueError(f"Format tidak didukung: {fmt}")

    if len(packet.participants) != max_cars:
        raise ValueError(f"Jumlah participants harus {max_cars}, dapat {len(packet.participants)}")

    parts = [pack_header(packet.header), bytes([packet.num_active_cars])]
    for p in packet.participants:
        encoded_name = p.name.encode("utf-8")[: MAX_PARTICIPANT_NAME_LEN - 1]
        padded_name = encoded_name.ljust(MAX_PARTICIPANT_NAME_LEN, b"\x00")
        rgb_flat: list[int] = []
        for c in p.livery_colours:
            rgb_flat.extend((c.red, c.green, c.blue))
        parts.append(
            st.pack(
                p.ai_controlled,
                p.driver_id,
                p.network_id,
                p.team_id,
                p.my_team,
                p.race_number,
                p.nationality,
                padded_name,
                p.your_telemetry,
                p.show_online_names,
                p.tech_level,
                p.platform,
                p.num_colours,
                *rgb_flat,
            )
        )
    return b"".join(parts)
