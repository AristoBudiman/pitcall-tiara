"""Tes Fase 8.1: Aturan radio otomatis (tanpa LLM) untuk kondisi ban, rem, cuaca, SC, DRS, pit, fuel, kerusakan, dan penalti."""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.config import AlertsConfig
from app.engineer.alerts import AutoRadioEngine
from app.parser.header import PacketId
from app.parser.packets import (
    CarDamageData,
    CarStatusData,
    CarTelemetryData,
    LapData,
    PacketCarDamageData,
    PacketCarStatusData,
    PacketCarTelemetryData,
    PacketEventData,
    PacketLapData,
    PacketSessionData,
    PenaltyDetails,
    TeamMateInPitsDetails,
    WeatherForecastSample,
)
from app.state.live_state import LiveState
from app.voice.queue import VoicePriority, VoiceQueue
from tools.synth import make_header
from tools.synth_session import simulate_session


def _seed_state(num_cars: int = 4) -> LiveState:
    sim = simulate_session(
        target_player_laps=1,
        tick_hz=20.0,
        num_active_cars=num_cars,
        enable_safety_car=False,
        enable_pit_stop=False,
    )
    from app.parser.dispatcher import PacketDispatcher

    disp = PacketDispatcher(expected_format=2025)
    state = LiveState(packet_format=2025)
    for rec in sim.packets[:60]:
        pkt = disp.dispatch(rec.data)
        if pkt is not None:
            state.update(pkt, timestamp_ns=rec.timestamp_ns)
    return state


def test_auto_radio_rules_all_categories_and_word_limit() -> None:
    state = _seed_state(num_cars=4)
    vq = VoiceQueue()
    cfg = AlertsConfig(
        enabled=True,
        tyre_wear_pct=60.0,
        tyre_temp_high_c=110.0,
        brake_temp_high_c=1000.0,
        fuel_laps_margin=0.3,
        drs_gap_s=1.0,
        rain_warning_min=5,
    )
    engine = AutoRadioEngine(config=cfg, voice_queue=vq)

    # Baseline tick (tidak memicu spam awal)
    state.session.safety_car_status = 0
    state.session.total_laps = 10
    state.session.weather = 0
    assert engine.process(state) == []

    # 1. Wear ban >= 60% -> CRITICAL
    p = state.player_car
    assert p.damage is not None and p.telemetry is not None and p.status is not None and p.lap is not None
    state.session.session_time += 2.0
    p.damage = replace(p.damage, tyres_wear=(62.0, 55.0, 50.0, 52.0))
    alerts = engine.process(state)
    assert any(a.rule == "tyre_wear" and a.priority == VoicePriority.CRITICAL for a in alerts)

    # Tick ulang dengan wear sama (62%) -> TIDAK boleh spam
    state.session.session_time += 1.0
    assert engine.process(state) == []

    # 2. Suhu ban inner >= 110 C (bertahan >= 5s) & Suhu rem >= 1000 C (bertahan >= 2s) -> CRITICAL
    state.session.session_time += 2.0
    p.telemetry = replace(
        p.telemetry,
        tyres_surface_temperature=(130, 140, 125, 128),
        tyres_inner_temperature=(95, 112, 98, 99),
        brakes_temperature=(500, 520, 1020, 600),
    )
    # Tick pertama mulai menghitung durasi sustain -> belum boleh langsung bunyi
    assert engine.process(state) == []
    # Setelah bertahan >= 5 detik -> tyre_temp dan brake_temp terpicu
    state.session.session_time += 5.1
    alerts = engine.process(state)
    rules = {a.rule: a for a in alerts}
    assert "tyre_temp" in rules and rules["tyre_temp"].priority == VoicePriority.CRITICAL
    assert "brake_temp" in rules and rules["brake_temp"].priority == VoicePriority.CRITICAL
    # Tick berikutnya dengan suhu tetap tinggi -> tidak boleh spam (histeresis + cooldown)
    state.session.session_time += 1.0
    assert engine.process(state) == []

    # 3. Hujan dalam 5 menit -> INFO
    state.session.session_time += 2.0
    state.session.weather = 0
    state.session.weather_forecast = [
        WeatherForecastSample(
            session_type=15,
            time_offset=4,
            weather=3,
            track_temperature=28,
            track_temperature_change=-1,
            air_temperature=21,
            air_temperature_change=-1,
            rain_percentage=75,
        )
    ]
    alerts = engine.process(state)
    assert any(a.rule == "rain_warning" and a.priority == VoicePriority.INFO for a in alerts)

    # 4. Safety Car, VSC, Clear, Red Flag, Yellow/Blue flag
    state.session.session_time += 2.0
    state.session.safety_car_status = 1
    alerts = engine.process(state)
    assert any(a.rule == "safety_car" and "Safety Car" in a.text for a in alerts)

    state.session.session_time += 2.0
    state.session.safety_car_status = 0
    alerts = engine.process(state)
    assert any(a.rule == "safety_car" and "masuk" in a.text.lower() for a in alerts)

    state.session.session_time += 2.0
    p.status = replace(p.status, vehicle_fia_flags=3)  # Yellow
    alerts = engine.process(state)
    assert any(a.rule == "fia_flag" and "Yellow" in a.text for a in alerts)

    state.session.session_time += 2.0
    p.status = replace(p.status, vehicle_fia_flags=2)  # Blue
    alerts = engine.process(state)
    assert any(a.rule == "fia_flag" and "Blue" in a.text for a in alerts)

    rdfl = PacketEventData(
        header=make_header(PacketId.EVENT, session_time=state.session.session_time + 1.0),
        event_string_code="RDFL",
        details=None,
    )
    state.session.session_time += 1.0
    alerts = engine.process(state, packet=rdfl)
    assert any(a.rule == "red_flag" and a.priority == VoicePriority.CRITICAL for a in alerts)

    # 5. DRS range depan & belakang (lap >= 2, no SC) -> INFO
    state.session.session_time += 2.0
    state.session.safety_car_status = 0
    p.status = replace(p.status, vehicle_fia_flags=0)
    standings = state.standings
    assert len(standings) >= 3
    others = [c for c in standings if not c.is_player]
    # Susun posisi agar pemain di P2 (ada P1 di depan & P3 di belakang)
    others[0].lap = replace(others[0].lap, car_position=1)  # type: ignore[arg-type]
    p.lap = replace(
        p.lap,
        car_position=2,
        current_lap_num=2,
        delta_to_car_in_front_minutes_part=0,
        delta_to_car_in_front_ms_part=650,
    )
    others[1].lap = replace(
        others[1].lap,  # type: ignore[arg-type]
        car_position=3,
        delta_to_car_in_front_minutes_part=0,
        delta_to_car_in_front_ms_part=700,
    )
    # Tick pertama mulai durasi sustain DRS (1.5s), tick berikutnya >= 1.5s memicu alert
    engine.process(state)
    state.session.session_time += 1.6
    alerts = engine.process(state)
    assert any(a.rule == "drs_ahead" and a.priority == VoicePriority.INFO for a in alerts)
    assert any(a.rule == "drs_behind" and a.priority == VoicePriority.INFO for a in alerts)

    # 6. Lawan pit & teammate pit -> INFO
    state.session.session_time += 2.0
    ahead = next((c for c in state.standings if c.position == p.position - 1), None)
    if ahead is not None and ahead.lap is not None:
        ahead.lap = replace(ahead.lap, pit_status=1)
    tmpt = PacketEventData(
        header=make_header(PacketId.EVENT, session_time=state.session.session_time),
        event_string_code="TMPT",
        details=TeamMateInPitsDetails(vehicle_idx=1),
    )
    alerts = engine.process(state, packet=tmpt)
    assert any(a.rule in ("rival_pit", "teammate_pit") and a.priority == VoicePriority.INFO for a in alerts)

    # 7. Fuel kritis (m_fuelRemainingLaps pada Race adalah margin MFD: -0.3 = defisit 0,3 lap) -> CRITICAL
    state.session.session_time += 2.0
    state.session.total_laps = 10
    p.lap = replace(p.lap, current_lap_num=6)
    p.status = replace(p.status, fuel_remaining_laps=-0.3)
    alerts = engine.process(state)
    assert any(a.rule == "fuel_low" and a.priority == VoicePriority.CRITICAL for a in alerts)

    # 8. Kerusakan baru (sayap & DRS fault) -> CRITICAL
    state.session.session_time += 2.0
    p.damage = replace(p.damage, front_left_wing_damage=28, drs_fault=1)
    alerts = engine.process(state)
    assert any(a.rule == "new_damage" and a.priority == VoicePriority.CRITICAL for a in alerts)

    # 9. Penalti baru (PENA event) -> CRITICAL
    state.session.session_time += 2.0
    pena_pkt = PacketEventData(
        header=make_header(PacketId.EVENT, session_time=state.session.session_time, frame_identifier=999),
        event_string_code="PENA",
        details=PenaltyDetails(
            penalty_type=4,
            infringement_type=0,
            vehicle_idx=p.car_index,
            other_vehicle_idx=255,
            time=5,
            lap_num=2,
            places_gained=0,
        ),
    )
    alerts = engine.process(state, packet=pena_pkt)
    assert any(a.rule == "penalty" and a.priority == VoicePriority.CRITICAL for a in alerts)

    # Pastikan semua kalimat radio singkat (<= 12 kata) dan masuk ke VoiceQueue
    all_hist = engine.recent(50)
    assert len(all_hist) >= 10
    for item in all_hist:
        assert len(item["text"].split()) <= 12, f"Pesan terlalu panjang: {item['text']}"
    assert vq.pending_count() >= 10


def test_auto_radio_reset_on_new_session() -> None:
    state = _seed_state(num_cars=2)
    vq = VoiceQueue()
    engine = AutoRadioEngine(config=AlertsConfig(tyre_wear_pct=50.0), voice_queue=vq)
    assert state.player_car.damage is not None
    state.player_car.damage = replace(state.player_car.damage, tyres_wear=(55.0, 50.0, 50.0, 50.0))
    first = engine.process(state)
    assert any(a.rule == "tyre_wear" for a in first)
    # Tidak spam di sesi sama
    assert engine.process(state) == []

    # Setelah session_reset=True, aturan boleh terpicu lagi di sesi baru
    second = engine.process(state, session_reset=True)
    assert any(a.rule == "tyre_wear" for a in second)
