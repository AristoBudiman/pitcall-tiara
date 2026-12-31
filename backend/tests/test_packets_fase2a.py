"""Tes Fase 2A: ukuran struct, round-trip 8 paket inti (2025 & 2026), semua kode Event,
validasi rentang nilai (termasuk recordings/*.bin jika ada), dan urutan LapData."""

from __future__ import annotations

import logging
import random
from dataclasses import replace
from pathlib import Path

import pytest

from app.config import REPO_ROOT
from app.parser.dispatcher import PacketDispatcher, UnparsedPacket
from app.parser.header import (
    HEADER_SIZE,
    HEADER_STRUCT,
    MAX_CARS_2025,
    MAX_CARS_2026,
    PACKET_SIZES_2025,
    PACKET_SIZES_2026,
    PacketId,
)
from app.parser.packets import (
    ALL_EVENT_CODES,
    CAR_DAMAGE_SIZE,
    CAR_DAMAGE_STRUCT,
    CAR_MOTION_SIZE_2025,
    CAR_MOTION_SIZE_2026,
    CAR_MOTION_STRUCT_2025,
    CAR_MOTION_STRUCT_2026,
    CAR_STATUS_SIZE_2025,
    CAR_STATUS_SIZE_2026,
    CAR_STATUS_STRUCT_2025,
    CAR_STATUS_STRUCT_2026,
    CAR_TELEMETRY_SIZE_2025,
    CAR_TELEMETRY_SIZE_2026,
    CAR_TELEMETRY_STRUCT_2025,
    CAR_TELEMETRY_STRUCT_2026,
    LAP_DATA_SIZE,
    LAP_DATA_STRUCT,
    PACKET_CAR_DAMAGE_SIZE_2025,
    PACKET_CAR_DAMAGE_SIZE_2026,
    PACKET_CAR_STATUS_SIZE_2025,
    PACKET_CAR_STATUS_SIZE_2026,
    PACKET_CAR_TELEMETRY_SIZE_2025,
    PACKET_CAR_TELEMETRY_SIZE_2026,
    PACKET_EVENT_SIZE,
    PACKET_LAP_DATA_SIZE_2025,
    PACKET_LAP_DATA_SIZE_2026,
    PACKET_MOTION_SIZE_2025,
    PACKET_MOTION_SIZE_2026,
    PACKET_PARTICIPANTS_SIZE_2025,
    PACKET_PARTICIPANTS_SIZE_2026,
    PACKET_SESSION_SIZE_2025,
    PACKET_SESSION_SIZE_2026,
    PARTICIPANT_SIZE_2025,
    PARTICIPANT_SIZE_2026,
    PARTICIPANT_STRUCT_2025,
    PARTICIPANT_STRUCT_2026,
    LapDataSwapResolver,
    PacketCarTelemetryData,
    PacketLapData,
    calc_session_packet_size,
    parse_car_damage_packet,
    parse_car_status_packet,
    parse_car_telemetry_packet,
    parse_event_packet,
    parse_lap_data_packet,
    parse_motion_packet,
    parse_participants_packet,
    parse_session_packet,
)
from app.parser.packets.event import PACKET_EVENT_BODY_STRUCT
from app.parser.packets.lap_data import LAP_PACKET_TAIL_STRUCT
from app.parser.packets.car_telemetry import CAR_TELEMETRY_TAIL_STRUCT
from app.udp.recorder import iter_recorded_packets
from tools.synth import (
    build_car_damage_packet,
    build_car_status_packet,
    build_car_telemetry_packet,
    build_event_packet,
    build_lap_data_packet,
    build_motion_packet,
    build_participants_packet,
    build_session_packet,
    generate_header_stream,
    make_header_valid_packet,
)


def test_struct_sizes_match_official_spec_2025_and_2026() -> None:
    assert HEADER_STRUCT.size == HEADER_SIZE == 29

    # Motion (0)
    assert CAR_MOTION_STRUCT_2025.size == CAR_MOTION_SIZE_2025 == 60
    assert HEADER_SIZE + MAX_CARS_2025 * CAR_MOTION_STRUCT_2025.size == PACKET_MOTION_SIZE_2025 == PACKET_SIZES_2025[0] == 1349
    assert CAR_MOTION_STRUCT_2026.size == CAR_MOTION_SIZE_2026 == 54
    assert HEADER_SIZE + MAX_CARS_2026 * CAR_MOTION_STRUCT_2026.size == PACKET_MOTION_SIZE_2026 == PACKET_SIZES_2026[0] == 1325

    # Session (1)
    assert calc_session_packet_size(2025) == PACKET_SESSION_SIZE_2025 == PACKET_SIZES_2025[1] == 753
    assert calc_session_packet_size(2026) == PACKET_SESSION_SIZE_2026 == PACKET_SIZES_2026[1] == 926

    # Lap Data (2)
    assert LAP_DATA_STRUCT.size == LAP_DATA_SIZE == 57
    assert (
        HEADER_SIZE + MAX_CARS_2025 * LAP_DATA_STRUCT.size + LAP_PACKET_TAIL_STRUCT.size
        == PACKET_LAP_DATA_SIZE_2025
        == PACKET_SIZES_2025[2]
        == 1285
    )
    assert (
        HEADER_SIZE + MAX_CARS_2026 * LAP_DATA_STRUCT.size + LAP_PACKET_TAIL_STRUCT.size
        == PACKET_LAP_DATA_SIZE_2026
        == PACKET_SIZES_2026[2]
        == 1399
    )

    # Event (3)
    assert HEADER_SIZE + PACKET_EVENT_BODY_STRUCT.size == PACKET_EVENT_SIZE == PACKET_SIZES_2025[3] == PACKET_SIZES_2026[3] == 45

    # Participants (4)
    assert PARTICIPANT_STRUCT_2025.size == PARTICIPANT_SIZE_2025 == 57
    assert HEADER_SIZE + 1 + MAX_CARS_2025 * PARTICIPANT_STRUCT_2025.size == PACKET_PARTICIPANTS_SIZE_2025 == PACKET_SIZES_2025[4] == 1284
    assert PARTICIPANT_STRUCT_2026.size == PARTICIPANT_SIZE_2026 == 60
    assert HEADER_SIZE + 1 + MAX_CARS_2026 * PARTICIPANT_STRUCT_2026.size == PACKET_PARTICIPANTS_SIZE_2026 == PACKET_SIZES_2026[4] == 1470

    # Car Telemetry (6)
    assert CAR_TELEMETRY_STRUCT_2025.size == CAR_TELEMETRY_SIZE_2025 == 60
    assert (
        HEADER_SIZE + MAX_CARS_2025 * CAR_TELEMETRY_STRUCT_2025.size + CAR_TELEMETRY_TAIL_STRUCT.size
        == PACKET_CAR_TELEMETRY_SIZE_2025
        == PACKET_SIZES_2025[6]
        == 1352
    )
    assert CAR_TELEMETRY_STRUCT_2026.size == CAR_TELEMETRY_SIZE_2026 == 59
    assert (
        HEADER_SIZE + MAX_CARS_2026 * CAR_TELEMETRY_STRUCT_2026.size + CAR_TELEMETRY_TAIL_STRUCT.size
        == PACKET_CAR_TELEMETRY_SIZE_2026
        == PACKET_SIZES_2026[6]
        == 1448
    )

    # Car Status (7)
    assert CAR_STATUS_STRUCT_2025.size == CAR_STATUS_SIZE_2025 == 55
    assert HEADER_SIZE + MAX_CARS_2025 * CAR_STATUS_STRUCT_2025.size == PACKET_CAR_STATUS_SIZE_2025 == PACKET_SIZES_2025[7] == 1239
    assert CAR_STATUS_STRUCT_2026.size == CAR_STATUS_SIZE_2026 == 59
    assert HEADER_SIZE + MAX_CARS_2026 * CAR_STATUS_STRUCT_2026.size == PACKET_CAR_STATUS_SIZE_2026 == PACKET_SIZES_2026[7] == 1445

    # Car Damage (10)
    assert CAR_DAMAGE_STRUCT.size == CAR_DAMAGE_SIZE == 46
    assert HEADER_SIZE + MAX_CARS_2025 * CAR_DAMAGE_STRUCT.size == PACKET_CAR_DAMAGE_SIZE_2025 == PACKET_SIZES_2025[10] == 1041
    assert HEADER_SIZE + MAX_CARS_2026 * CAR_DAMAGE_STRUCT.size == PACKET_CAR_DAMAGE_SIZE_2026 == PACKET_SIZES_2026[10] == 1133


@pytest.mark.parametrize("fmt", [2025, 2026])
def test_roundtrip_all_8_core_packets(fmt: int) -> None:
    rng = random.Random(2025 + fmt)

    m_pkt, m_raw = build_motion_packet(rng, packet_format=fmt)
    assert len(m_raw) == (PACKET_SIZES_2025[0] if fmt == 2025 else PACKET_SIZES_2026[0])
    assert parse_motion_packet(m_raw) == m_pkt

    s_pkt, s_raw = build_session_packet(rng, packet_format=fmt)
    assert len(s_raw) == (PACKET_SIZES_2025[1] if fmt == 2025 else PACKET_SIZES_2026[1])
    assert parse_session_packet(s_raw) == s_pkt

    l_pkt, l_raw = build_lap_data_packet(rng, packet_format=fmt)
    assert len(l_raw) == (PACKET_SIZES_2025[2] if fmt == 2025 else PACKET_SIZES_2026[2])
    assert parse_lap_data_packet(l_raw, swap_status_grid="auto") == l_pkt

    p_pkt, p_raw = build_participants_packet(rng, packet_format=fmt)
    assert len(p_raw) == (PACKET_SIZES_2025[4] if fmt == 2025 else PACKET_SIZES_2026[4])
    assert parse_participants_packet(p_raw) == p_pkt

    ct_pkt, ct_raw = build_car_telemetry_packet(rng, packet_format=fmt)
    assert len(ct_raw) == (PACKET_SIZES_2025[6] if fmt == 2025 else PACKET_SIZES_2026[6])
    assert parse_car_telemetry_packet(ct_raw) == ct_pkt

    cs_pkt, cs_raw = build_car_status_packet(rng, packet_format=fmt)
    assert len(cs_raw) == (PACKET_SIZES_2025[7] if fmt == 2025 else PACKET_SIZES_2026[7])
    assert parse_car_status_packet(cs_raw) == cs_pkt

    cd_pkt, cd_raw = build_car_damage_packet(rng, packet_format=fmt)
    assert len(cd_raw) == (PACKET_SIZES_2025[10] if fmt == 2025 else PACKET_SIZES_2026[10])
    assert parse_car_damage_packet(cd_raw) == cd_pkt


@pytest.mark.parametrize("fmt", [2025, 2026])
@pytest.mark.parametrize("code", ALL_EVENT_CODES)
def test_roundtrip_all_21_event_codes(fmt: int, code: str) -> None:
    rng = random.Random(777)
    ev_pkt, ev_raw = build_event_packet(code, rng, packet_format=fmt)
    assert len(ev_raw) == PACKET_EVENT_SIZE == 45
    parsed = parse_event_packet(ev_raw)
    assert parsed == ev_pkt


@pytest.mark.parametrize("fmt", [2025, 2026])
def test_known_issues_lapdata_swap_auto_true_false_and_single_log(
    fmt: int,
    caplog: pytest.LogCaptureFixture,
) -> None:
    rng = random.Random(555)
    official_pkt, official_raw = build_lap_data_packet(
        rng, packet_format=fmt, swapped_wire_order=False
    )
    # Bangun paket dari objek yang persis sama tapi dengan byte gridPosition & driverStatus ditukar
    swapped_raw_from_same = build_lap_data_packet(
        random.Random(555), packet_format=fmt, swapped_wire_order=True
    )[1]

    caplog.set_level(logging.WARNING)
    resolver = LapDataSwapResolver(mode="auto")

    parsed_official = parse_lap_data_packet(official_raw, resolver=resolver)
    assert parsed_official.swapped_status_grid is False
    assert parsed_official.lap_data == official_pkt.lap_data

    # Kirim 3 paket tertukar dengan sessionUID yang sama -> hasil identik & log hanya 1x
    for _ in range(3):
        parsed_swapped = parse_lap_data_packet(swapped_raw_from_same, resolver=resolver)
        assert parsed_swapped.swapped_status_grid is True
        assert parsed_swapped.lap_data == official_pkt.lap_data

    swap_logs = [
        rec for rec in caplog.records if "m_gridPosition dan m_driverStatus tertukar" in rec.message
    ]
    assert len(swap_logs) == 1

    # Mode eksplisit true / false
    forced_true = parse_lap_data_packet(swapped_raw_from_same, swap_status_grid=True)
    assert forced_true.lap_data == official_pkt.lap_data
    forced_false = parse_lap_data_packet(official_raw, swap_status_grid=False)
    assert forced_false == replace(official_pkt, swapped_status_grid=False)


def _assert_packet_value_ranges(parsed: object, max_cars: int = 22) -> None:
    if isinstance(parsed, PacketCarTelemetryData):
        for car in parsed.car_telemetry_data:
            assert 0 <= car.speed <= 380
            assert -1 <= car.gear <= 8
            assert 0.0 <= car.throttle <= 1.0
            assert 0.0 <= car.brake <= 1.0
            assert -1.0 <= car.steer <= 1.0
    elif isinstance(parsed, PacketLapData):
        for car in parsed.lap_data:
            if car.result_status >= 2 and car.car_position != 0:
                assert 1 <= car.car_position <= max_cars


def test_value_ranges_on_synthetic_stream_and_unparsed_packet_safety() -> None:
    dispatcher = PacketDispatcher(expected_format=2025, lapdata_swap_status_grid="auto")
    stream = generate_header_stream(count=64, packet_format=2025, seed=99)
    for rec in stream:
        parsed = dispatcher.dispatch(rec.data)
        assert parsed is not None
        _assert_packet_value_ranges(parsed, max_cars=MAX_CARS_2025)

    # Paket dengan ID belum diparsing (mis. ID=99 atau ID baru 2026) tidak boleh crash: dihitung sebagai unparsed
    unparsed_raw = make_header_valid_packet(99, packet_format=2025, pad_to_spec_size=False)
    unparsed_res = dispatcher.dispatch(unparsed_raw)
    assert isinstance(unparsed_res, UnparsedPacket)
    assert dispatcher.unparsed_counts[99] == 1


def test_value_ranges_on_real_recordings_if_present() -> None:
    rec_dir = REPO_ROOT / "recordings"
    bin_files = sorted(rec_dir.glob("*.bin"))
    if not bin_files:
        pytest.skip("Folder recordings/ belum berisi rekaman .bin asli.")

    for bin_path in bin_files:
        dispatcher_2025 = PacketDispatcher(expected_format=2025, lapdata_swap_status_grid="auto")
        dispatcher_2026 = PacketDispatcher(expected_format=2026, lapdata_swap_status_grid="auto")
        for pkt in iter_recorded_packets(bin_path):
            if len(pkt.data) < HEADER_SIZE:
                continue
            fmt = int.from_bytes(pkt.data[0:2], "little")
            if fmt == 2025:
                parsed = dispatcher_2025.dispatch(pkt.data)
                if parsed is not None:
                    _assert_packet_value_ranges(parsed, max_cars=MAX_CARS_2025)
            elif fmt == 2026:
                parsed = dispatcher_2026.dispatch(pkt.data)
                if parsed is not None:
                    _assert_packet_value_ranges(parsed, max_cars=MAX_CARS_2026)
