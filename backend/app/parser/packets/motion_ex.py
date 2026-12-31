"""Parser dan packer Packet 13 — Motion Ex Data (format 2025 & 2026: 273 byte)."""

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

# 61 float (244 byte): urutan 4 roda selalu RL, RR, FL, FR
MOTION_EX_BODY_FORMAT = "<61f"
MOTION_EX_BODY_STRUCT = struct.Struct(MOTION_EX_BODY_FORMAT)
MOTION_EX_BODY_SIZE: int = 244

PACKET_MOTION_EX_SIZE: int = 273


@dataclass(slots=True, frozen=True)
class PacketMotionExData:
    header: PacketHeader
    suspension_position: tuple[float, float, float, float]
    suspension_velocity: tuple[float, float, float, float]
    suspension_acceleration: tuple[float, float, float, float]
    wheel_speed: tuple[float, float, float, float]
    wheel_slip_ratio: tuple[float, float, float, float]
    wheel_slip_angle: tuple[float, float, float, float]
    wheel_lat_force: tuple[float, float, float, float]
    wheel_long_force: tuple[float, float, float, float]
    height_of_cog_above_ground: float
    local_velocity_x: float
    local_velocity_y: float
    local_velocity_z: float
    angular_velocity_x: float
    angular_velocity_y: float
    angular_velocity_z: float
    angular_acceleration_x: float
    angular_acceleration_y: float
    angular_acceleration_z: float
    front_wheels_angle: float
    wheel_vert_force: tuple[float, float, float, float]
    front_aero_height: float
    rear_aero_height: float
    front_roll_angle: float
    rear_roll_angle: float
    chassis_yaw: float
    chassis_pitch: float
    wheel_camber: tuple[float, float, float, float]
    wheel_camber_gain: tuple[float, float, float, float]


def _f4(v: tuple[float, ...], start: int) -> tuple[float, float, float, float]:
    return (v[start], v[start + 1], v[start + 2], v[start + 3])


def parse_motion_ex_packet(data: bytes | memoryview) -> PacketMotionExData:
    """Urai PacketMotionExData (ID 13) untuk format 2025 atau 2026."""
    header = parse_header(data)
    if header.packet_id != PacketId.MOTION_EX:
        raise ValueError(f"Bukan paket MotionEx: packet_id={header.packet_id}")
    if header.packet_format not in SUPPORTED_FORMATS:
        raise ValueError(f"Format tidak didukung untuk MotionEx: {header.packet_format}")
    if len(data) < PACKET_MOTION_EX_SIZE:
        raise ValueError(
            f"Ukuran PacketMotionExData tidak valid: {len(data)} < {PACKET_MOTION_EX_SIZE}"
        )

    v = MOTION_EX_BODY_STRUCT.unpack_from(data, HEADER_SIZE)
    return PacketMotionExData(
        header=header,
        suspension_position=_f4(v, 0),
        suspension_velocity=_f4(v, 4),
        suspension_acceleration=_f4(v, 8),
        wheel_speed=_f4(v, 12),
        wheel_slip_ratio=_f4(v, 16),
        wheel_slip_angle=_f4(v, 20),
        wheel_lat_force=_f4(v, 24),
        wheel_long_force=_f4(v, 28),
        height_of_cog_above_ground=v[32],
        local_velocity_x=v[33],
        local_velocity_y=v[34],
        local_velocity_z=v[35],
        angular_velocity_x=v[36],
        angular_velocity_y=v[37],
        angular_velocity_z=v[38],
        angular_acceleration_x=v[39],
        angular_acceleration_y=v[40],
        angular_acceleration_z=v[41],
        front_wheels_angle=v[42],
        wheel_vert_force=_f4(v, 43),
        front_aero_height=v[47],
        rear_aero_height=v[48],
        front_roll_angle=v[49],
        rear_roll_angle=v[50],
        chassis_yaw=v[51],
        chassis_pitch=v[52],
        wheel_camber=_f4(v, 53),
        wheel_camber_gain=_f4(v, 57),
    )


def pack_motion_ex_packet(packet: PacketMotionExData) -> bytes:
    """Kemas PacketMotionExData menjadi bytes little-endian (273 byte)."""
    body = MOTION_EX_BODY_STRUCT.pack(
        *packet.suspension_position,
        *packet.suspension_velocity,
        *packet.suspension_acceleration,
        *packet.wheel_speed,
        *packet.wheel_slip_ratio,
        *packet.wheel_slip_angle,
        *packet.wheel_lat_force,
        *packet.wheel_long_force,
        packet.height_of_cog_above_ground,
        packet.local_velocity_x,
        packet.local_velocity_y,
        packet.local_velocity_z,
        packet.angular_velocity_x,
        packet.angular_velocity_y,
        packet.angular_velocity_z,
        packet.angular_acceleration_x,
        packet.angular_acceleration_y,
        packet.angular_acceleration_z,
        packet.front_wheels_angle,
        *packet.wheel_vert_force,
        packet.front_aero_height,
        packet.rear_aero_height,
        packet.front_roll_angle,
        packet.rear_roll_angle,
        packet.chassis_yaw,
        packet.chassis_pitch,
        *packet.wheel_camber,
        *packet.wheel_camber_gain,
    )
    return pack_header(packet.header) + body
