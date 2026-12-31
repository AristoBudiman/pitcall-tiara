"""Parser dan packer Packet 15 — Lap Positions Data (format 2025: 1131 byte, 2026: 1231 byte)."""

from __future__ import annotations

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

MAX_LAPS_IN_LAP_POSITIONS: int = 50

PACKET_LAP_POSITIONS_SIZE_2025: int = 1131
PACKET_LAP_POSITIONS_SIZE_2026: int = 1231


@dataclass(slots=True, frozen=True)
class PacketLapPositionsData:
    header: PacketHeader
    num_laps: int
    lap_start: int
    # Tuple of 50 rows, each row is a tuple of max_cars positions (0 = no record)
    position_for_vehicle_idx: tuple[tuple[int, ...], ...]


def parse_lap_positions_packet(data: bytes | memoryview) -> PacketLapPositionsData:
    """Urai PacketLapPositionsData (ID 15) untuk format 2025 atau 2026."""
    header = parse_header(data)
    if header.packet_id != PacketId.LAP_POSITIONS:
        raise ValueError(f"Bukan paket LapPositions: packet_id={header.packet_id}")

    if header.packet_format == 2025:
        expected = PACKET_LAP_POSITIONS_SIZE_2025
        max_cars = MAX_CARS_2025
    elif header.packet_format == 2026:
        expected = PACKET_LAP_POSITIONS_SIZE_2026
        max_cars = MAX_CARS_2026
    else:
        raise ValueError(f"Format tidak didukung untuk LapPositions: {header.packet_format}")

    if len(data) < expected:
        raise ValueError(
            f"Ukuran PacketLapPositionsData tidak valid: {len(data)} < {expected}"
        )

    num_laps = int(data[HEADER_SIZE])
    lap_start = int(data[HEADER_SIZE + 1])
    offset = HEADER_SIZE + 2
    rows = tuple(
        tuple(int(b) for b in data[offset + lap * max_cars : offset + (lap + 1) * max_cars])
        for lap in range(MAX_LAPS_IN_LAP_POSITIONS)
    )
    return PacketLapPositionsData(
        header=header,
        num_laps=num_laps,
        lap_start=lap_start,
        position_for_vehicle_idx=rows,
    )


def pack_lap_positions_packet(packet: PacketLapPositionsData) -> bytes:
    """Kemas PacketLapPositionsData menjadi bytes little-endian."""
    max_cars = max_cars_for_format(packet.header.packet_format)
    if len(packet.position_for_vehicle_idx) != MAX_LAPS_IN_LAP_POSITIONS:
        raise ValueError(
            f"Jumlah baris lap harus {MAX_LAPS_IN_LAP_POSITIONS}, "
            f"dapat {len(packet.position_for_vehicle_idx)}"
        )

    buf = bytearray()
    buf.extend(pack_header(packet.header))
    buf.append(packet.num_laps)
    buf.append(packet.lap_start)
    for row in packet.position_for_vehicle_idx:
        if len(row) != max_cars:
            raise ValueError(f"Setiap baris harus memiliki {max_cars} mobil, dapat {len(row)}")
        buf.extend(row)
    return bytes(buf)
