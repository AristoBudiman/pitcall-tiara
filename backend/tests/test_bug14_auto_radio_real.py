"""Tes reproduksi & verifikasi Bug 14 (spam radio otomatis & suhu ban inner/histeresis/sustain)."""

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
from app.state.live_state import LiveState
from app.state.pipeline import TelemetryPipeline
from app.udp.recorder import iter_recorded_packets
from app.voice.queue import VoiceQueue
from tools.synth_session import simulate_session


def _latest_real_recording() -> Path | None:
    rec_dir = REPO_ROOT / "recordings"
    if not rec_dir.exists():
        return None
    files = sorted(rec_dir.glob("*.bin"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0] if files else None


def test_tyre_temp_uses_inner_hysteresis_sustain_and_cooldown() -> None:
    from app.parser.dispatcher import PacketDispatcher

    sim = simulate_session(target_player_laps=1, tick_hz=20.0, num_active_cars=2, enable_safety_car=False, enable_pit_stop=False)
    disp = PacketDispatcher(expected_format=2025)
    state = LiveState(packet_format=2025)
    for rec in sim.packets[:40]:
        pkt = disp.dispatch(rec.data)
        if pkt is not None:
            state.update(pkt, timestamp_ns=rec.timestamp_ns)

    cfg = AlertsConfig(
        tyre_temp_high_c=110.0,
        tyre_temp_hysteresis_c=5.0,
        tyre_temp_sustain_s=5.0,
        tyre_temp_cooldown_s=90.0,
    )
    engine = AutoRadioEngine(config=cfg, voice_queue=VoiceQueue())
    p = state.player_car
    assert p.telemetry is not None

    # 1. Lonjakan surface 148C tapi inner 103C -> TIDAK boleh memicu tyre_temp
    state.session.session_time = 20.0
    p.telemetry = replace(
        p.telemetry,
        tyres_surface_temperature=(148, 142, 145, 140),
        tyres_inner_temperature=(103, 100, 102, 99),
    )
    assert [a for a in engine.process(state) if a.rule == "tyre_temp"] == []
    state.session.session_time = 30.0
    assert [a for a in engine.process(state) if a.rule == "tyre_temp"] == []

    # 2. Inner naik >= 110C hanya 3 detik lalu turun -> belum sustain 5s, tidak memicu
    state.session.session_time = 35.0
    p.telemetry = replace(p.telemetry, tyres_inner_temperature=(111, 102, 101, 100))
    assert [a for a in engine.process(state) if a.rule == "tyre_temp"] == []
    state.session.session_time = 38.0
    assert [a for a in engine.process(state) if a.rule == "tyre_temp"] == []
    state.session.session_time = 39.0
    p.telemetry = replace(p.telemetry, tyres_inner_temperature=(104, 100, 100, 100))
    assert [a for a in engine.process(state) if a.rule == "tyre_temp"] == []

    # 3. Inner bertahan >= 110C selama 5+ detik pada timestamp non-bulat (186.556s) -> memicu 1x saja
    state.session.session_time = 181.500
    p.telemetry = replace(p.telemetry, tyres_inner_temperature=(112, 105, 104, 103))
    assert [a for a in engine.process(state) if a.rule == "tyre_temp"] == []
    state.session.session_time = 186.556
    fired = [a for a in engine.process(state) if a.rule == "tyre_temp"]
    assert len(fired) == 1

    # Paket lain di frame yang sama (186.556s) TIDAK boleh memicu spam (bug round(now_s, 2))
    for _ in range(5):
        assert [a for a in engine.process(state) if a.rule == "tyre_temp"] == []

    # 4. Histeresis: suhu turun ke 107C (di atas 110-5=105C) lalu naik lagi setelah 100s -> belum re-arm!
    state.session.session_time = 250.0
    p.telemetry = replace(p.telemetry, tyres_inner_temperature=(107, 100, 100, 100))
    assert [a for a in engine.process(state) if a.rule == "tyre_temp"] == []
    state.session.session_time = 290.0
    p.telemetry = replace(p.telemetry, tyres_inner_temperature=(113, 100, 100, 100))
    assert [a for a in engine.process(state) if a.rule == "tyre_temp"] == []
    state.session.session_time = 296.0
    assert [a for a in engine.process(state) if a.rule == "tyre_temp"] == []

    # 5. Turun di bawah 105C (re-arm) dan cooldown > 90s sudah lewat -> bisa memicu lagi setelah sustain 5s
    state.session.session_time = 300.0
    p.telemetry = replace(p.telemetry, tyres_inner_temperature=(102, 100, 100, 100))
    assert [a for a in engine.process(state) if a.rule == "tyre_temp"] == []
    state.session.session_time = 305.0
    p.telemetry = replace(p.telemetry, tyres_inner_temperature=(114, 100, 100, 100))
    assert [a for a in engine.process(state) if a.rule == "tyre_temp"] == []
    state.session.session_time = 310.5
    fired2 = [a for a in engine.process(state) if a.rule == "tyre_temp"]
    assert len(fired2) == 1


def test_bug14_real_recording_no_tyre_temp_or_burst_spam() -> None:
    rec_path = _latest_real_recording()
    if rec_path is None:
        pytest.skip("Belum ada rekaman asli di recordings/*.bin")

    alerts_engine = AutoRadioEngine(config=AlertsConfig(), voice_queue=VoiceQueue())
    pipeline = TelemetryPipeline(expected_format=2025, alerts=alerts_engine)
    emitted: list[tuple[str, float]] = []

    orig_process = alerts_engine.process

    def _capture(state: LiveState, *, packet=None, session_reset: bool = False):  # type: ignore[no-untyped-def]
        res = orig_process(state, packet=packet, session_reset=session_reset)
        for a in res:
            emitted.append((a.rule, a.session_time))
        return res

    alerts_engine.process = _capture  # type: ignore[method-assign]

    for rec in iter_recorded_packets(rec_path):
        pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)

    # 1. Tidak ada ledakan burst duplikat dalam < 5 detik untuk rule yang sama
    last_by_rule: dict[str, float] = {}
    for rule, t_s in emitted:
        if rule in last_by_rule and t_s >= last_by_rule[rule]:
            assert (t_s - last_by_rule[rule]) >= 5.0, (
                f"Spam burst pada rule '{rule}': t={last_by_rule[rule]}s lalu t={t_s}s"
            )
        last_by_rule[rule] = t_s

    # 2. Pada rekaman balapan (max inner 103C, walau surface sampai 148C), tyre_temp harus 0!
    tyre_temp_alerts = [t for r, t in emitted if r == "tyre_temp"]
    assert tyre_temp_alerts == []

    # 3. Konteks Race Engineer & get_tyres memakai suhu inner/carcass (bukan lonjakan surface)
    from app.engineer.llm import GeminiEngineerLlm
    from app.engineer.tools import EngineerToolbox

    tb = EngineerToolbox(state=pipeline.state)
    tyres_res = tb.get_tyres()
    assert "max_inner_temp_c" in tyres_res
    assert tyres_res["max_inner_temp_c"] <= 105
    llm = GeminiEngineerLlm(api_key="dummy", model="gemini-3.5-flash-lite", toolbox=tb)
    ctx = llm._build_live_context_prompt("gimana kondisi ban?")
    assert "suhu_inner=" in ctx
