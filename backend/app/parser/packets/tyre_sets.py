"""Parser dan packer Packet 12 — Tyre Sets Data (format 2025 & 2026: 231 byte)."""

from __future__ import annotations

import struct
from dataclasses import dataclass

from app.parser.header import (
    HEADER_SIZE,
    SUPPORTED_FORMATS,
    PacketHeader,
    PacketId,
    pack_header,
    parse_header,
)

MAX_TYRE_SETS: int = 20  # 13 dry + 7 wet

TYRE_SET_FORMAT = "<7BhB"
TYRE_SET_STRUCT = struct.Struct(TYRE_SET_FORMAT)
TYRE_SET_SIZE: int = 10

PACKET_TYRE_SETS_SIZE: int = 231


@dataclass(slots=True, frozen=True)
class TyreSetData:
    actual_tyre_compound: int
    visual_tyre_compound: int
    wear: int
    available: int
    recommended_session: int
    life_span: int
    usable_life: int
    lap_delta_time: int
    fitted: int


@dataclass(slots=True, frozen=True)
class PacketTyreSetsData:
    header: PacketHeader
    car_idx: int
    tyre_set_data: tuple[TyreSetData, ...]
    fitted_idx: int


def parse_tyre_sets_packet(data: bytes | memoryview) -> PacketTyreSetsData:
    """Urai PacketTyreSetsData (ID 12) untuk format 2025 atau 2026."""
    header = parse_header(data)
    if header.packet_id != PacketId.TYRE_SETS:
        raise ValueError(f"Bukan paket TyreSets: packet_id={header.packet_id}")
    if header.packet_format not in SUPPORTED_FORMATS:
        raise ValueError(f"Format tidak didukung untuk TyreSets: {header.packet_format}")
    if len(data) < PACKET_TYRE_SETS_SIZE:
        raise ValueError(
            f"Ukuran PacketTyreSetsData tidak valid: {len(data)} < {PACKET_TYRE_SETS_SIZE}"
        )

    car_idx = int(data[HEADER_SIZE])
    offset = HEADER_SIZE + 1
    sets = tuple(
        TyreSetData(*TYRE_SET_STRUCT.unpack_from(data, offset + i * TYRE_SET_SIZE))
        for i in range(MAX_TYRE_SETS)
    )
    offset += MAX_TYRE_SETS * TYRE_SET_SIZE
    fitted_idx = int(data[offset])
    return PacketTyreSetsData(
        header=header,
        car_idx=car_idx,
        tyre_set_data=sets,
        fitted_idx=fitted_idx,
    )


def pack_tyre_sets_packet(packet: PacketTyreSetsData) -> bytes:
    """Kemas PacketTyreSetsData menjadi bytes little-endian (231 byte)."""
    if len(packet.tyre_set_data) != MAX_TYRE_SETS:
        raise ValueError(
            f"tyre_set_data harus {MAX_TYRE_SETS}, dapat {len(packet.tyre_set_data)}"
        )

    parts = [pack_header(packet.header), bytes((packet.car_idx,))]
    for ts in packet.tyre_set_data:
        parts.append(
            TYRE_SET_STRUCT.pack(
                ts.actual_tyre_compound,
                ts.visual_tyre_compound,
                ts.wear,
                ts.available,
                ts.recommended_session,
                ts.life_span,
                ts.usable_life,
                ts.lap_delta_time,
                ts.fitted,
            )
        )
    parts.append(bytes((packet.fitted_idx,)))
    return b"".join(parts)
