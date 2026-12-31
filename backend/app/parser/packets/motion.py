"""Parser dan packer Packet 0 — Motion Data (format 2025: 1349 byte, 2026: 1325 byte)."""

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

CAR_MOTION_FORMAT_2025 = "<ffffffhhhhhhffffff"
CAR_MOTION_STRUCT_2025 = struct.Struct(CAR_MOTION_FORMAT_2025)
CAR_MOTION_SIZE_2025: int = 60

CAR_MOTION_FORMAT_2026 = "<ffffffhhhhhhhhhfff"
CAR_MOTION_STRUCT_2026 = struct.Struct(CAR_MOTION_FORMAT_2026)
CAR_MOTION_SIZE_2026: int = 54

PACKET_MOTION_SIZE_2025: int = 1349
PACKET_MOTION_SIZE_2026: int = 1325

GFORCE_QUANT_SCALE_2026: float = 1000.0


@dataclass(slots=True, frozen=True)
class CarMotionData:
    world_position_x: float
    world_position_y: float
    world_position_z: float
    world_velocity_x: float
    world_velocity_y: float
    world_velocity_z: float
    world_forward_dir_x: int
    world_forward_dir_y: int
    world_forward_dir_z: int
    world_right_dir_x: int
    world_right_dir_y: int
    world_right_dir_z: int
    g_force_lateral: float
    g_force_longitudinal: float
    g_force_vertical: float
    yaw: float
    pitch: float
    roll: float


@dataclass(slots=True, frozen=True)
class PacketMotionData:
    header: PacketHeader
    car_motion_data: tuple[CarMotionData, ...]


def parse_motion_packet(data: bytes | memoryview) -> PacketMotionData:
    """Urai PacketMotionData (ID 0) untuk format 2025 atau 2026."""
    header = parse_header(data)
    if header.packet_id != PacketId.MOTION:
        raise ValueError(f"Bukan paket Motion: packet_id={header.packet_id}")

    if header.packet_format == 2025:
        if len(data) < PACKET_MOTION_SIZE_2025:
            raise ValueError(
                f"Ukuran PacketMotionData 2025 tidak valid: {len(data)} < {PACKET_MOTION_SIZE_2025}"
            )
        cars: list[CarMotionData] = []
        offset = HEADER_SIZE
        for _ in range(MAX_CARS_2025):
            vals = CAR_MOTION_STRUCT_2025.unpack_from(data, offset)
            cars.append(CarMotionData(*vals))
            offset += CAR_MOTION_SIZE_2025
        return PacketMotionData(header=header, car_motion_data=tuple(cars))

    if header.packet_format == 2026:
        if len(data) < PACKET_MOTION_SIZE_2026:
            raise ValueError(
                f"Ukuran PacketMotionData 2026 tidak valid: {len(data)} < {PACKET_MOTION_SIZE_2026}"
            )
        cars = []
        offset = HEADER_SIZE
        for _ in range(MAX_CARS_2026):
            vals = CAR_MOTION_STRUCT_2026.unpack_from(data, offset)
            cars.append(
                CarMotionData(
                    world_position_x=vals[0],
                    world_position_y=vals[1],
                    world_position_z=vals[2],
                    world_velocity_x=vals[3],
                    world_velocity_y=vals[4],
                    world_velocity_z=vals[5],
                    world_forward_dir_x=vals[6],
                    world_forward_dir_y=vals[7],
                    world_forward_dir_z=vals[8],
                    world_right_dir_x=vals[9],
                    world_right_dir_y=vals[10],
                    world_right_dir_z=vals[11],
                    g_force_lateral=vals[12] / GFORCE_QUANT_SCALE_2026,
                    g_force_longitudinal=vals[13] / GFORCE_QUANT_SCALE_2026,
                    g_force_vertical=vals[14] / GFORCE_QUANT_SCALE_2026,
                    yaw=vals[15],
                    pitch=vals[16],
                    roll=vals[17],
                )
            )
            offset += CAR_MOTION_SIZE_2026
        return PacketMotionData(header=header, car_motion_data=tuple(cars))

    raise ValueError(f"Format tidak didukung untuk Motion: {header.packet_format}")


def pack_motion_packet(packet: PacketMotionData) -> bytes:
    """Kemas PacketMotionData menjadi bytes little-endian sesuai packet_format."""
    fmt = packet.header.packet_format
    parts = [pack_header(packet.header)]

    if fmt == 2025:
        if len(packet.car_motion_data) != MAX_CARS_2025:
            raise ValueError(f"Format 2025 membutuhkan {MAX_CARS_2025} mobil")
        for c in packet.car_motion_data:
            parts.append(
                CAR_MOTION_STRUCT_2025.pack(
                    c.world_position_x,
                    c.world_position_y,
                    c.world_position_z,
                    c.world_velocity_x,
                    c.world_velocity_y,
                    c.world_velocity_z,
                    c.world_forward_dir_x,
                    c.world_forward_dir_y,
                    c.world_forward_dir_z,
                    c.world_right_dir_x,
                    c.world_right_dir_y,
                    c.world_right_dir_z,
                    c.g_force_lateral,
                    c.g_force_longitudinal,
                    c.g_force_vertical,
                    c.yaw,
                    c.pitch,
                    c.roll,
                )
            )
        return b"".join(parts)

    if fmt == 2026:
        if len(packet.car_motion_data) != MAX_CARS_2026:
            raise ValueError(f"Format 2026 membutuhkan {MAX_CARS_2026} mobil")
        for c in packet.car_motion_data:
            parts.append(
                CAR_MOTION_STRUCT_2026.pack(
                    c.world_position_x,
                    c.world_position_y,
                    c.world_position_z,
                    c.world_velocity_x,
                    c.world_velocity_y,
                    c.world_velocity_z,
                    c.world_forward_dir_x,
                    c.world_forward_dir_y,
                    c.world_forward_dir_z,
                    c.world_right_dir_x,
                    c.world_right_dir_y,
                    c.world_right_dir_z,
                    max(-32768, min(32767, round(c.g_force_lateral * GFORCE_QUANT_SCALE_2026))),
                    max(
                        -32768,
                        min(32767, round(c.g_force_longitudinal * GFORCE_QUANT_SCALE_2026)),
                    ),
                    max(-32768, min(32767, round(c.g_force_vertical * GFORCE_QUANT_SCALE_2026))),
                    c.yaw,
                    c.pitch,
                    c.roll,
                )
            )
        return b"".join(parts)

    raise ValueError(f"Format tidak didukung: {fmt}")
