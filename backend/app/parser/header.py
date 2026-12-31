"""Parser PacketHeader (29 byte) dan konstanta umum spesifikasi UDP F1 25 / 2026."""

from __future__ import annotations

import struct
from dataclasses import dataclass
from enum import IntEnum

SUPPORTED_FORMATS: tuple[int, ...] = (2025, 2026)

MAX_CARS_2025: int = 22
MAX_CARS_2026: int = 24
MAX_PARTICIPANT_NAME_LEN: int = 32
MAX_TYRE_STINTS: int = 8
MAX_NUM_TYRE_SETS: int = 20

# Urutan roda resmi sesuai spesifikasi & FAQ: Rear Left, Rear Right, Front Left, Front Right
WHEEL_ORDER: tuple[str, str, str, str] = ("RL", "RR", "FL", "FR")
WHEEL_RL: int = 0
WHEEL_RR: int = 1
WHEEL_FL: int = 2
WHEEL_FR: int = 3


class PacketId(IntEnum):
    MOTION = 0
    SESSION = 1
    LAP_DATA = 2
    EVENT = 3
    PARTICIPANTS = 4
    CAR_SETUPS = 5
    CAR_TELEMETRY = 6
    CAR_STATUS = 7
    FINAL_CLASSIFICATION = 8
    LOBBY_INFO = 9
    CAR_DAMAGE = 10
    SESSION_HISTORY = 11
    TYRE_SETS = 12
    MOTION_EX = 13
    TIME_TRIAL = 14
    LAP_POSITIONS = 15
    CAR_TELEMETRY_2 = 16  # Khusus format 2026 Season Pack


PACKET_NAMES: dict[int, str] = {
    0: "Motion",
    1: "Session",
    2: "Lap Data",
    3: "Event",
    4: "Participants",
    5: "Car Setups",
    6: "Car Telemetry",
    7: "Car Status",
    8: "Final Classification",
    9: "Lobby Info",
    10: "Car Damage",
    11: "Session History",
    12: "Tyre Sets",
    13: "Motion Ex",
    14: "Time Trial",
    15: "Lap Positions",
    16: "Car Telemetry 2",
}

PACKET_SIZES_2025: dict[int, int] = {
    0: 1349,
    1: 753,
    2: 1285,
    3: 45,
    4: 1284,
    5: 1133,
    6: 1352,
    7: 1239,
    8: 1042,
    9: 954,
    10: 1041,
    11: 1460,
    12: 231,
    13: 273,
    14: 101,
    15: 1131,
}

PACKET_SIZES_2026: dict[int, int] = {
    0: 1325,
    1: 926,
    2: 1399,
    3: 45,
    4: 1470,
    5: 1233,
    6: 1448,
    7: 1445,
    8: 1134,
    9: 1062,
    10: 1133,
    11: 1460,
    12: 231,
    13: 273,
    14: 104,
    15: 1231,
    16: 269,
}

HEADER_FORMAT = "<HBBBBBQfIIBB"
HEADER_STRUCT = struct.Struct(HEADER_FORMAT)
HEADER_SIZE: int = 29


def max_cars_for_format(packet_format: int) -> int:
    if packet_format == 2025:
        return MAX_CARS_2025
    if packet_format == 2026:
        return MAX_CARS_2026
    raise ValueError(f"Unsupported packet_format: {packet_format}")


def expected_packet_size(packet_format: int, packet_id: int) -> int | None:
    if packet_format == 2025:
        return PACKET_SIZES_2025.get(packet_id)
    if packet_format == 2026:
        return PACKET_SIZES_2026.get(packet_id)
    return None


@dataclass(slots=True, frozen=True)
class PacketHeader:
    packet_format: int
    game_year: int
    game_major_version: int
    game_minor_version: int
    packet_version: int
    packet_id: int
    session_uid: int
    session_time: float
    frame_identifier: int
    overall_frame_identifier: int
    player_car_index: int
    secondary_player_car_index: int = 255


def parse_header(data: bytes | memoryview) -> PacketHeader:
    """urai 29 byte pertama paket UDP menjadi PacketHeader."""
    if len(data) < HEADER_SIZE:
        raise ValueError(f"Paket terlalu pendek untuk header: {len(data)} < {HEADER_SIZE} byte")
    vals = HEADER_STRUCT.unpack_from(data, 0)
    return PacketHeader(*vals)


def pack_header(header: PacketHeader) -> bytes:
    """Kemas PacketHeader menjadi 29 byte little-endian."""
    return HEADER_STRUCT.pack(
        header.packet_format,
        header.game_year,
        header.game_major_version,
        header.game_minor_version,
        header.packet_version,
        header.packet_id,
        header.session_uid,
        header.session_time,
        header.frame_identifier,
        header.overall_frame_identifier,
        header.player_car_index,
        header.secondary_player_car_index,
    )
