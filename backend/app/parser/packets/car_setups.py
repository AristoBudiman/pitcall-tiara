"""Parser dan packer Packet 5 — Car Setups Data (format 2025: 1133 byte, 2026: 1233 byte)."""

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

CAR_SETUP_FORMAT = "<4B4f9B4fBf"
CAR_SETUP_STRUCT = struct.Struct(CAR_SETUP_FORMAT)
CAR_SETUP_SIZE: int = 50
NEXT_FRONT_WING_STRUCT = struct.Struct("<f")

PACKET_CAR_SETUP_SIZE_2025: int = 1133
PACKET_CAR_SETUP_SIZE_2026: int = 1233


@dataclass(slots=True, frozen=True)
class CarSetupData:
    front_wing: int
    rear_wing: int
    on_throttle: int
    off_throttle: int
    front_camber: float
    rear_camber: float
    front_toe: float
    rear_toe: float
    front_suspension: int
    rear_suspension: int
    front_anti_roll_bar: int
    rear_anti_roll_bar: int
    front_suspension_height: int
    rear_suspension_height: int
    brake_pressure: int
    brake_bias: int
    engine_braking: int
    rear_left_tyre_pressure: float
    rear_right_tyre_pressure: float
    front_left_tyre_pressure: float
    front_right_tyre_pressure: float
    ballast: int
    fuel_load: float


@dataclass(slots=True, frozen=True)
class PacketCarSetupData:
    header: PacketHeader
    car_setups: tuple[CarSetupData, ...]
    next_front_wing_value: float


def _unpack_car_setup(v: tuple[int | float, ...]) -> CarSetupData:
    return CarSetupData(
        front_wing=int(v[0]),
        rear_wing=int(v[1]),
        on_throttle=int(v[2]),
        off_throttle=int(v[3]),
        front_camber=float(v[4]),
        rear_camber=float(v[5]),
        front_toe=float(v[6]),
        rear_toe=float(v[7]),
        front_suspension=int(v[8]),
        rear_suspension=int(v[9]),
        front_anti_roll_bar=int(v[10]),
        rear_anti_roll_bar=int(v[11]),
        front_suspension_height=int(v[12]),
        rear_suspension_height=int(v[13]),
        brake_pressure=int(v[14]),
        brake_bias=int(v[15]),
        engine_braking=int(v[16]),
        rear_left_tyre_pressure=float(v[17]),
        rear_right_tyre_pressure=float(v[18]),
        front_left_tyre_pressure=float(v[19]),
        front_right_tyre_pressure=float(v[20]),
        ballast=int(v[21]),
        fuel_load=float(v[22]),
    )


def parse_car_setup_packet(data: bytes | memoryview) -> PacketCarSetupData:
    """Urai PacketCarSetupData (ID 5) untuk format 2025 atau 2026."""
    header = parse_header(data)
    if header.packet_id != PacketId.CAR_SETUPS:
        raise ValueError(f"Bukan paket CarSetups: packet_id={header.packet_id}")

    if header.packet_format == 2025:
        expected = PACKET_CAR_SETUP_SIZE_2025
        max_cars = MAX_CARS_2025
    elif header.packet_format == 2026:
        expected = PACKET_CAR_SETUP_SIZE_2026
        max_cars = MAX_CARS_2026
    else:
        raise ValueError(f"Format tidak didukung untuk CarSetups: {header.packet_format}")

    if len(data) < expected:
        raise ValueError(f"Ukuran PacketCarSetupData tidak valid: {len(data)} < {expected}")

    offset = HEADER_SIZE
    setups = tuple(
        _unpack_car_setup(CAR_SETUP_STRUCT.unpack_from(data, offset + i * CAR_SETUP_SIZE))
        for i in range(max_cars)
    )
    offset += max_cars * CAR_SETUP_SIZE
    (next_front_wing_value,) = NEXT_FRONT_WING_STRUCT.unpack_from(data, offset)
    return PacketCarSetupData(
        header=header,
        car_setups=setups,
        next_front_wing_value=float(next_front_wing_value),
    )


def pack_car_setup_packet(packet: PacketCarSetupData) -> bytes:
    """Kemas PacketCarSetupData menjadi bytes little-endian."""
    max_cars = max_cars_for_format(packet.header.packet_format)
    if len(packet.car_setups) != max_cars:
        raise ValueError(f"Jumlah mobil harus {max_cars}, dapat {len(packet.car_setups)}")

    parts = [pack_header(packet.header)]
    for s in packet.car_setups:
        parts.append(
            CAR_SETUP_STRUCT.pack(
                s.front_wing,
                s.rear_wing,
                s.on_throttle,
                s.off_throttle,
                s.front_camber,
                s.rear_camber,
                s.front_toe,
                s.rear_toe,
                s.front_suspension,
                s.rear_suspension,
                s.front_anti_roll_bar,
                s.rear_anti_roll_bar,
                s.front_suspension_height,
                s.rear_suspension_height,
                s.brake_pressure,
                s.brake_bias,
                s.engine_braking,
                s.rear_left_tyre_pressure,
                s.rear_right_tyre_pressure,
                s.front_left_tyre_pressure,
                s.front_right_tyre_pressure,
                s.ballast,
                s.fuel_load,
            )
        )
    parts.append(NEXT_FRONT_WING_STRUCT.pack(packet.next_front_wing_value))
    return b"".join(parts)
