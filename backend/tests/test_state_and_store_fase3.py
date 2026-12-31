"""Pengujian Fase 3: LiveState, LapTracker, ResampledTrace, TelemetryStore, dan sesi sintetis."""

from __future__ import annotations

from app.parser.dispatcher import PacketDispatcher, UnparsedPacket
from app.parser.header import PacketId
from app.state.live_state import LiveState, WHEEL_FL, WHEEL_FR, WHEEL_ORDER, WHEEL_RL, WHEEL_RR
from tools.synth import (
    build_car_damage_packet,
    build_car_status_packet,
    build_car_telemetry_packet,
    build_event_packet,
    build_lap_data_packet,
    build_motion_packet,
    build_participants_packet,
    build_session_packet,
    make_header,
    make_header_valid_packet,
)


def test_live_state_updates_all_8_core_packets_and_standings() -> None:
    state = LiveState(packet_format=2025)
    assert WHEEL_ORDER == ("RL", "RR", "FL", "FR")
    assert (WHEEL_RL, WHEEL_RR, WHEEL_FL, WHEEL_FR) == (0, 1, 2, 3)

    uid = 0x1122334455667788
    packets = [
        build_participants_packet(header=make_header(PacketId.PARTICIPANTS, session_uid=uid, frame_identifier=1))[0],
        build_session_packet(header=make_header(PacketId.SESSION, session_uid=uid, frame_identifier=1))[0],
        build_motion_packet(header=make_header(PacketId.MOTION, session_uid=uid, frame_identifier=2))[0],
        build_lap_data_packet(header=make_header(PacketId.LAP_DATA, session_uid=uid, frame_identifier=2))[0],
        build_car_telemetry_packet(header=make_header(PacketId.CAR_TELEMETRY, session_uid=uid, frame_identifier=2))[0],
        build_car_status_packet(header=make_header(PacketId.CAR_STATUS, session_uid=uid, frame_identifier=2))[0],
        build_car_damage_packet(header=make_header(PacketId.CAR_DAMAGE, session_uid=uid, frame_identifier=2))[0],
        build_event_packet("FTLP", header=make_header(PacketId.EVENT, session_uid=uid, frame_identifier=2))[0],
    ]

    for pkt in packets:
        changed = state.update(pkt, timestamp_ns=123456)
        assert changed is False

    assert state.packets_processed == len(packets)
    assert state.session.session_uid == uid
    assert state.session.num_active_cars == 22
    assert len(state.cars) == 22
    assert state.player_car.is_player is True
    assert state.player_car.telemetry is not None
    assert state.player_car.status is not None
    assert state.player_car.damage is not None
    assert state.player_car.motion is not None
    assert state.player_car.lap is not None
    assert len(state.standings) == 22
    assert [c.position for c in state.standings] == list(range(1, 23))
    assert state.last_event is not None
    assert state.last_event.code == "FTLP"
    assert len(state.weather_summary["samples"]) > 0


def test_live_state_handles_unparsed_packet_2026_and_session_reset() -> None:
    state = LiveState(packet_format=2025)
    dispatcher = PacketDispatcher(expected_format=None)

    raw_unparsed = make_header_valid_packet(99, packet_format=2025, session_uid=100, pad_to_spec_size=False)
    unparsed = dispatcher.dispatch(raw_unparsed)
    assert isinstance(unparsed, UnparsedPacket)
    assert state.update(unparsed) is False

    pkt_2025 = build_lap_data_packet(
        packet_format=2025,
        header=make_header(PacketId.LAP_DATA, packet_format=2025, session_uid=100, frame_identifier=1),
    )[0]
    assert state.update(pkt_2025) is False
    assert len(state.cars) == 22

    # Sesi baru dengan format 2026 (24 mobil) harus me-reset state dan menyesuaikan panjang cars
    pkt_2026 = build_lap_data_packet(
        packet_format=2026,
        header=make_header(PacketId.LAP_DATA, packet_format=2026, session_uid=200, frame_identifier=1, player_car_index=3),
    )[0]
    assert state.update(pkt_2026) is True
    assert state.session.session_uid == 200
    assert state.session.packet_format == 2026
    assert len(state.cars) == 24
    assert state.player_car.car_index == 3
    assert state.last_event is None


def test_resample_trace_and_compression_roundtrip() -> None:
    from app.store.traces import (
        RawTraceSample,
        compress_trace,
        decompress_trace,
        interpolate_time_at_distance,
        resample_trace,
    )

    samples = [
        RawTraceSample(
            lap_distance=float(i * 5),
            lap_time_s=float(i) * 0.1,
            speed=100.0 + i * 2.0,
            throttle=min(1.0, 0.2 + i * 0.04),
            brake=0.0,
            steer=0.1 * ((i % 3) - 1),
            gear=min(8, 2 + i // 4),
            rpm=7000 + i * 150,
            x=float(i * 4.5),
            z=float(i * 1.2),
            frame_id=i + 1,
            session_time=float(i) * 0.1,
        )
        for i in range(25)
    ]
    trace = resample_trace(samples, step_m=2.0, track_length_m=3000.0)
    assert trace.step_m == 2.0
    assert len(trace.distances) > 50
    assert trace.distances[0] == 0.0
    assert trace.distances[-1] == 120.0
    assert all(
        abs((trace.distances[j + 1] - trace.distances[j]) - 2.0) < 1e-6
        for j in range(len(trace.distances) - 1)
    )
    t_mid = interpolate_time_at_distance(trace, 50.0)
    assert t_mid is not None and abs(t_mid - 1.0) < 0.02

    blob = compress_trace(trace)
    restored = decompress_trace(blob)
    assert restored.distances == trace.distances
    assert restored.gear == trace.gear
    assert restored.rpm == trace.rpm
    assert abs(restored.speed[10] - trace.speed[10]) < 1e-3


def test_lap_tracker_lap_validity_flashback_and_pit() -> None:
    from app.parser.packets import FlashbackDetails, LapData, PacketLapData
    from app.state.lap_tracker import LapTracker
    from tools.synth_session import simulate_session

    # 1. Uji flashback + lap dengan tools/synth_session.py
    sim = simulate_session(
        target_player_laps=2,
        enable_safety_car=False,
        enable_pit_stop=True,
        pit_lap=2,
        include_flashback=True,
    )
    dispatcher = PacketDispatcher(expected_format=2025)
    state = LiveState(packet_format=2025)
    tracker = LapTracker(resample_m=2.0)

    completed_laps = []
    pit_events = []
    flashbacks = []
    for rec in sim.packets:
        pkt = dispatcher.dispatch(rec.data)
        assert pkt is not None
        changed = state.update(pkt, timestamp_ns=rec.timestamp_ns)
        upd = tracker.process(state, pkt, session_reset=changed)
        if upd.completed_lap is not None:
            completed_laps.append(upd.completed_lap)
        if upd.pit_event is not None:
            pit_events.append(upd.pit_event)
        if upd.flashback is not None:
            flashbacks.append(upd.flashback)

    assert len(flashbacks) >= 1
    assert any(p.kind == "pit_enter" for p in pit_events)
    assert any(p.kind == "pit_exit" for p in pit_events)
    assert [lap.lap_number for lap in completed_laps] == [1, 2]
    assert [lap.lap_time_ms for lap in completed_laps] == list(sim.player_completed_laps_ms)
    assert completed_laps[0].is_valid is True
    assert completed_laps[0].is_pit_lap is False
    assert completed_laps[1].is_pit_lap is True
    assert len(completed_laps[0].trace.distances) > 100
    assert state.live_delta_s is not None or len(completed_laps) >= 1

    # 2. Uji latching current_lap_invalid (tetap invalid walau direset saat garis finis)
    state2 = LiveState(packet_format=2025)
    tracker2 = LapTracker(resample_m=2.0)
    base_lap_pkt = build_lap_data_packet(
        header=make_header(PacketId.LAP_DATA, session_uid=999, frame_identifier=1, session_time=1.0)
    )[0]
    row0 = base_lap_pkt.lap_data[0]
    def _with_lap0(**kw: object) -> PacketLapData:
        new0 = LapData(**{**{f: getattr(row0, f) for f in row0.__dataclass_fields__}, **kw})
        return PacketLapData(
            header=make_header(
                PacketId.LAP_DATA,
                session_uid=999,
                frame_identifier=int(kw.pop("_frame", 1)),
                session_time=float(kw.pop("_time", 1.0)),
            ),
            lap_data=(new0, *base_lap_pkt.lap_data[1:]),
            time_trial_pb_car_idx=255,
            time_trial_rival_car_idx=255,
        )

    # Lap 1 mulai valid, lalu terkena invalid di tengah lap, lalu lintas ke lap 2 dengan flag 0
    for pkt in (
        PacketLapData(
            header=make_header(PacketId.LAP_DATA, session_uid=999, frame_identifier=1, session_time=1.0),
            lap_data=(
                LapData(**{**{f: getattr(row0, f) for f in row0.__dataclass_fields__}, "current_lap_num": 1, "lap_distance": 100.0, "current_lap_time_in_ms": 2000, "current_lap_invalid": 0}),
                *base_lap_pkt.lap_data[1:],
            ),
            time_trial_pb_car_idx=255,
            time_trial_rival_car_idx=255,
        ),
        PacketLapData(
            header=make_header(PacketId.LAP_DATA, session_uid=999, frame_identifier=2, session_time=2.0),
            lap_data=(
                LapData(**{**{f: getattr(row0, f) for f in row0.__dataclass_fields__}, "current_lap_num": 1, "lap_distance": 500.0, "current_lap_time_in_ms": 8000, "current_lap_invalid": 1}),
                *base_lap_pkt.lap_data[1:],
            ),
            time_trial_pb_car_idx=255,
            time_trial_rival_car_idx=255,
        ),
        PacketLapData(
            header=make_header(PacketId.LAP_DATA, session_uid=999, frame_identifier=3, session_time=3.0),
            lap_data=(
                LapData(**{**{f: getattr(row0, f) for f in row0.__dataclass_fields__}, "current_lap_num": 2, "lap_distance": 10.0, "last_lap_time_in_ms": 91000, "current_lap_invalid": 0}),
                *base_lap_pkt.lap_data[1:],
            ),
            time_trial_pb_car_idx=255,
            time_trial_rival_car_idx=255,
        ),
    ):
        state2.update(pkt)
        res = tracker2.process(state2, pkt)
    assert res.completed_lap is not None
    assert res.completed_lap.is_valid is False
    assert res.completed_lap.lap_time_ms == 91000


def test_store_sqlite_tables_uint64_best_lap_trace_and_corners(tmp_path) -> None:
    from app.state.lap_tracker import CompletedLap
    from app.state.live_state import RecordedEvent, SessionState
    from app.store.db import TelemetryStore
    from app.store.traces import RawTraceSample, resample_trace

    db_file = tmp_path / "test_telemetry.db"
    store = TelemetryStore(db_file)
    store.init_db()

    # uint64 besar (> int64 max) harus tersimpan aman sebagai TEXT
    big_uid = (1 << 63) + 987654321
    sess = SessionState(
        session_uid=big_uid,
        packet_format=2025,
        track_id=3,
        session_type=15,
        formula=0,
        track_length=3000,
        total_laps=10,
        weather=0,
        track_temperature=34,
        air_temperature=25,
    )
    store.upsert_session(sess)

    def _make_trace(base_spd: float) -> object:
        raw = [
            RawTraceSample(
                lap_distance=float(i * 10),
                lap_time_s=float(i) * 0.2,
                speed=base_spd,
                throttle=1.0,
                brake=0.0,
                steer=0.0,
                gear=6,
                rpm=11000,
                x=float(i),
                z=float(i * 2),
                frame_id=i + 1,
                session_time=float(i) * 0.2,
            )
            for i in range(15)
        ]
        return resample_trace(raw, step_m=2.0, track_length_m=3000.0)

    # Lap 1: valid 91.500s
    id1 = store.save_lap(
        CompletedLap(
            session_uid=big_uid,
            lap_number=1,
            lap_time_ms=91_500,
            sector1_ms=30_000,
            sector2_ms=31_000,
            sector3_ms=30_500,
            is_valid=True,
            is_pit_lap=False,
            tyre_compound=17,
            tyre_age_laps=1,
            fuel_start_kg=30.0,
            fuel_end_kg=28.5,
            track_id=3,
            team_id=4,
            formula=0,
            car_index=0,
            trace=_make_trace(220.0),  # type: ignore[arg-type]
        )
    )
    # Lap 2: lebih cepat tapi INVALID -> tidak boleh dipilih get_best_lap
    store.save_lap(
        CompletedLap(
            session_uid=big_uid,
            lap_number=2,
            lap_time_ms=88_000,
            sector1_ms=29_000,
            sector2_ms=29_500,
            sector3_ms=29_500,
            is_valid=False,
            is_pit_lap=False,
            tyre_compound=17,
            tyre_age_laps=2,
            fuel_start_kg=28.5,
            fuel_end_kg=27.0,
            track_id=3,
            team_id=4,
            formula=0,
            car_index=0,
            trace=_make_trace(235.0),  # type: ignore[arg-type]
        )
    )
    # Lap 3: valid 89.200s -> harus jadi lap terbaik
    id3 = store.save_lap(
        CompletedLap(
            session_uid=big_uid,
            lap_number=3,
            lap_time_ms=89_200,
            sector1_ms=29_500,
            sector2_ms=30_000,
            sector3_ms=29_700,
            is_valid=True,
            is_pit_lap=False,
            tyre_compound=16,
            tyre_age_laps=0,
            fuel_start_kg=27.0,
            fuel_end_kg=25.5,
            track_id=3,
            team_id=4,
            formula=0,
            car_index=0,
            trace=_make_trace(230.0),  # type: ignore[arg-type]
        )
    )

    store.save_event(
        RecordedEvent(
            session_uid=big_uid,
            session_time=12.5,
            frame_identifier=250,
            code="SCAR",
            summary="Safety Car deployed",
            details={"safety_car_type": 1, "event_type": 0},
        )
    )
    store.save_corners(
        3,
        [
            {"corner_number": 1, "name": "T1", "brake_start_m": 320.0, "apex_m": 410.0, "throttle_on_m": 455.0, "exit_end_m": 560.0},
            {"corner_number": 2, "name": "T2", "brake_start_m": 820.0, "apex_m": 900.0, "throttle_on_m": 945.0, "exit_end_m": 1040.0},
        ],
    )

    sessions = store.list_sessions()
    assert len(sessions) == 1
    assert sessions[0]["session_uid"] == str(big_uid)
    assert sessions[0]["lap_count"] == 3
    assert sessions[0]["best_lap_ms"] == 89_200

    best = store.get_best_lap(track_id=3, team_id=4, formula=0)
    assert best is not None
    assert best["id"] == id3
    assert best["lap_time_ms"] == 89_200

    trace1 = store.get_lap_trace(id1)
    assert trace1 is not None
    assert len(trace1.distances) > 50
    assert trace1.speed[0] == 220.0

    events = store.list_events(big_uid)
    assert len(events) == 1
    assert events[0]["code"] == "SCAR"
    assert events[0]["details"]["safety_car_type"] == 1

    corners = store.get_corners(3)
    assert [c["name"] for c in corners] == ["T1", "T2"]
    store.close()


def test_pipeline_synth_session_full_and_2026(tmp_path) -> None:
    from app.state.pipeline import TelemetryPipeline
    from app.store.db import TelemetryStore
    from tools.synth_session import simulate_session

    for fmt, expected_cars in ((2025, 22), (2026, 24)):
        db_path = tmp_path / f"sim_{fmt}.db"
        store = TelemetryStore(db_path)
        store.init_db()
        pipeline = TelemetryPipeline(expected_format=fmt, resample_m=2.0, store=store)

        sim = simulate_session(
            target_player_laps=3,
            packet_format=fmt,
            num_active_cars=expected_cars,
            enable_safety_car=True,
            safety_car_lap=2,
            enable_pit_stop=True,
            pit_lap=2,
            session_uid=0xAA00000000000000 + fmt,
        )
        for rec in sim.packets:
            pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)

        assert len(pipeline.state.cars) == expected_cars
        laps = store.list_laps(session_uid=pipeline.state.session.session_uid)
        assert len(laps) == len(sim.player_completed_laps_ms) == 3
        assert [row["lap_time_ms"] for row in laps] == list(sim.player_completed_laps_ms)
        assert laps[1]["is_pit_lap"] == 1

        for row in laps:
            trace = store.get_lap_trace(row["id"])
            assert trace is not None
            assert len(trace.distances) > 500
            assert all(trace.distances[i + 1] > trace.distances[i] for i in range(len(trace.distances) - 1))

        best = store.get_best_lap(track_id=pipeline.state.session.track_id)
        assert best is not None
        assert best["lap_time_ms"] == min(sim.player_completed_laps_ms)

        events = store.list_events(pipeline.state.session.session_uid)
        codes = {e["code"] for e in events}
        assert {"SSTA", "SCAR", "DRSD", "DRSE", "FTLP", "SEND"}.issubset(codes)
        store.close()


def test_pipeline_on_real_recordings_if_present(tmp_path) -> None:
    from pathlib import Path

    import pytest

    from app.state.pipeline import TelemetryPipeline
    from app.store.db import TelemetryStore
    from app.udp.recorder import iter_recorded_packets

    rec_dir = Path(__file__).resolve().parents[2] / "recordings"
    bins = sorted(rec_dir.glob("*.bin"))
    if not bins:
        pytest.skip("Belum ada rekaman asli di recordings/*.bin")

    store = TelemetryStore(tmp_path / "real_rec.db")
    store.init_db()
    pipeline = TelemetryPipeline(expected_format=None, resample_m=2.0, store=store)
    for bin_path in bins:
        for pkt in iter_recorded_packets(bin_path):
            pipeline.ingest_raw(pkt.data, timestamp_ns=pkt.timestamp_ns)
    assert pipeline.state.packets_processed > 0
    store.close()
