"""Parser dan packer Packet 11 — Session History Data (format 2025 & 2026: 1460 byte)."""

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

MAX_LAPS_IN_HISTORY: int = 100
MAX_TYRE_STINTS_HISTORY: int = 8

SESSION_HISTORY_META_FORMAT = "<7B"
SESSION_HISTORY_META_STRUCT = struct.Struct(SESSION_HISTORY_META_FORMAT)
SESSION_HISTORY_META_SIZE: int = 7

LAP_HISTORY_FORMAT = "<IHBHBHBB"
LAP_HISTORY_STRUCT = struct.Struct(LAP_HISTORY_FORMAT)
LAP_HISTORY_SIZE: int = 14

TYRE_STINT_HISTORY_FORMAT = "<3B"
TYRE_STINT_HISTORY_STRUCT = struct.Struct(TYRE_STINT_HISTORY_FORMAT)
TYRE_STINT_HISTORY_SIZE: int = 3

PACKET_SESSION_HISTORY_SIZE: int = 1460


@dataclass(slots=True, frozen=True)
class LapHistoryData:
    lap_time_ms: int
    sector1_time_ms_part: int
    sector1_time_minutes_part: int
    sector2_time_ms_part: int
    sector2_time_minutes_part: int
    sector3_time_ms_part: int
    sector3_time_minutes_part: int
    lap_valid_bit_flags: int

    @property
    def sector1_time_ms(self) -> int:
        return self.sector1_time_minutes_part * 60_000 + self.sector1_time_ms_part

    @property
    def sector2_time_ms(self) -> int:
        return self.sector2_time_minutes_part * 60_000 + self.sector2_time_ms_part

    @property
    def sector3_time_ms(self) -> int:
        return self.sector3_time_minutes_part * 60_000 + self.sector3_time_ms_part

    @property
    def is_valid(self) -> bool:
        return bool(self.lap_valid_bit_flags & 0x01)


@dataclass(slots=True, frozen=True)
class TyreStintHistoryData:
    end_lap: int
    tyre_actual_compound: int
    tyre_visual_compound: int


@dataclass(slots=True, frozen=True)
class PacketSessionHistoryData:
    header: PacketHeader
    car_idx: int
    num_laps: int
    num_tyre_stints: int
    best_lap_time_lap_num: int
    best_sector1_lap_num: int
    best_sector2_lap_num: int
    best_sector3_lap_num: int
    lap_history_data: tuple[LapHistoryData, ...]
    tyre_stints_history_data: tuple[TyreStintHistoryData, ...]


def parse_session_history_packet(data: bytes | memoryview) -> PacketSessionHistoryData:
    """Urai PacketSessionHistoryData (ID 11) untuk format 2025 atau 2026."""
    header = parse_header(data)
    if header.packet_id != PacketId.SESSION_HISTORY:
        raise ValueError(f"Bukan paket SessionHistory: packet_id={header.packet_id}")
    if header.packet_format not in SUPPORTED_FORMATS:
        raise ValueError(f"Format tidak didukung untuk SessionHistory: {header.packet_format}")
    if len(data) < PACKET_SESSION_HISTORY_SIZE:
        raise ValueError(
            f"Ukuran PacketSessionHistoryData tidak valid: "
            f"{len(data)} < {PACKET_SESSION_HISTORY_SIZE}"
        )

    offset = HEADER_SIZE
    (
        car_idx,
        num_laps,
        num_tyre_stints,
        best_lap_num,
        best_s1_num,
        best_s2_num,
        best_s3_num,
    ) = SESSION_HISTORY_META_STRUCT.unpack_from(data, offset)
    offset += SESSION_HISTORY_META_SIZE

    laps = tuple(
        LapHistoryData(*LAP_HISTORY_STRUCT.unpack_from(data, offset + i * LAP_HISTORY_SIZE))
        for i in range(MAX_LAPS_IN_HISTORY)
    )
    offset += MAX_LAPS_IN_HISTORY * LAP_HISTORY_SIZE

    stints = tuple(
        TyreStintHistoryData(
            *TYRE_STINT_HISTORY_STRUCT.unpack_from(data, offset + i * TYRE_STINT_HISTORY_SIZE)
        )
        for i in range(MAX_TYRE_STINTS_HISTORY)
    )

    return PacketSessionHistoryData(
        header=header,
        car_idx=car_idx,
        num_laps=num_laps,
        num_tyre_stints=num_tyre_stints,
        best_lap_time_lap_num=best_lap_num,
        best_sector1_lap_num=best_s1_num,
        best_sector2_lap_num=best_s2_num,
        best_sector3_lap_num=best_s3_num,
        lap_history_data=laps,
        tyre_stints_history_data=stints,
    )


def pack_session_history_packet(packet: PacketSessionHistoryData) -> bytes:
    """Kemas PacketSessionHistoryData menjadi bytes little-endian (1460 byte)."""
    if len(packet.lap_history_data) != MAX_LAPS_IN_HISTORY:
        raise ValueError(
            f"lap_history_data harus {MAX_LAPS_IN_HISTORY}, dapat {len(packet.lap_history_data)}"
        )
    if len(packet.tyre_stints_history_data) != MAX_TYRE_STINTS_HISTORY:
        raise ValueError(
            f"tyre_stints_history_data harus {MAX_TYRE_STINTS_HISTORY}, "
            f"dapat {len(packet.tyre_stints_history_data)}"
        )

    parts = [
        pack_header(packet.header),
        SESSION_HISTORY_META_STRUCT.pack(
            packet.car_idx,
            packet.num_laps,
            packet.num_tyre_stints,
            packet.best_lap_time_lap_num,
            packet.best_sector1_lap_num,
            packet.best_sector2_lap_num,
            packet.best_sector3_lap_num,
        ),
    ]
    for lap in packet.lap_history_data:
        parts.append(
            LAP_HISTORY_STRUCT.pack(
                lap.lap_time_ms,
                lap.sector1_time_ms_part,
                lap.sector1_time_minutes_part,
                lap.sector2_time_ms_part,
                lap.sector2_time_minutes_part,
                lap.sector3_time_ms_part,
                lap.sector3_time_minutes_part,
                lap.lap_valid_bit_flags,
            )
        )
    for stint in packet.tyre_stints_history_data:
        parts.append(
            TYRE_STINT_HISTORY_STRUCT.pack(
                stint.end_lap,
                stint.tyre_actual_compound,
                stint.tyre_visual_compound,
            )
        )
    return b"".join(parts)
