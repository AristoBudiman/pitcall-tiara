"""Parser dan packer Packet 6 — Car Telemetry Data (format 2025: 1352 byte, 2026: 1448 byte)."""

from __future__ import annotations

import struct
from dataclasses import dataclass

from app.parser.header import (
    HEADER_SIZE,
    MAX_CARS_2025,
    MAX_CARS_2026,
    PacketHeader,
    PacketId,
    pack_header,
    parse_header,
)

CAR_TELEMETRY_FORMAT_2025 = "<HfffBbHBBH4H4B4BH4f4B"
CAR_TELEMETRY_STRUCT_2025 = struct.Struct(CAR_TELEMETRY_FORMAT_2025)
CAR_TELEMETRY_SIZE_2025: int = 60

# Di format 2026 Season Pack, m_engineTemperature bertipe uint8 (bukan uint16)
CAR_TELEMETRY_FORMAT_2026 = "<HfffBbHBBH4H4B4BB4f4B"
CAR_TELEMETRY_STRUCT_2026 = struct.Struct(CAR_TELEMETRY_FORMAT_2026)
CAR_TELEMETRY_SIZE_2026: int = 59

CAR_TELEMETRY_TAIL_STRUCT = struct.Struct("<BBb")
PACKET_CAR_TELEMETRY_SIZE_2025: int = 1352
PACKET_CAR_TELEMETRY_SIZE_2026: int = 1448


@dataclass(slots=True, frozen=True)
class CarTelemetryData:
    speed: int
    throttle: float
    steer: float
    brake: float
    clutch: int
    gear: int
    engine_rpm: int
    drs: int
    rev_lights_percent: int
    rev_lights_bit_value: int
    brakes_temperature: tuple[int, int, int, int]
    tyres_surface_temperature: tuple[int, int, int, int]
    tyres_inner_temperature: tuple[int, int, int, int]
    engine_temperature: int
    tyres_pressure: tuple[float, float, float, float]
    surface_type: tuple[int, int, int, int]


@dataclass(slots=True, frozen=True)
class PacketCarTelemetryData:
    header: PacketHeader
    car_telemetry_data: tuple[CarTelemetryData, ...]
    mfd_panel_index: int
    mfd_panel_index_secondary_player: int
    suggested_gear: int


def _unpack_car_telemetry(vals: tuple[int | float, ...]) -> CarTelemetryData:
    return CarTelemetryData(
        speed=int(vals[0]),
        throttle=float(vals[1]),
        steer=float(vals[2]),
        brake=float(vals[3]),
        clutch=int(vals[4]),
        gear=int(vals[5]),
        engine_rpm=int(vals[6]),
        drs=int(vals[7]),
        rev_lights_percent=int(vals[8]),
        rev_lights_bit_value=int(vals[9]),
        brakes_temperature=(int(vals[10]), int(vals[11]), int(vals[12]), int(vals[13])),
        tyres_surface_temperature=(int(vals[14]), int(vals[15]), int(vals[16]), int(vals[17])),
        tyres_inner_temperature=(int(vals[18]), int(vals[19]), int(vals[20]), int(vals[21])),
        engine_temperature=int(vals[22]),
        tyres_pressure=(float(vals[23]), float(vals[24]), float(vals[25]), float(vals[26])),
        surface_type=(int(vals[27]), int(vals[28]), int(vals[29]), int(vals[30])),
    )


def parse_car_telemetry_packet(data: bytes | memoryview) -> PacketCarTelemetryData:
    """Urai PacketCarTelemetryData (ID 6) untuk format 2025 atau 2026."""
    header = parse_header(data)
    if header.packet_id != PacketId.CAR_TELEMETRY:
        raise ValueError(f"Bukan paket CarTelemetry: packet_id={header.packet_id}")

    if header.packet_format == 2025:
        expected = PACKET_CAR_TELEMETRY_SIZE_2025
        max_cars = MAX_CARS_2025
        st = CAR_TELEMETRY_STRUCT_2025
    elif header.packet_format == 2026:
        expected = PACKET_CAR_TELEMETRY_SIZE_2026
        max_cars = MAX_CARS_2026
        st = CAR_TELEMETRY_STRUCT_2026
    else:
        raise ValueError(f"Format tidak didukung untuk CarTelemetry: {header.packet_format}")

    if len(data) < expected:
        raise ValueError(f"Ukuran PacketCarTelemetryData tidak valid: {len(data)} < {expected}")

    offset = HEADER_SIZE
    cars = tuple(
        _unpack_car_telemetry(st.unpack_from(data, offset + i * st.size)) for i in range(max_cars)
    )
    offset += max_cars * st.size
    mfd_lead, mfd_sec, sug_gear = CAR_TELEMETRY_TAIL_STRUCT.unpack_from(data, offset)

    return PacketCarTelemetryData(
        header=header,
        car_telemetry_data=cars,
        mfd_panel_index=int(mfd_lead),
        mfd_panel_index_secondary_player=int(mfd_sec),
        suggested_gear=int(sug_gear),
    )


def pack_car_telemetry_packet(packet: PacketCarTelemetryData) -> bytes:
    """Kemas PacketCarTelemetryData menjadi bytes little-endian."""
    fmt = packet.header.packet_format
    if fmt == 2025:
        max_cars = MAX_CARS_2025
        st = CAR_TELEMETRY_STRUCT_2025
    elif fmt == 2026:
        max_cars = MAX_CARS_2026
        st = CAR_TELEMETRY_STRUCT_2026
    else:
        raise ValueError(f"Format tidak didukung: {fmt}")

    if len(packet.car_telemetry_data) != max_cars:
        raise ValueError(f"Jumlah mobil harus {max_cars}, dapat {len(packet.car_telemetry_data)}")

    parts = [pack_header(packet.header)]
    for c in packet.car_telemetry_data:
        parts.append(
            st.pack(
                c.speed,
                c.throttle,
                c.steer,
                c.brake,
                c.clutch,
                c.gear,
                c.engine_rpm,
                c.drs,
                c.rev_lights_percent,
                c.rev_lights_bit_value,
                *c.brakes_temperature,
                *c.tyres_surface_temperature,
                *c.tyres_inner_temperature,
                c.engine_temperature if fmt == 2025 else min(255, max(0, c.engine_temperature)),
                *c.tyres_pressure,
                *c.surface_type,
            )
        )
    parts.append(
        CAR_TELEMETRY_TAIL_STRUCT.pack(
            packet.mfd_panel_index,
            packet.mfd_panel_index_secondary_player,
            packet.suggested_gear,
        )
    )
    return b"".join(parts)
