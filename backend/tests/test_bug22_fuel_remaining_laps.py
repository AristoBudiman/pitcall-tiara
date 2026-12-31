"""Tes reproduksi & verifikasi Bug 22 (arti m_fuelRemainingLaps MFD & logika peringatan fuel)."""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.config import AlertsConfig
from app.engineer.alerts import AutoRadioEngine
from app.engineer.llm import GeminiEngineerLlm, MockEngineerLlm
from app.engineer.tools import EngineerToolbox
from app.parser.dispatcher import PacketDispatcher
from app.state.live_state import LiveState
from app.state.pipeline import TelemetryPipeline
from app.udp.recorder import iter_recorded_packets
from app.voice.queue import VoicePriority, VoiceQueue
from tools.synth_session import simulate_session


def _latest_real_recording() -> Path | None:
    rec_dir = REPO_ROOT / "recordings"
    if not rec_dir.exists():
        return None
    files = sorted(rec_dir.glob("*.bin"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0] if files else None


def _build_race_state() -> LiveState:
    sim = simulate_session(
        target_player_laps=1,
        tick_hz=20.0,
        num_active_cars=2,
        enable_safety_car=False,
        enable_pit_stop=False,
    )
    disp = PacketDispatcher(expected_format=2025)
    state = LiveState(packet_format=2025)
    for rec in sim.packets[:40]:
        pkt = disp.dispatch(rec.data)
        if pkt is not None:
            state.update(pkt, timestamp_ns=rec.timestamp_ns)
    return state


def test_bug22_race_mfd_delta_vs_practice_tank_semantics() -> None:
    state = _build_race_state()
    p = state.player_car
    assert p.status is not None and p.lap is not None

    cfg = AlertsConfig(fuel_laps_margin=0.25, fuel_low_cooldown_s=90.0)
    engine = AutoRadioEngine(config=cfg, voice_queue=VoiceQueue())
    toolbox = EngineerToolbox(state=state, alerts_config=cfg)
    mock_llm = MockEngineerLlm(toolbox=toolbox)
    gem_helper = GeminiEngineerLlm(api_key="dummy", model="gemini-3.5-flash-lite", toolbox=toolbox)

    # 1. Sesi Race 5 lap, Lap 1, m_fuelRemainingLaps = +2.56 (persis rekaman asli!)
    #    Dulu salah dikurangi laps_left (5) menjadi -2.44 -> false alarm fuel_low!
    state.session.session_type = 15
    state.session.total_laps = 5
    state.session.session_time = 20.0
    p.lap = replace(p.lap, current_lap_num=1, pit_status=0, result_status=2)
    p.status = replace(p.status, fuel_in_tank=13.7, fuel_remaining_laps=2.56)

    fuel_info = toolbox.get_fuel()
    assert fuel_info["is_mfd_delta"] is True
    assert fuel_info["margin_laps"] == pytest.approx(2.56, abs=0.02)
    assert fuel_info["estimated_tank_laps"] == pytest.approx(7.56, abs=0.05)
    assert [a for a in engine.process(state) if a.rule == "fuel_low"] == []
    ctx = gem_helper._build_live_context_prompt("sisa fuel berapa?")
    assert "margin_finis=+2.6L(surplus_aman)" in ctx
    assert "aman" in mock_llm.ask("sisa fuel gimana?").answer.lower()

    # 2. Sesi Race defisit (-0.3 lap di MFD) -> CRITICAL dengan kalimat jelas "defisit ... ke finis"
    state.session.session_time = 120.0
    p.lap = replace(p.lap, current_lap_num=3)
    p.status = replace(p.status, fuel_in_tank=4.7, fuel_remaining_laps=-0.3)
    alerts_def = [a for a in engine.process(state) if a.rule == "fuel_low"]
    assert len(alerts_def) == 1
    assert alerts_def[0].priority == VoicePriority.CRITICAL
    assert "defisit 0,3 lap ke finis" in alerts_def[0].text.lower()
    assert "lift and coast" in alerts_def[0].text.lower()
    assert "defisit" in mock_llm.ask("cek fuel").answer.lower()

    # 3. Sesi Race margin tipis positif (+0.18 < 0.25) -> INFO "Fuel tipis, margin plus ..."
    state.session.session_time = 220.0
    p.status = replace(p.status, fuel_in_tank=5.3, fuel_remaining_laps=0.18)
    alerts_thin = [a for a in engine.process(state) if a.rule == "fuel_low"]
    assert len(alerts_thin) == 1
    assert alerts_thin[0].priority == VoicePriority.INFO
    assert "margin plus 0,2 lap" in alerts_thin[0].text.lower()

    # 4. Sesi Practice (session_type=1, total_laps=0): m_fuelRemainingLaps adalah sisa tangki absolut
    state.session.session_type = 1
    state.session.total_laps = 0
    state.session.session_time = 320.0
    p.status = replace(p.status, fuel_in_tank=0.6, fuel_remaining_laps=0.35)
    prac_fuel = toolbox.get_fuel()
    assert prac_fuel["is_mfd_delta"] is False
    assert prac_fuel["margin_laps"] is None
    assert prac_fuel["estimated_tank_laps"] == pytest.approx(0.35, abs=0.02)
    alerts_prac = [a for a in engine.process(state) if a.rule == "fuel_low"]
    assert len(alerts_prac) == 1
    assert alerts_prac[0].priority == VoicePriority.CRITICAL
    assert "tangki sisa 0,3 lap" in alerts_prac[0].text.lower() or "tangki sisa 0,4 lap" in alerts_prac[0].text.lower()


def test_bug22_real_recording_zero_false_fuel_alerts_with_surplus_fuel() -> None:
    rec_path = _latest_real_recording()
    if rec_path is None:
        pytest.skip("Belum ada rekaman asli di recordings/*.bin")

    alerts_engine = AutoRadioEngine(config=AlertsConfig(), voice_queue=VoiceQueue())
    pipeline = TelemetryPipeline(expected_format=2025, alerts=alerts_engine)
    toolbox = EngineerToolbox(state=pipeline.state)
    fuel_alerts: list[str] = []
    lap_margins: dict[int, float] = {}

    orig_process = alerts_engine.process

    def _capture(state: LiveState, *, packet=None, session_reset: bool = False):  # type: ignore[no-untyped-def]
        res = orig_process(state, packet=packet, session_reset=session_reset)
        for a in res:
            if a.rule == "fuel_low":
                fuel_alerts.append(f"t={a.session_time}s L{a.lap_num}: {a.text}")
        return res

    alerts_engine.process = _capture  # type: ignore[method-assign]

    for rec in iter_recorded_packets(rec_path):
        pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)
        p = pipeline.state.player_car
        if p.status is not None and p.lap is not None and p.lap_num >= 1 and p.lap_num not in lap_margins:
            f_info = toolbox.get_fuel()
            if f_info.get("margin_laps") is not None:
                lap_margins[p.lap_num] = float(f_info["margin_laps"])

    # Pada rekaman balapan 5 lap, pemain punya surplus +2,56 s/d +2,63 lap sepanjang balapan
    assert fuel_alerts == [], f"Masih ada false fuel_low alert di rekaman asli: {fuel_alerts}"
    assert len(lap_margins) >= 5
    for lap_no, m_val in lap_margins.items():
        assert m_val > 2.0, f"Margin fuel lap {lap_no} salah dihitung: {m_val}"
