"""Tes Fase 6: Pelatih AI ('drives with you') dengan sesi sintetis berkesalahan terukur."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.coach.cues import CoachEngine
from app.config import AppConfig, CoachConfig, load_config
from app.main import create_app
from app.state.pipeline import TelemetryPipeline
from app.store.db import TelemetryStore
from app.voice.queue import VoicePriority, VoiceQueue
from tools.synth_session import DEFAULT_CORNERS, CornerMistake, DrivingNoise, simulate_session


def test_coach_detects_t3_late_brake_and_t5_late_throttle_cues(tmp_path: Path) -> None:
    """Sesi sintetis: Lap 1 bersih (acuan), Lap 2 rem telat T3 & gas telat T5, Lap 3 aba-aba keluar tepat sasaran."""
    store = TelemetryStore(tmp_path / "coach_mistakes.db")
    store.init_db()
    vq = VoiceQueue()
    # quiet_gap_s=0.0 agar battle dengan AI di grid sintetis tidak meredam tes utama ini
    coach = CoachEngine(
        store=store,
        config=CoachConfig(
            enabled=True,
            min_time_loss_s=0.05,
            cue_lead_m=250.0,
            quiet_gap_s=0.0,
            reference="best",
            min_consistent_laps=1,
            exclude_race_lap1_reference=False,
        ),
        voice_queue=vq,
    )
    pipeline = TelemetryPipeline(store=store, coach=coach)

    sim = simulate_session(
        target_player_laps=3,
        tick_hz=20.0,
        num_active_cars=1,  # solo agar fokus menguji pemicu aba-aba tanpa gangguan battle
        enable_safety_car=False,
        enable_pit_stop=False,
        player_mistakes=(
            CornerMistake(corner_number=3, laps=(2,), late_brake_m=22.0, min_speed_delta_kph=-12.0),
            CornerMistake(corner_number=5, laps=(2,), late_throttle_m=25.0),
        ),
    )

    live_deltas_lap2: list[float] = []
    lap2_summary_captured = None
    lap2_metrics_captured = None

    for rec in sim.packets:
        upd = pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)
        if pipeline.state.player_car.lap_num == 2 and pipeline.state.live_delta_s is not None:
            live_deltas_lap2.append(pipeline.state.live_delta_s)
        if upd is not None and upd.completed_lap is not None and upd.completed_lap.lap_number == 2:
            lap2_summary_captured = list(coach.last_lap_summary)
            lap2_metrics_captured = list(coach.last_lap_metrics)

    # 1. Delta live berbasis jarak harus terhitung pada lap 2 dan bernilai positif di akhir lap
    assert len(live_deltas_lap2) > 20
    assert max(live_deltas_lap2) > 0.1

    # 2. Metrik tikungan lap 2: T3 rem telat & time loss > 0.05; T5 gas telat & time loss > 0.05
    assert lap2_metrics_captured is not None
    by_num = {m.corner_number: m for m in lap2_metrics_captured}
    assert 3 in by_num and 5 in by_num

    t3 = by_num[3]
    assert t3.brake_delta_m is not None and t3.brake_delta_m >= 10.0
    assert t3.brake_peak > 0.5
    assert t3.min_speed_delta_kph < -5.0
    assert t3.min_gear >= 1
    assert t3.exit_speed_kph > 0.0
    assert t3.time_loss_s >= 0.05

    t5 = by_num[5]
    assert t5.throttle_delta_m is not None and t5.throttle_delta_m >= 10.0
    assert t5.time_loss_s >= 0.05

    # 3. Ringkasan setelah lap 2: maksimal 3 tikungan terburuk, T3 & T5 masuk di dalamnya
    assert lap2_summary_captured is not None
    assert 1 <= len(lap2_summary_captured) <= 3
    worst_nums = {m.corner_number for m in lap2_summary_captured}
    assert 3 in worst_nums
    assert 5 in worst_nums

    # 4. Aba-aba pada Lap 3: hanya T3 & T5 yang muncul (tes negatif untuk T1, T2, T4, T6), <= 1 per tikungan
    lap3_cues = [c for c in coach.cue_history if c.delivered_lap == 3]
    cues_by_corner = {c.corner_number: c for c in lap3_cues}
    assert set(cues_by_corner.keys()) == {3, 5}
    assert len(lap3_cues) == 2
    # Pastikan tidak ada duplikat tikungan di lap 3 (<= 1 aba-aba/tikungan)
    assert len([c for c in lap3_cues if c.corner_number == 3]) == 1
    assert len([c for c in lap3_cues if c.corner_number == 5]) == 1

    cue_t3 = cues_by_corner[3]
    assert cue_t3.reason == "late_brake"
    assert "T3" in cue_t3.text and "brake" in cue_t3.text.lower() and "awal" in cue_t3.text.lower()
    assert len(cue_t3.text.split()) <= 12
    assert cue_t3.delivered_at_distance_m is not None
    assert cue_t3.delivered_at_distance_m < DEFAULT_CORNERS[2].brake_start_m

    cue_t5 = cues_by_corner[5]
    assert cue_t5.reason == "late_throttle"
    assert "T5" in cue_t5.text and "throttle" in cue_t5.text.lower() and "awal" in cue_t5.text.lower()
    assert len(cue_t5.text.split()) <= 12
    assert cue_t5.delivered_at_distance_m is not None
    assert cue_t5.delivered_at_distance_m < DEFAULT_CORNERS[4].brake_start_m

    # 5. Semua aba-aba masuk ke VoiceQueue dengan prioritas COACH
    queued_texts = []
    while True:
        msg = vq.pop_next()
        if msg is None:
            break
        assert msg.priority == VoicePriority.COACH
        queued_texts.append(msg.text)
    assert cue_t3.text in queued_texts
    assert cue_t5.text in queued_texts

    store.close()


def test_coach_stays_quiet_during_safety_car_battle_and_engineer(tmp_path: Path) -> None:
    """Pelatih harus diam saat Safety Car, battle (gap < quiet_gap_s), atau engineer sedang bicara."""
    store = TelemetryStore(tmp_path / "coach_quiet.db")
    store.init_db()
    vq = VoiceQueue()
    coach = CoachEngine(
        store=store,
        config=CoachConfig(enabled=True, min_time_loss_s=0.05, cue_lead_m=250.0, quiet_gap_s=1.0),
        voice_queue=vq,
    )
    pipeline = TelemetryPipeline(store=store, coach=coach)

    # Sesi solo dengan Safety Car aktif di lap 3 (18%-45% lap, mencakup jendela pemicu T3)
    sim = simulate_session(
        target_player_laps=3,
        tick_hz=20.0,
        num_active_cars=1,
        enable_safety_car=True,
        safety_car_lap=3,
        enable_pit_stop=False,
        player_mistakes=(
            CornerMistake(corner_number=3, laps=(2,), late_brake_m=22.0, min_speed_delta_kph=-12.0),
        ),
    )

    sc_seen_in_lap3 = False
    cues_sent_during_sc: list[object] = []
    for rec in sim.packets:
        prev_cue_count = len(coach.cue_history)
        prev_vq_count = vq.pending_count()
        pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)
        state = pipeline.state
        if state.player_car.lap_num == 3 and state.session.safety_car_status != 0:
            sc_seen_in_lap3 = True
            if len(coach.cue_history) > prev_cue_count or vq.pending_count() > prev_vq_count:
                cues_sent_during_sc.append((state.player_car.lap_distance, list(coach.cue_history)))

    assert sc_seen_in_lap3 is True
    assert cues_sent_during_sc == []
    # T3 (brake_start=1310 m, trigger=1060 m) berada di dalam jendela SC lap 3 (540..1350 m)
    # sehingga tidak boleh ada aba-aba T3 yang dikirim pada lap 3 selama SC aktif.
    lap3_t3_cues = [c for c in coach.cue_history if c.delivered_lap == 3 and c.corner_number == 3]
    assert lap3_t3_cues == []

    # Cek langsung metode quiet_reason untuk semua kondisi
    state = pipeline.state
    state.session.safety_car_status = 1
    assert coach.quiet_reason(state) == "safety_car"

    state.session.safety_car_status = 0
    vq.is_engineer_speaking = True
    assert coach.quiet_reason(state) == "engineer_speaking"

    vq.is_engineer_speaking = False
    coach.update_config(enabled=False)
    assert coach.quiet_reason(state) == "disabled"

    # Uji battle gap < 1.0 s
    coach.update_config(enabled=True, quiet_gap_s=1.0)
    if state.player_car.lap is not None:
        # Buat salinan lap dengan posisi P2 dan gap depan 400 ms (< 1.0 s)
        from dataclasses import replace

        state.player_car.lap = replace(
            state.player_car.lap,
            car_position=2,
            pit_status=0,
            delta_to_car_in_front_minutes_part=0,
            delta_to_car_in_front_ms_part=400,
        )
        assert coach.quiet_reason(state) == "battle"

    store.close()


def test_coach_api_and_ws_snapshot(tmp_path: Path) -> None:
    """Pastikan /api/coach/status, PATCH /api/coach/config, /api/coach/analyze/{id}, dan /ws/live bekerja."""
    cfg = AppConfig(coach=CoachConfig(enabled=True, quiet_gap_s=0.0, min_time_loss_s=0.05))
    app = create_app(cfg, enable_udp=False, db_path=tmp_path / "coach_api.db", ws_hz=40.0)

    sim = simulate_session(
        target_player_laps=3,
        tick_hz=20.0,
        num_active_cars=1,
        enable_safety_car=False,
        enable_pit_stop=False,
        player_mistakes=(
            CornerMistake(corner_number=3, laps=(3,), late_brake_m=22.0, min_speed_delta_kph=-12.0),
        ),
    )

    with TestClient(app) as client:
        for rec in sim.packets:
            app.state.pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)

        st = client.get("/api/coach/status")
        assert st.status_code == 200
        body = st.json()
        assert body["enabled"] is True
        assert body["reference"] is not None
        assert len(body["corners"]) == len(DEFAULT_CORNERS)
        assert len(body["worst_corners"]) >= 1

        # Ubah mode ke ideal lewat PATCH
        patched = client.patch("/api/coach/config", json={"reference": "ideal", "min_time_loss_s": 0.08})
        assert patched.status_code == 200
        assert patched.json()["reference_mode"] == "ideal"
        assert patched.json()["min_time_loss_s"] == 0.08

        # Analisis lap 3 (yang punya kesalahan T3) terhadap best lap (lap 2) lewat endpoint REST
        laps = client.get("/api/laps").json()
        lap3_id = laps[2]["id"]
        ana = client.get(f"/api/coach/analyze/{lap3_id}?mode=best")
        assert ana.status_code == 200
        ana_data = ana.json()
        assert len(ana_data["corner_metrics"]) == len(DEFAULT_CORNERS)
        assert len(ana_data["worst_corners"]) >= 1
        assert ana_data["worst_corners"][0]["corner_number"] == 3

        # WebSocket /ws/live menyertakan snapshot coach
        with client.websocket_connect("/ws/live") as ws:
            snap = ws.receive_json()
            assert "coach" in snap and snap["coach"] is not None
            assert snap["coach"]["reference_mode"] == "ideal"


def test_coach_robust_to_realistic_lap_noise(tmp_path: Path) -> None:
    """Variasi acak realistis per lap (rem +-3 m, min speed +-2 kph, throttle +-3 m) tidak boleh membanjiri aba-aba."""
    base_cfg = load_config().coach
    noise = DrivingNoise(brake_m=3.0, min_speed_kph=2.0, throttle_m=3.0, seed=42)

    # Skenario A: tanpa kesalahan sengaja, maksimal 1 aba-aba per lap
    store_clean = TelemetryStore(tmp_path / "coach_noise_clean.db")
    store_clean.init_db()
    coach_clean = CoachEngine(
        store=store_clean,
        config=CoachConfig(
            enabled=base_cfg.enabled,
            min_time_loss_s=base_cfg.min_time_loss_s,
            cue_lead_m=base_cfg.cue_lead_m,
            quiet_gap_s=0.0,
            reference=base_cfg.reference,
        ),
        voice_queue=VoiceQueue(),
    )
    pipe_clean = TelemetryPipeline(store=store_clean, coach=coach_clean)
    sim_clean = simulate_session(
        target_player_laps=4,
        tick_hz=20.0,
        num_active_cars=1,
        enable_safety_car=False,
        enable_pit_stop=False,
        driving_noise=noise,
    )
    for rec in sim_clean.packets:
        pipe_clean.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)

    for lap_num in (2, 3, 4):
        cues_in_lap = [c for c in coach_clean.cue_history if c.delivered_lap == lap_num]
        assert len(cues_in_lap) <= 1, (
            f"Lap {lap_num} memicu {len(cues_in_lap)} aba-aba karena noise: "
            f"{[(c.corner_number, c.time_loss_s, c.text) for c in cues_in_lap]}"
        )
    store_clean.close()

    # Skenario B: dengan noise yang sama + kesalahan nyata T3 di lap 2, aba-aba T3 tetap muncul di lap 3
    store_err = TelemetryStore(tmp_path / "coach_noise_t3.db")
    store_err.init_db()
    coach_err = CoachEngine(
        store=store_err,
        config=CoachConfig(
            enabled=base_cfg.enabled,
            min_time_loss_s=base_cfg.min_time_loss_s,
            cue_lead_m=base_cfg.cue_lead_m,
            quiet_gap_s=0.0,
            reference=base_cfg.reference,
            min_consistent_laps=1,
            exclude_race_lap1_reference=False,
        ),
        voice_queue=VoiceQueue(),
    )
    pipe_err = TelemetryPipeline(store=store_err, coach=coach_err)
    sim_err = simulate_session(
        target_player_laps=3,
        tick_hz=20.0,
        num_active_cars=1,
        enable_safety_car=False,
        enable_pit_stop=False,
        driving_noise=noise,
        player_mistakes=(
            CornerMistake(corner_number=3, laps=(2,), late_brake_m=22.0, min_speed_delta_kph=-12.0),
        ),
    )
    for rec in sim_err.packets:
        pipe_err.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)

    t3_lap3 = [c for c in coach_err.cue_history if c.delivered_lap == 3 and c.corner_number == 3]
    assert len(t3_lap3) == 1
    assert t3_lap3[0].reason == "late_brake"
    store_err.close()
