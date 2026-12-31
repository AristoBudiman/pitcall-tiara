"""Tes reproduksi & verifikasi menyeluruh Bug 15 (gap depan/belakang & DRS terhadap rekaman asli)."""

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
from app.engineer.tools import EngineerToolbox
from app.parser.dispatcher import PacketDispatcher
from app.state.live_state import LiveState, _decode_delta_ms
from app.state.pipeline import TelemetryPipeline
from app.udp.recorder import iter_recorded_packets
from app.voice.queue import VoiceQueue
from tools.synth_session import simulate_session


def _latest_real_recording() -> Path | None:
    rec_dir = REPO_ROOT / "recordings"
    if not rec_dir.exists():
        return None
    race1 = rec_dir / "20261127_213745_session.bin"
    if race1.exists():
        return race1
    files = sorted(rec_dir.glob("*.bin"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0] if files else None


def test_decode_delta_ms_minutes_part_and_underflow_protection() -> None:
    # Gabungan normal minutes_part * 60_000 + ms_part
    assert _decode_delta_ms(0, 918) == 918
    assert _decode_delta_ms(1, 15_200) == 75_200
    assert _decode_delta_ms(2, 500) == 120_500

    # Proteksi underflow uint16 (t=11.563s di rekaman asli: 0m + 65509ms = -27ms -> 0ms)
    assert _decode_delta_ms(0, 65_509) == 0
    assert _decode_delta_ms(0, 65_473) == 0
    # Proteksi wrap uint8 minutes_part (255)
    assert _decode_delta_ms(255, 65_500) == 0


def test_gap_between_ms_resists_stale_overtake_delta_and_handles_multiminute() -> None:
    sim = simulate_session(
        target_player_laps=1,
        tick_hz=20.0,
        num_active_cars=3,
        enable_safety_car=False,
        enable_pit_stop=False,
    )
    disp = PacketDispatcher(expected_format=2025)
    state = LiveState(packet_format=2025)
    for rec in sim.packets[:40]:
        pkt = disp.dispatch(rec.data)
        if pkt is not None:
            state.update(pkt, timestamp_ns=rec.timestamp_ns)

    p = state.player_car
    others = [c for c in state.standings if not c.is_player]
    ver = others[0]
    assert p.lap is not None and ver.lap is not None

    # 1. Simulasi persis glitch t=391.046s: P1 pemain, P2 Verstappen 527m di belakang (~9.875s),
    #    tapi delta_to_car_in_front masih stale 22ms dari overtake sebelumnya.
    p.lap = replace(
        p.lap,
        car_position=1,
        current_lap_num=5,
        total_distance=23021.9,
        delta_to_car_in_front_minutes_part=0,
        delta_to_car_in_front_ms_part=0,
        delta_to_race_leader_minutes_part=0,
        delta_to_race_leader_ms_part=0,
    )
    ver.lap = replace(
        ver.lap,
        car_position=2,
        current_lap_num=5,
        total_distance=22495.0,
        delta_to_car_in_front_minutes_part=0,
        delta_to_car_in_front_ms_part=22,
        delta_to_race_leader_minutes_part=0,
        delta_to_race_leader_ms_part=9875,
    )

    gap_ms = state.gap_between_ms(p, ver)
    assert gap_ms == 9875

    tb = EngineerToolbox(state=state)
    gaps = tb.get_gaps()
    assert gaps["gap_behind_s"] == pytest.approx(9.88, abs=0.02)
    assert gaps["rival_in_drs_behind"] is False

    # 2. Gap > 1 menit (1m + 12340ms = 72.34s) digabung dengan benar
    ver.lap = replace(
        ver.lap,
        total_distance=18800.0,
        delta_to_car_in_front_minutes_part=1,
        delta_to_car_in_front_ms_part=12_340,
        delta_to_race_leader_minutes_part=1,
        delta_to_race_leader_ms_part=12_340,
    )
    assert state.gap_between_ms(p, ver) == 72_340
    assert tb.get_gaps()["gap_behind_s"] == pytest.approx(72.34, abs=0.02)


def test_bug15_real_recording_gaps_match_leader_deltas_and_drs_alerts_are_genuine() -> None:
    rec_path = _latest_real_recording()
    if rec_path is None:
        pytest.skip("Belum ada rekaman asli di recordings/*.bin")

    alerts_engine = AutoRadioEngine(config=AlertsConfig(), voice_queue=VoiceQueue())
    pipeline = TelemetryPipeline(expected_format=2025, alerts=alerts_engine)
    toolbox = EngineerToolbox(state=pipeline.state)
    drs_alerts: list[tuple[str, float, float, float]] = []
    glitch_window_gaps_s: list[float] = []
    leader_crosschecks: list[tuple[float, float, float]] = []
    next_check_t = 90.0

    orig_process = alerts_engine.process

    def _capture(state: LiveState, *, packet=None, session_reset: bool = False):  # type: ignore[no-untyped-def]
        res = orig_process(state, packet=packet, session_reset=session_reset)
        for a in res:
            if a.rule in ("drs_ahead", "drs_behind"):
                p_car = state.player_car
                rg = state.player_race_gaps()
                rival = rg["ahead_car"] if a.rule == "drs_ahead" else rg["behind_car"]
                dist_m = abs(p_car.total_distance - rival.total_distance) if rival is not None else 0.0
                drs_alerts.append((a.rule, a.session_time, float(a.details.get("gap_s", 0.0)), dist_m))
        return res

    alerts_engine.process = _capture  # type: ignore[method-assign]

    for rec in iter_recorded_packets(rec_path):
        pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)
        st = pipeline.state
        t = float(st.session.session_time)
        p = st.player_car

        # Cek jendela glitch overtake Lap 5 (t=391.04..391.12s)
        if 391.04 <= t <= 391.12 and p.position == 1:
            standings = st.standings
            if len(standings) >= 2:
                gap_ms = st.gap_between_ms(standings[0], standings[1])
                if gap_ms is not None:
                    glitch_window_gaps_s.append(gap_ms / 1000.0)

        # Cocokkan gap aplikasi terhadap selisih delta_to_race_leader di beberapa titik balapan
        if p.lap_num >= 2 and p.position == 1 and t >= next_check_t:
            standings = st.standings
            if len(standings) >= 2 and standings[1].gap_to_leader_ms > 0:
                app_behind = toolbox.get_gaps()["gap_behind_s"]
                recalc_leader_s = standings[1].gap_to_leader_ms / 1000.0
                if app_behind is not None:
                    leader_crosschecks.append((t, float(app_behind), recalc_leader_s))
                    next_check_t = t + 45.0

    # 1. Jendela glitch overtake Lap 5 harus terbaca ~9,88 detik (bukan < 1s)
    assert glitch_window_gaps_s, "Titik t=391.04..391.12s tidak ditemukan pada rekaman"
    assert min(glitch_window_gaps_s) > 8.0, f"Gap terhitung salah saat glitch: {glitch_window_gaps_s}"

    # 2. Seluruh titik pemeriksaan saat P1 cocok presisi dengan selisih waktu ke race leader
    assert len(leader_crosschecks) >= 4
    for t_s, app_s, ldr_s in leader_crosschecks:
        assert abs(app_s - ldr_s) <= 0.15, f"Gap aplikasi meleset di t={t_s:.2f}s: app={app_s}s vs leader={ldr_s}s"

    # 3. Semua alert DRS hanya muncul saat jarak nyata benar-benar dekat (< 115 m) dan t < 250s (Lap 2 - awal Lap 3)
    assert len(drs_alerts) >= 4
    for rule, t_s, gap_s, dist_m in drs_alerts:
        assert t_s < 250.0, f"Alert {rule} palsu muncul di lap akhir t={t_s}s (gap={gap_s}s)"
        assert 0.0 < gap_s <= 1.05, f"Gap DRS di luar batas 1 detik: {gap_s}s"
        assert dist_m < 115.0, f"Jarak fisik terlalu jauh untuk DRS ({dist_m:.1f}m) pada {rule} t={t_s}s"
