"""Parser dan packer Packet 8 — Final Classification Data (2025: 1042 byte, 2026: 1134 byte)."""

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

MAX_TYRE_STINTS: int = 8

FINAL_CLASSIFICATION_FORMAT = "<7BId3B8B8B8B"
FINAL_CLASSIFICATION_STRUCT = struct.Struct(FINAL_CLASSIFICATION_FORMAT)
FINAL_CLASSIFICATION_SIZE: int = 46

PACKET_FINAL_CLASSIFICATION_SIZE_2025: int = 1042
PACKET_FINAL_CLASSIFICATION_SIZE_2026: int = 1134


@dataclass(slots=True, frozen=True)
class FinalClassificationData:
    position: int
    num_laps: int
    grid_position: int
    points: int
    num_pit_stops: int
    result_status: int
    result_reason: int
    best_lap_time_ms: int
    total_race_time: float
    penalties_time: int
    num_penalties: int
    num_tyre_stints: int
    tyre_stints_actual: tuple[int, ...]
    tyre_stints_visual: tuple[int, ...]
    tyre_stints_end_laps: tuple[int, ...]


@dataclass(slots=True, frozen=True)
class PacketFinalClassificationData:
    header: PacketHeader
    num_cars: int
    classification_data: tuple[FinalClassificationData, ...]


def _unpack_final_classification(v: tuple[int | float, ...]) -> FinalClassificationData:
    return FinalClassificationData(
        position=int(v[0]),
        num_laps=int(v[1]),
        grid_position=int(v[2]),
        points=int(v[3]),
        num_pit_stops=int(v[4]),
        result_status=int(v[5]),
        result_reason=int(v[6]),
        best_lap_time_ms=int(v[7]),
        total_race_time=float(v[8]),
        penalties_time=int(v[9]),
        num_penalties=int(v[10]),
        num_tyre_stints=int(v[11]),
        tyre_stints_actual=tuple(int(x) for x in v[12:20]),
        tyre_stints_visual=tuple(int(x) for x in v[20:28]),
        tyre_stints_end_laps=tuple(int(x) for x in v[28:36]),
    )


def parse_final_classification_packet(data: bytes | memoryview) -> PacketFinalClassificationData:
    """Urai PacketFinalClassificationData (ID 8) untuk format 2025 atau 2026."""
    header = parse_header(data)
    if header.packet_id != PacketId.FINAL_CLASSIFICATION:
        raise ValueError(f"Bukan paket FinalClassification: packet_id={header.packet_id}")

    if header.packet_format == 2025:
        expected = PACKET_FINAL_CLASSIFICATION_SIZE_2025
        max_cars = MAX_CARS_2025
    elif header.packet_format == 2026:
        expected = PACKET_FINAL_CLASSIFICATION_SIZE_2026
        max_cars = MAX_CARS_2026
    else:
        raise ValueError(
            f"Format tidak didukung untuk FinalClassification: {header.packet_format}"
        )

    if len(data) < expected:
        raise ValueError(
            f"Ukuran PacketFinalClassificationData tidak valid: {len(data)} < {expected}"
        )

    num_cars = int(data[HEADER_SIZE])
    offset = HEADER_SIZE + 1
    items = tuple(
        _unpack_final_classification(
            FINAL_CLASSIFICATION_STRUCT.unpack_from(data, offset + i * FINAL_CLASSIFICATION_SIZE)
        )
        for i in range(max_cars)
    )
    return PacketFinalClassificationData(
        header=header,
        num_cars=num_cars,
        classification_data=items,
    )


def pack_final_classification_packet(packet: PacketFinalClassificationData) -> bytes:
    """Kemas PacketFinalClassificationData menjadi bytes little-endian."""
    max_cars = max_cars_for_format(packet.header.packet_format)
    if len(packet.classification_data) != max_cars:
        raise ValueError(
            f"Jumlah mobil harus {max_cars}, dapat {len(packet.classification_data)}"
        )

    parts = [pack_header(packet.header), bytes((packet.num_cars,))]
    for c in packet.classification_data:
        actual = (list(c.tyre_stints_actual) + [0] * MAX_TYRE_STINTS)[:MAX_TYRE_STINTS]
        visual = (list(c.tyre_stints_visual) + [0] * MAX_TYRE_STINTS)[:MAX_TYRE_STINTS]
        end_laps = (list(c.tyre_stints_end_laps) + [0] * MAX_TYRE_STINTS)[:MAX_TYRE_STINTS]
        parts.append(
            FINAL_CLASSIFICATION_STRUCT.pack(
                c.position,
                c.num_laps,
                c.grid_position,
                c.points,
                c.num_pit_stops,
                c.result_status,
                c.result_reason,
                c.best_lap_time_ms,
                c.total_race_time,
                c.penalties_time,
                c.num_penalties,
                c.num_tyre_stints,
                *actual,
                *visual,
                *end_laps,
            )
        )
    return b"".join(parts)
