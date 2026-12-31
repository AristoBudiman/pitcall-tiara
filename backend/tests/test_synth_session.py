"""Tes tools/synth_session.py: 22 mobil, lintasan tertutup, lap bertambah, rem/gas tikungan, SC & pit."""

from __future__ import annotations

from pathlib import Path

from app.parser.dispatcher import PacketDispatcher
from app.parser.packets import (
    PacketCarTelemetryData,
    PacketEventData,
    PacketLapData,
    PacketMotionData,
    PacketParticipantsData,
    PacketSessionData,
)
from app.udp.recorder import iter_recorded_packets
from tools.synth_session import CornerMistake, track_pose, write_synth_session


def test_track_pose_is_closed_loop() -> None:
    x0, z0, _ = track_pose(0.0, 3000.0)
    x1, z1, _ = track_pose(3000.0, 3000.0)
    assert abs(x0 - x1) < 1e-6
    assert abs(z0 - z1) < 1e-6


def test_synth_session_realistic_22_cars_laps_corners_sc_and_pit(tmp_path: Path) -> None:
    out_bin = tmp_path / "synth_race.bin"
    result = write_synth_session(
        out_bin,
        target_player_laps=3,
        tick_hz=10.0,
        packet_format=2025,
        enable_safety_car=True,
        safety_car_lap=2,
        enable_pit_stop=True,
        pit_lap=2,
        include_flashback=True,
        player_mistakes=(CornerMistake(corner_number=3, laps=(2,), late_brake_m=15.0),),
    )

    assert out_bin.exists()
    assert len(result.player_completed_laps_ms) == 3
    assert all(lap_ms > 30_000 for lap_ms in result.player_completed_laps_ms)

    # Pastikan event utama sesi ada
    for req_ev in ("SSTA", "SCAR", "DRSD", "DRSE", "TMPT", "FTLP", "FLBK", "SEND"):
        assert req_ev in result.events_emitted

    dispatcher = PacketDispatcher(expected_format=2025, lapdata_swap_status_grid="auto")
    max_player_lap = 0
    saw_braking = False
    saw_full_throttle = False
    saw_pit_active = False
    saw_sc_session = False
    saw_participants_22 = False
    parsed_events: list[str] = []

    for rec in iter_recorded_packets(out_bin):
        parsed = dispatcher.dispatch(rec.data)
        assert parsed is not None

        if isinstance(parsed, PacketParticipantsData):
            if parsed.num_active_cars == 22:
                saw_participants_22 = True
        elif isinstance(parsed, PacketSessionData):
            if parsed.safety_car_status == 1:
                saw_sc_session = True
        elif isinstance(parsed, PacketLapData):
            positions = [c.car_position for c in parsed.lap_data[:22]]
            assert sorted(positions) == list(range(1, 23))
            p_lap = parsed.lap_data[0]
            max_player_lap = max(max_player_lap, p_lap.current_lap_num)
            if p_lap.pit_status in (1, 2):
                saw_pit_active = True
        elif isinstance(parsed, PacketCarTelemetryData):
            p_tel = parsed.car_telemetry_data[0]
            assert 0 <= p_tel.speed <= 380
            assert -1 <= p_tel.gear <= 8
            assert 0.0 <= p_tel.throttle <= 1.0
            assert 0.0 <= p_tel.brake <= 1.0
            if p_tel.brake > 0.7 and p_tel.speed < 250:
                saw_braking = True
            if p_tel.throttle >= 0.99 and p_tel.speed > 280:
                saw_full_throttle = True
        elif isinstance(parsed, PacketMotionData):
            p_mot = parsed.car_motion_data[0]
            assert -800.0 <= p_mot.world_position_x <= 800.0
            assert -600.0 <= p_mot.world_position_z <= 600.0
        elif isinstance(parsed, PacketEventData):
            parsed_events.append(parsed.event_string_code)

    assert dispatcher.error_counts == {}
    assert saw_participants_22 is True
    assert saw_sc_session is True
    assert saw_pit_active is True
    assert saw_braking is True
    assert saw_full_throttle is True
    assert max_player_lap == 4  # Selesai 3 lap penuh -> masuk awal lap 4
    assert "SCAR" in parsed_events and "SEND" in parsed_events
