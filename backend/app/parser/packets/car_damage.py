"""Parser dan packer Packet 10 — Car Damage Data (format 2025: 1041 byte, 2026: 1133 byte)."""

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

CAR_DAMAGE_FORMAT = "<4f4B4B4B18B"
CAR_DAMAGE_STRUCT = struct.Struct(CAR_DAMAGE_FORMAT)
CAR_DAMAGE_SIZE: int = 46

PACKET_CAR_DAMAGE_SIZE_2025: int = 1041
PACKET_CAR_DAMAGE_SIZE_2026: int = 1133


@dataclass(slots=True, frozen=True)
class CarDamageData:
    tyres_wear: tuple[float, float, float, float]
    tyres_damage: tuple[int, int, int, int]
    brakes_damage: tuple[int, int, int, int]
    tyre_blisters: tuple[int, int, int, int]
    front_left_wing_damage: int
    front_right_wing_damage: int
    rear_wing_damage: int
    floor_damage: int
    diffuser_damage: int
    sidepod_damage: int
    drs_fault: int
    ers_fault: int
    gear_box_damage: int
    engine_damage: int
    engine_mguh_wear: int
    engine_es_wear: int
    engine_ce_wear: int
    engine_ice_wear: int
    engine_mguk_wear: int
    engine_tc_wear: int
    engine_blown: int
    engine_seized: int


@dataclass(slots=True, frozen=True)
class PacketCarDamageData:
    header: PacketHeader
    car_damage_data: tuple[CarDamageData, ...]


def _unpack_car_damage(v: tuple[int | float, ...]) -> CarDamageData:
    return CarDamageData(
        tyres_wear=(float(v[0]), float(v[1]), float(v[2]), float(v[3])),
        tyres_damage=(int(v[4]), int(v[5]), int(v[6]), int(v[7])),
        brakes_damage=(int(v[8]), int(v[9]), int(v[10]), int(v[11])),
        tyre_blisters=(int(v[12]), int(v[13]), int(v[14]), int(v[15])),
        front_left_wing_damage=int(v[16]),
        front_right_wing_damage=int(v[17]),
        rear_wing_damage=int(v[18]),
        floor_damage=int(v[19]),
        diffuser_damage=int(v[20]),
        sidepod_damage=int(v[21]),
        drs_fault=int(v[22]),
        ers_fault=int(v[23]),
        gear_box_damage=int(v[24]),
        engine_damage=int(v[25]),
        engine_mguh_wear=int(v[26]),
        engine_es_wear=int(v[27]),
        engine_ce_wear=int(v[28]),
        engine_ice_wear=int(v[29]),
        engine_mguk_wear=int(v[30]),
        engine_tc_wear=int(v[31]),
        engine_blown=int(v[32]),
        engine_seized=int(v[33]),
    )


def parse_car_damage_packet(data: bytes | memoryview) -> PacketCarDamageData:
    """Urai PacketCarDamageData (ID 10) untuk format 2025 atau 2026."""
    header = parse_header(data)
    if header.packet_id != PacketId.CAR_DAMAGE:
        raise ValueError(f"Bukan paket CarDamage: packet_id={header.packet_id}")

    if header.packet_format == 2025:
        expected = PACKET_CAR_DAMAGE_SIZE_2025
        max_cars = MAX_CARS_2025
    elif header.packet_format == 2026:
        expected = PACKET_CAR_DAMAGE_SIZE_2026
        max_cars = MAX_CARS_2026
    else:
        raise ValueError(f"Format tidak didukung untuk CarDamage: {header.packet_format}")

    if len(data) < expected:
        raise ValueError(f"Ukuran PacketCarDamageData tidak valid: {len(data)} < {expected}")

    offset = HEADER_SIZE
    cars = tuple(
        _unpack_car_damage(CAR_DAMAGE_STRUCT.unpack_from(data, offset + i * CAR_DAMAGE_SIZE))
        for i in range(max_cars)
    )
    return PacketCarDamageData(header=header, car_damage_data=cars)


def pack_car_damage_packet(packet: PacketCarDamageData) -> bytes:
    """Kemas PacketCarDamageData menjadi bytes little-endian."""
    max_cars = max_cars_for_format(packet.header.packet_format)
    if len(packet.car_damage_data) != max_cars:
        raise ValueError(f"Jumlah mobil harus {max_cars}, dapat {len(packet.car_damage_data)}")

    parts = [pack_header(packet.header)]
    for c in packet.car_damage_data:
        parts.append(
            CAR_DAMAGE_STRUCT.pack(
                *c.tyres_wear,
                *c.tyres_damage,
                *c.brakes_damage,
                *c.tyre_blisters,
                c.front_left_wing_damage,
                c.front_right_wing_damage,
                c.rear_wing_damage,
                c.floor_damage,
                c.diffuser_damage,
                c.sidepod_damage,
                c.drs_fault,
                c.ers_fault,
                c.gear_box_damage,
                c.engine_damage,
                c.engine_mguh_wear,
                c.engine_es_wear,
                c.engine_ce_wear,
                c.engine_ice_wear,
                c.engine_mguk_wear,
                c.engine_tc_wear,
                c.engine_blown,
                c.engine_seized,
            )
        )
    return b"".join(parts)
