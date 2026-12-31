"""Tes Fase 2B: ukuran struct & round-trip synth->parse 8 paket sisanya (2025 & 2026)."""

from __future__ import annotations

import random

import pytest

from app.parser.dispatcher import PacketDispatcher
from app.parser.header import HEADER_SIZE, PacketId, expected_packet_size
from app.parser.packets import (
    CAR_SETUP_SIZE,
    CAR_SETUP_STRUCT,
    FINAL_CLASSIFICATION_SIZE,
    FINAL_CLASSIFICATION_STRUCT,
    LAP_HISTORY_SIZE,
    LAP_HISTORY_STRUCT,
    LOBBY_INFO_SIZE_2025,
    LOBBY_INFO_SIZE_2026,
    LOBBY_INFO_STRUCT_2025,
    LOBBY_INFO_STRUCT_2026,
    MAX_LAPS_IN_HISTORY,
    MAX_LAPS_IN_LAP_POSITIONS,
    MAX_TYRE_SETS,
    MAX_TYRE_STINTS_HISTORY,
    MOTION_EX_BODY_SIZE,
    MOTION_EX_BODY_STRUCT,
    PACKET_CAR_SETUP_SIZE_2025,
    PACKET_CAR_SETUP_SIZE_2026,
    PACKET_FINAL_CLASSIFICATION_SIZE_2025,
    PACKET_FINAL_CLASSIFICATION_SIZE_2026,
    PACKET_LAP_POSITIONS_SIZE_2025,
    PACKET_LAP_POSITIONS_SIZE_2026,
    PACKET_LOBBY_INFO_SIZE_2025,
    PACKET_LOBBY_INFO_SIZE_2026,
    PACKET_MOTION_EX_SIZE,
    PACKET_SESSION_HISTORY_SIZE,
    PACKET_TIME_TRIAL_SIZE_2025,
    PACKET_TIME_TRIAL_SIZE_2026,
    PACKET_TYRE_SETS_SIZE,
    SESSION_HISTORY_META_SIZE,
    SESSION_HISTORY_META_STRUCT,
    TIME_TRIAL_DATASET_SIZE_2025,
    TIME_TRIAL_DATASET_SIZE_2026,
    TIME_TRIAL_DATASET_STRUCT_2025,
    TIME_TRIAL_DATASET_STRUCT_2026,
    TYRE_SET_SIZE,
    TYRE_SET_STRUCT,
    TYRE_STINT_HISTORY_SIZE,
    TYRE_STINT_HISTORY_STRUCT,
    PacketCarSetupData,
    PacketFinalClassificationData,
    PacketLapPositionsData,
    PacketLobbyInfoData,
    PacketMotionExData,
    PacketSessionHistoryData,
    PacketTimeTrialData,
    PacketTyreSetsData,
    parse_car_setup_packet,
    parse_final_classification_packet,
    parse_lap_positions_packet,
    parse_lobby_info_packet,
    parse_motion_ex_packet,
    parse_session_history_packet,
    parse_time_trial_packet,
    parse_tyre_sets_packet,
)
from tools.synth import (
    build_car_setup_packet,
    build_final_classification_packet,
    build_lap_positions_packet,
    build_lobby_info_packet,
    build_motion_ex_packet,
    build_session_history_packet,
    build_time_trial_packet,
    build_tyre_sets_packet,
)


def test_fase2b_struct_sizes_match_spec() -> None:
    """Pastikan struct.calcsize setiap struct Fase 2B cocok persis dengan spesifikasi resmi."""
    # Packet 5 — Car Setups
    assert CAR_SETUP_STRUCT.size == CAR_SETUP_SIZE == 50
    assert HEADER_SIZE + 22 * CAR_SETUP_SIZE + 4 == PACKET_CAR_SETUP_SIZE_2025 == 1133
    assert HEADER_SIZE + 24 * CAR_SETUP_SIZE + 4 == PACKET_CAR_SETUP_SIZE_2026 == 1233

    # Packet 8 — Final Classification
    assert FINAL_CLASSIFICATION_STRUCT.size == FINAL_CLASSIFICATION_SIZE == 46
    assert (
        HEADER_SIZE + 1 + 22 * FINAL_CLASSIFICATION_SIZE
        == PACKET_FINAL_CLASSIFICATION_SIZE_2025
        == 1042
    )
    assert (
        HEADER_SIZE + 1 + 24 * FINAL_CLASSIFICATION_SIZE
        == PACKET_FINAL_CLASSIFICATION_SIZE_2026
        == 1134
    )

    # Packet 9 — Lobby Info
    assert LOBBY_INFO_STRUCT_2025.size == LOBBY_INFO_SIZE_2025 == 42
    assert LOBBY_INFO_STRUCT_2026.size == LOBBY_INFO_SIZE_2026 == 43
    assert HEADER_SIZE + 1 + 22 * LOBBY_INFO_SIZE_2025 == PACKET_LOBBY_INFO_SIZE_2025 == 954
    assert HEADER_SIZE + 1 + 24 * LOBBY_INFO_SIZE_2026 == PACKET_LOBBY_INFO_SIZE_2026 == 1062

    # Packet 11 — Session History
    assert SESSION_HISTORY_META_STRUCT.size == SESSION_HISTORY_META_SIZE == 7
    assert LAP_HISTORY_STRUCT.size == LAP_HISTORY_SIZE == 14
    assert TYRE_STINT_HISTORY_STRUCT.size == TYRE_STINT_HISTORY_SIZE == 3
    assert (
        HEADER_SIZE
        + SESSION_HISTORY_META_SIZE
        + MAX_LAPS_IN_HISTORY * LAP_HISTORY_SIZE
        + MAX_TYRE_STINTS_HISTORY * TYRE_STINT_HISTORY_SIZE
        == PACKET_SESSION_HISTORY_SIZE
        == 1460
    )

    # Packet 12 — Tyre Sets
    assert TYRE_SET_STRUCT.size == TYRE_SET_SIZE == 10
    assert HEADER_SIZE + 1 + MAX_TYRE_SETS * TYRE_SET_SIZE + 1 == PACKET_TYRE_SETS_SIZE == 231

    # Packet 13 — Motion Ex
    assert MOTION_EX_BODY_STRUCT.size == MOTION_EX_BODY_SIZE == 244
    assert HEADER_SIZE + MOTION_EX_BODY_SIZE == PACKET_MOTION_EX_SIZE == 273

    # Packet 14 — Time Trial
    assert TIME_TRIAL_DATASET_STRUCT_2025.size == TIME_TRIAL_DATASET_SIZE_2025 == 24
    assert TIME_TRIAL_DATASET_STRUCT_2026.size == TIME_TRIAL_DATASET_SIZE_2026 == 25
    assert HEADER_SIZE + 3 * TIME_TRIAL_DATASET_SIZE_2025 == PACKET_TIME_TRIAL_SIZE_2025 == 101
    assert HEADER_SIZE + 3 * TIME_TRIAL_DATASET_SIZE_2026 == PACKET_TIME_TRIAL_SIZE_2026 == 104

    # Packet 15 — Lap Positions
    assert (
        HEADER_SIZE + 2 + MAX_LAPS_IN_LAP_POSITIONS * 22 == PACKET_LAP_POSITIONS_SIZE_2025 == 1131
    )
    assert (
        HEADER_SIZE + 2 + MAX_LAPS_IN_LAP_POSITIONS * 24 == PACKET_LAP_POSITIONS_SIZE_2026 == 1231
    )


@pytest.mark.parametrize("fmt", [2025, 2026])
def test_fase2b_roundtrip_all_8_packets(fmt: int) -> None:
    """Round-trip synth -> bytes -> parse & dispatcher untuk seluruh 8 paket Fase 2B."""
    rng = random.Random(2025 + fmt)
    dispatcher = PacketDispatcher(expected_format=fmt)

    cases = [
        (PacketId.CAR_SETUPS, build_car_setup_packet, parse_car_setup_packet, PacketCarSetupData),
        (
            PacketId.FINAL_CLASSIFICATION,
            build_final_classification_packet,
            parse_final_classification_packet,
            PacketFinalClassificationData,
        ),
        (PacketId.LOBBY_INFO, build_lobby_info_packet, parse_lobby_info_packet, PacketLobbyInfoData),
        (
            PacketId.SESSION_HISTORY,
            build_session_history_packet,
            parse_session_history_packet,
            PacketSessionHistoryData,
        ),
        (PacketId.TYRE_SETS, build_tyre_sets_packet, parse_tyre_sets_packet, PacketTyreSetsData),
        (PacketId.MOTION_EX, build_motion_ex_packet, parse_motion_ex_packet, PacketMotionExData),
        (PacketId.TIME_TRIAL, build_time_trial_packet, parse_time_trial_packet, PacketTimeTrialData),
        (
            PacketId.LAP_POSITIONS,
            build_lap_positions_packet,
            parse_lap_positions_packet,
            PacketLapPositionsData,
        ),
    ]

    for pid, builder, parser, expected_cls in cases:
        pkt, raw = builder(rng, packet_format=fmt)
        assert len(raw) == expected_packet_size(fmt, int(pid))
        parsed = parser(raw)
        assert isinstance(parsed, expected_cls)
        assert parsed == pkt

        dispatched = dispatcher.dispatch(raw)
        assert dispatched == pkt

    assert sum(dispatcher.parsed_counts.values()) == 8
    assert sum(dispatcher.error_counts.values()) == 0
    assert sum(dispatcher.unparsed_counts.values()) == 0


def test_fase2b_live_state_and_ws_snapshot() -> None:
    """Pastikan 8 paket Fase 2B masuk ke LiveState dan terserialisasi di build_live_snapshot."""
    from app.api.ws import build_live_snapshot
    from app.state.live_state import LiveState

    rng = random.Random(2025)
    state = LiveState(packet_format=2025)
    for builder in (
        build_car_setup_packet,
        build_final_classification_packet,
        build_lobby_info_packet,
        build_session_history_packet,
        build_tyre_sets_packet,
        build_motion_ex_packet,
        build_time_trial_packet,
        build_lap_positions_packet,
    ):
        pkt, _ = builder(rng, packet_format=2025)
        state.update(pkt)

    snap = build_live_snapshot(state)
    assert snap["player"]["setup"] is not None
    assert snap["player"]["setup"]["brake_pressure"] == 100
    assert snap["player"]["motion_ex"] is not None
    assert len(snap["player"]["motion_ex"]["wheel_slip_ratio"]) == 4
    assert snap["player"]["tyre_sets"] is not None
    assert len(snap["player"]["tyre_sets"]["sets"]) > 0
    assert len(snap["player"]["stints"]) == 2
    assert len(snap["final_classification"]) == 20
    assert snap["final_classification"][0]["position"] == 1
    assert snap["lap_positions"] is not None
    assert snap["lap_positions"]["num_laps"] == 5
    assert snap["time_trial"] is not None
    assert snap["time_trial"]["personal_best"]["lap_time_ms"] == 87_920
    assert len(snap["lobby"]) == 12


def test_coach_motion_ex_lockup_and_wheelspin(tmp_path) -> None:
    """Pelatih mendeteksi lock-up (roda depan) & wheelspin (roda belakang) dari Motion Ex."""
    from app.coach.corners import CornerDefinition
    from app.coach.cues import CoachEngine, build_cue_text
    from app.coach.metrics import CornerMetrics
    from app.config import CoachConfig
    from app.state.live_state import LiveState
    from app.store.db import TelemetryStore
    from tools.synth import build_car_telemetry_packet, build_lap_data_packet, make_header

    store = TelemetryStore(tmp_path / "coach_mex.db")
    coach = CoachEngine(store, config=CoachConfig(lockup_slip_threshold=0.28, wheelspin_slip_threshold=0.25))
    coach.corners = [
        CornerDefinition(corner_number=1, name="T1", brake_start_m=500.0, apex_m=600.0, throttle_on_m=650.0, exit_end_m=750.0),
        CornerDefinition(corner_number=2, name="T2", brake_start_m=1200.0, apex_m=1300.0, throttle_on_m=1360.0, exit_end_m=1460.0),
    ]
    state = LiveState(packet_format=2025)

    # Frame 1: Pengereman keras di T1 (550 m) dengan lock-up roda depan kiri (FL index 2 = -0.42)
    lap_pkt, _ = build_lap_data_packet(header=make_header(PacketId.LAP_DATA, frame_identifier=10))
    lap_list = list(lap_pkt.lap_data)
    from dataclasses import replace
    lap_list[0] = replace(lap_list[0], current_lap_num=2, lap_distance=550.0, pit_status=0)
    state.update(replace(lap_pkt, lap_data=tuple(lap_list)))

    tel_pkt, _ = build_car_telemetry_packet(header=make_header(PacketId.CAR_TELEMETRY, frame_identifier=10))
    tel_list = list(tel_pkt.car_telemetry_data)
    tel_list[0] = replace(tel_list[0], speed=180, brake=0.9, throttle=0.0)
    state.update(replace(tel_pkt, car_telemetry_data=tuple(tel_list)))

    mex_lockup, _ = build_motion_ex_packet(
        header=make_header(PacketId.MOTION_EX, frame_identifier=10, overall_frame_identifier=10),
        wheel_slip_ratio=(0.0, 0.0, -0.42, -0.10),  # RL, RR, FL, FR
    )
    state.update(mex_lockup)
    coach.on_telemetry_tick(state)
    assert coach.lockup_count == 1
    assert 1 in coach._lap_lockup_corners
    assert coach.last_traction_event is not None
    assert coach.last_traction_event["type"] == "lockup"

    # Frame 2: Exit T2 (1380 m) dengan wheelspin roda belakang kanan (RR index 1 = +0.36)
    lap_list[0] = replace(lap_list[0], current_lap_num=2, lap_distance=1380.0, pit_status=0)
    state.update(replace(lap_pkt, header=make_header(PacketId.LAP_DATA, frame_identifier=11), lap_data=tuple(lap_list)))
    tel_list[0] = replace(tel_list[0], speed=120, brake=0.0, throttle=0.95)
    state.update(replace(tel_pkt, header=make_header(PacketId.CAR_TELEMETRY, frame_identifier=11), car_telemetry_data=tuple(tel_list)))

    mex_spin, _ = build_motion_ex_packet(
        header=make_header(PacketId.MOTION_EX, frame_identifier=11, overall_frame_identifier=11),
        wheel_slip_ratio=(0.12, 0.36, 0.0, 0.0),
    )
    state.update(mex_spin)
    coach.on_telemetry_tick(state)
    assert coach.wheelspin_count == 1
    assert 2 in coach._lap_wheelspin_corners
    assert coach.last_traction_event["type"] == "wheelspin"

    # Pastikan teks aba-aba singkat & mencerminkan lock-up / wheelspin
    dummy_m = CornerMetrics(
        corner_number=1, name="T1", brake_start_m=500.0, ref_brake_start_m=500.0,
        brake_delta_m=0.0, brake_peak=0.9, ref_brake_peak=0.9, brake_duration_m=80.0,
        min_speed_kph=95.0, ref_min_speed_kph=95.0, min_speed_delta_kph=0.0,
        throttle_on_m=650.0, ref_throttle_on_m=650.0, throttle_delta_m=0.0,
        exit_speed_kph=190.0, ref_exit_speed_kph=190.0, exit_speed_delta_kph=0.0,
        min_gear=3, ref_min_gear=3, time_loss_s=0.18,
    )
    r_lu, t_lu = build_cue_text(dummy_m, had_lockup=True)
    assert r_lu == "lockup" and "lock-up" in t_lu and len(t_lu.split()) <= 12
    r_ws, t_ws = build_cue_text(dummy_m, had_wheelspin=True)
    assert r_ws == "wheelspin" and "wheelspin" in t_ws and len(t_ws.split()) <= 12
    store.close()
