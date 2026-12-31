"""Tes reproduksi & verifikasi Bug 20:
- Satu perhitungan gap terpadu (player_race_gaps / compute_car_gap_ms) dipakai oleh
  AutoRadioEngine, EngineerToolbox, konteks Gemini, CoachEngine, dan WebSocket snapshot.
- Tahan underflow uint16 (65509 ms / 65473 ms) pada LapData F1 25.
- DRS alert hanya untuk mobil bersebelahan posisi di lap yang sama (abaikan lapped car)
  dan hanya saat DRS relevan (Race, kering, tanpa SC/DRSD, aktif di trek).
"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.api.ws import build_live_snapshot
from app.coach.cues import _min_battle_gap_s
from app.config import AlertsConfig
from app.engineer.alerts import AutoRadioEngine
from app.engineer.llm import GeminiEngineerLlm
from app.engineer.tools import EngineerToolbox
from app.parser.dispatcher import PacketDispatcher
from app.parser.header import PacketId
from app.parser.packets import PacketEventData
from app.state.live_state import LiveState, are_cars_on_same_racing_lap
from app.state.pipeline import TelemetryPipeline
from app.udp.recorder import iter_recorded_packets
from app.voice.queue import VoiceQueue
from tools.synth import make_header
from tools.synth_session import simulate_session


def _latest_real_recording() -> Path | None:
    rec_dir = REPO_ROOT / "recordings"
    if not rec_dir.exists():
        return None
    files = sorted(rec_dir.glob("*.bin"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0] if files else None


def _seed_race_state(num_cars: int = 4) -> LiveState:
    sim = simulate_session(
        target_player_laps=1,
        tick_hz=20.0,
        num_active_cars=num_cars,
        enable_safety_car=False,
        enable_pit_stop=False,
    )
    disp = PacketDispatcher(expected_format=2025)
    state = LiveState(packet_format=2025)
    for rec in sim.packets[:60]:
        pkt = disp.dispatch(rec.data)
        if pkt is not None:
            state.update(pkt, timestamp_ns=rec.timestamp_ns)
    return state


def test_unified_gap_across_all_components_and_uint16_underflow() -> None:
    state = _seed_race_state(num_cars=3)
    p = state.player_car
    others = [c for c in state.standings if not c.is_player]
    ver = others[0]
    assert p.lap is not None and ver.lap is not None

    # 1. Uji underflow uint16 (t=11.563s di rekaman asli: 65509 ms = -27 ms) -> tidak boleh jadi 65.51s!
    p.lap = replace(
        p.lap,
        car_position=1,
        current_lap_num=2,
        lap_distance=1500.0,
        total_distance=6917.0,
        delta_to_car_in_front_minutes_part=0,
        delta_to_car_in_front_ms_part=0,
        delta_to_race_leader_minutes_part=0,
        delta_to_race_leader_ms_part=0,
    )
    ver.lap = replace(
        ver.lap,
        car_position=2,
        current_lap_num=2,
        lap_distance=1490.0,
        total_distance=6907.0,
        delta_to_car_in_front_minutes_part=0,
        delta_to_car_in_front_ms_part=65509,
        delta_to_race_leader_minutes_part=0,
        delta_to_race_leader_ms_part=65509,
    )
    assert ver.gap_to_front_ms == 0
    assert ver.gap_to_leader_ms == 0
    g_underflow = state.gap_between_ms(p, ver)
    assert g_underflow is not None and g_underflow < 1000

    # 2. Uji konsistensi penuh semua komponen pada skenario glitch overtake (22ms vs 8960ms)
    p.lap = replace(p.lap, car_position=1, current_lap_num=4, total_distance=20000.0)
    ver.lap = replace(
        ver.lap,
        car_position=2,
        current_lap_num=4,
        total_distance=19480.0,
        delta_to_car_in_front_minutes_part=0,
        delta_to_car_in_front_ms_part=22,
        delta_to_race_leader_minutes_part=0,
        delta_to_race_leader_ms_part=8960,
    )

    tb = EngineerToolbox(state=state)
    llm = GeminiEngineerLlm(api_key="dummy", model="gemini-3.5-flash-lite", toolbox=tb)
    ws_snap = build_live_snapshot(state)
    battle_gap = _min_battle_gap_s(state)
    gaps_tool = tb.get_gaps()
    rival_tool = tb.get_rival("behind")
    ctx_prompt = llm._build_live_context_prompt("gap belakang berapa?")

    assert gaps_tool["gap_behind_s"] == pytest.approx(8.96, abs=0.02)
    assert rival_tool["gap_to_front_s"] == pytest.approx(8.96, abs=0.02)
    assert battle_gap == pytest.approx(8.96, abs=0.02)
    assert "gap_belakang=8.96s" in ctx_prompt

    ver_ws = next(c for c in ws_snap["cars"] if c["car_index"] == ver.car_index)
    assert ver_ws["gap_front_ms"] == 8960


def test_drs_ignores_lapped_cars_and_irrelevant_conditions() -> None:
    state = _seed_race_state(num_cars=3)
    state.session.track_length = 5000
    state.session.session_type = 15  # Race
    state.session.weather = 0
    state.session.safety_car_status = 0

    p = state.player_car
    others = [c for c in state.standings if not c.is_player]
    front_car, back_car = others[0], others[1]
    assert p.lap is not None and front_car.lap is not None and back_car.lap is not None

    # Pemain P1 Lap 3, mobil belakang P2 tapi TERTINGGAL 1 LAP PENUH (lapped, jarak fisik 30m tapi beda 5030m)
    p.lap = replace(
        p.lap,
        car_position=1,
        current_lap_num=3,
        lap_distance=1200.0,
        total_distance=11200.0,
        pit_status=0,
        result_status=2,
    )
    back_car.lap = replace(
        back_car.lap,
        car_position=2,
        current_lap_num=2,
        lap_distance=1170.0,
        total_distance=6170.0,
        delta_to_car_in_front_minutes_part=0,
        delta_to_car_in_front_ms_part=550,
        delta_to_race_leader_minutes_part=0,
        delta_to_race_leader_ms_part=550,
        pit_status=0,
        result_status=2,
    )
    front_car.lap = replace(front_car.lap, car_position=3, current_lap_num=2, total_distance=6000.0)

    assert are_cars_on_same_racing_lap(p, back_car, 5000) is False
    engine = AutoRadioEngine(config=AlertsConfig(drs_sustain_s=1.0), voice_queue=VoiceQueue())
    state.session.session_time = 200.0
    engine.process(state)
    state.session.session_time = 202.0
    assert [a for a in engine.process(state) if a.rule.startswith("drs_")] == []

    # Sekarang di lap yang sama (50m di belakang), TAPI DRS dinonaktifkan oleh DRSD / hujan / Quali -> tetap diam!
    back_car.lap = replace(
        back_car.lap,
        current_lap_num=3,
        lap_distance=1150.0,
        total_distance=11150.0,
    )
    assert are_cars_on_same_racing_lap(p, back_car, 5000) is True

    # Event DRSD menonaktifkan DRS
    drsd = PacketEventData(
        header=make_header(
            PacketId.EVENT,
            session_uid=state.session.session_uid,
            session_time=205.0,
        ),
        event_string_code="DRSD",
        details=None,
    )
    state.update(drsd)
    state.session.session_time = 205.0
    engine.process(state)
    state.session.session_time = 207.0
    assert [a for a in engine.process(state) if a.rule.startswith("drs_")] == []

    # Event DRSE mengaktifkan kembali DRS, tetapi sesi Qualifying (session_type=5) -> tetap diam!
    drse = PacketEventData(
        header=make_header(
            PacketId.EVENT,
            session_uid=state.session.session_uid,
            session_time=208.0,
        ),
        event_string_code="DRSE",
        details=None,
    )
    state.update(drse)
    state.session.session_type = 5
    state.session.session_time = 208.0
    engine.process(state)
    state.session.session_time = 210.0
    assert [a for a in engine.process(state) if a.rule.startswith("drs_")] == []

    # Kembali ke Race kering dengan DRSE aktif -> sekarang DRS alert valid terpicu!
    state.session.session_type = 15
    state.session.session_time = 212.0
    engine.process(state)
    state.session.session_time = 213.5
    fired = [a for a in engine.process(state) if a.rule == "drs_behind"]
    assert len(fired) == 1


def test_bug20_real_recording_gap_identity_and_no_underflow() -> None:
    rec_path = _latest_real_recording()
    if rec_path is None:
        pytest.skip("Belum ada rekaman asli di recordings/*.bin")

    alerts_engine = AutoRadioEngine(config=AlertsConfig(), voice_queue=VoiceQueue())
    pipeline = TelemetryPipeline(expected_format=2025, alerts=alerts_engine)
    toolbox = EngineerToolbox(state=pipeline.state)

    mismatches: list[str] = []
    max_adjacent_gap_s = 0.0

    orig_process = alerts_engine.process

    def _capture(state: LiveState, *, packet=None, session_reset: bool = False):  # type: ignore[no-untyped-def]
        res = orig_process(state, packet=packet, session_reset=session_reset)
        for a in res:
            if a.rule == "drs_behind":
                eng_gap = toolbox.get_gaps()["gap_behind_s"]
                alert_gap = float(a.details.get("gap_s", -1.0))
                if eng_gap is None or abs(eng_gap - alert_gap) > 0.05:
                    mismatches.append(f"t={a.session_time}s behind alert={alert_gap} vs eng={eng_gap}")
            elif a.rule == "drs_ahead":
                eng_gap = toolbox.get_gaps()["gap_ahead_s"]
                alert_gap = float(a.details.get("gap_s", -1.0))
                if eng_gap is None or abs(eng_gap - alert_gap) > 0.05:
                    mismatches.append(f"t={a.session_time}s ahead alert={alert_gap} vs eng={eng_gap}")
        return res

    alerts_engine.process = _capture  # type: ignore[method-assign]

    for rec in iter_recorded_packets(rec_path):
        pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)
        rg = pipeline.state.player_race_gaps()
        if rg["gap_behind_s"] is not None:
            max_adjacent_gap_s = max(max_adjacent_gap_s, float(rg["gap_behind_s"]))

    assert mismatches == []
    # Tidak boleh ada lagi lonjakan underflow uint16 65.5 detik (gap maksimum riil ~14s)
    assert max_adjacent_gap_s < 30.0, f"Terdeteksi lonjakan underflow gap: {max_adjacent_gap_s}s"
