"""Parser dan packer Packet 14 — Time Trial Data (format 2025: 101 byte, 2026: 104 byte)."""

from __future__ import annotations

import struct
from dataclasses import dataclass

from app.parser.header import (
    HEADER_SIZE,
    PacketHeader,
    PacketId,
    pack_header,
    parse_header,
)

# 2025: m_teamId = uint8 (24 byte/set); 2026: m_teamId = uint16 (25 byte/set)
TIME_TRIAL_DATASET_FORMAT_2025 = "<2B4I6B"
TIME_TRIAL_DATASET_STRUCT_2025 = struct.Struct(TIME_TRIAL_DATASET_FORMAT_2025)
TIME_TRIAL_DATASET_SIZE_2025: int = 24

TIME_TRIAL_DATASET_FORMAT_2026 = "<BH4I6B"
TIME_TRIAL_DATASET_STRUCT_2026 = struct.Struct(TIME_TRIAL_DATASET_FORMAT_2026)
TIME_TRIAL_DATASET_SIZE_2026: int = 25

PACKET_TIME_TRIAL_SIZE_2025: int = 101
PACKET_TIME_TRIAL_SIZE_2026: int = 104


@dataclass(slots=True, frozen=True)
class TimeTrialDataSet:
    car_idx: int
    team_id: int
    lap_time_ms: int
    sector1_time_ms: int
    sector2_time_ms: int
    sector3_time_ms: int
    traction_control: int
    gearbox_assist: int
    anti_lock_brakes: int
    equal_car_performance: int
    custom_setup: int
    valid: int


@dataclass(slots=True, frozen=True)
class PacketTimeTrialData:
    header: PacketHeader
    player_session_best_data_set: TimeTrialDataSet
    personal_best_data_set: TimeTrialDataSet
    rival_data_set: TimeTrialDataSet


def parse_time_trial_packet(data: bytes | memoryview) -> PacketTimeTrialData:
    """Urai PacketTimeTrialData (ID 14) untuk format 2025 atau 2026."""
    header = parse_header(data)
    if header.packet_id != PacketId.TIME_TRIAL:
        raise ValueError(f"Bukan paket TimeTrial: packet_id={header.packet_id}")

    if header.packet_format == 2025:
        expected = PACKET_TIME_TRIAL_SIZE_2025
        ds_struct = TIME_TRIAL_DATASET_STRUCT_2025
        ds_size = TIME_TRIAL_DATASET_SIZE_2025
    elif header.packet_format == 2026:
        expected = PACKET_TIME_TRIAL_SIZE_2026
        ds_struct = TIME_TRIAL_DATASET_STRUCT_2026
        ds_size = TIME_TRIAL_DATASET_SIZE_2026
    else:
        raise ValueError(f"Format tidak didukung untuk TimeTrial: {header.packet_format}")

    if len(data) < expected:
        raise ValueError(f"Ukuran PacketTimeTrialData tidak valid: {len(data)} < {expected}")

    offset = HEADER_SIZE
    player_best = TimeTrialDataSet(*ds_struct.unpack_from(data, offset))
    personal_best = TimeTrialDataSet(*ds_struct.unpack_from(data, offset + ds_size))
    rival = TimeTrialDataSet(*ds_struct.unpack_from(data, offset + 2 * ds_size))
    return PacketTimeTrialData(
        header=header,
        player_session_best_data_set=player_best,
        personal_best_data_set=personal_best,
        rival_data_set=rival,
    )


def pack_time_trial_packet(packet: PacketTimeTrialData) -> bytes:
    """Kemas PacketTimeTrialData menjadi bytes little-endian."""
    ds_struct = (
        TIME_TRIAL_DATASET_STRUCT_2025
        if packet.header.packet_format == 2025
        else TIME_TRIAL_DATASET_STRUCT_2026
    )

    def _pack_ds(ds: TimeTrialDataSet) -> bytes:
        return ds_struct.pack(
            ds.car_idx,
            ds.team_id,
            ds.lap_time_ms,
            ds.sector1_time_ms,
            ds.sector2_time_ms,
            ds.sector3_time_ms,
            ds.traction_control,
            ds.gearbox_assist,
            ds.anti_lock_brakes,
            ds.equal_car_performance,
            ds.custom_setup,
            ds.valid,
        )

    return (
        pack_header(packet.header)
        + _pack_ds(packet.player_session_best_data_set)
        + _pack_ds(packet.personal_best_data_set)
        + _pack_ds(packet.rival_data_set)
    )
