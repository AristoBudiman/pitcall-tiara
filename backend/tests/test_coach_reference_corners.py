"""Tes Fase 6 (bagian 1): lap acuan best/ideal dan deteksi tikungan otomatis + API edit."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.coach.corners import detect_corners
from app.coach.reference import build_ideal_trace, resolve_reference_lap
from app.config import AppConfig
from app.main import create_app
from app.state.pipeline import TelemetryPipeline
from app.store.db import TelemetryStore
from tools.synth_session import DEFAULT_CORNERS, CornerMistake, simulate_session


def test_reference_best_and_ideal_lap(tmp_path: Path) -> None:
    store = TelemetryStore(tmp_path / "ref.db")
    store.init_db()
    pipeline = TelemetryPipeline(store=store)

    # Lap 1: lambat di T1, cepat di T5. Lap 2: cepat di T1, lambat di T5.
    # Maka lap ideal harus lebih cepat daripada kedua lap individu!
    sim = simulate_session(
        target_player_laps=2,
        tick_hz=20.0,
        enable_safety_car=False,
        enable_pit_stop=False,
        player_mistakes=(
            CornerMistake(corner_number=1, laps=(1,), late_brake_m=25.0, min_speed_delta_kph=-18.0),
            CornerMistake(corner_number=5, laps=(2,), late_brake_m=25.0, min_speed_delta_kph=-18.0),
        ),
    )
    for rec in sim.packets:
        pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)

    laps = store.list_laps(valid_only=True)
    assert len(laps) == 2
    track_id = int(laps[0]["track_id"])
    team_id = int(laps[0]["team_id"])
    formula = int(laps[0]["formula"])

    best_ref = resolve_reference_lap(store, track_id=track_id, team_id=team_id, formula=formula, mode="best")
    assert best_ref is not None
    assert best_ref.mode == "best"
    assert best_ref.lap_time_ms == min(int(l["lap_time_ms"]) for l in laps)

    ideal_ref = resolve_reference_lap(store, track_id=track_id, team_id=team_id, formula=formula, mode="ideal")
    assert ideal_ref is not None
    assert ideal_ref.mode == "ideal"
    assert len(ideal_ref.source_lap_ids) == 2

    # Waktu trace ideal harus lebih cepat daripada masing-masing trace lap
    t1 = store.get_lap_trace(int(laps[0]["id"]))
    t2 = store.get_lap_trace(int(laps[1]["id"]))
    assert t1 is not None and t2 is not None
    best_trace_ms = min(
        round((t1.times_s[-1] - t1.times_s[0]) * 1000.0),
        round((t2.times_s[-1] - t2.times_s[0]) * 1000.0),
    )
    _, ideal_ms = build_ideal_trace([t1, t2], mini_sector_m=75.0)
    assert ideal_ms < best_trace_ms

    store.close()


def test_corner_detection_and_api_edit(tmp_path: Path) -> None:
    app = create_app(AppConfig(), enable_udp=False, db_path=tmp_path / "corners.db")
    sim = simulate_session(
        target_player_laps=1,
        tick_hz=20.0,
        enable_safety_car=False,
        enable_pit_stop=False,
    )

    with TestClient(app) as client:
        for rec in sim.packets:
            app.state.pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)

        laps = client.get("/api/laps").json()
        assert len(laps) == 1
        track_id = int(laps[0]["track_id"])

        # Deteksi langsung dari trace
        trace = app.state.store.get_lap_trace(int(laps[0]["id"]))
        assert trace is not None
        detected = detect_corners(trace)
        assert len(detected) == len(DEFAULT_CORNERS)
        for det, spec in zip(detected, DEFAULT_CORNERS, strict=True):
            assert abs(det.brake_start_m - spec.brake_start_m) <= 25.0
            assert abs(det.apex_m - spec.apex_m) <= 30.0
            assert abs(det.throttle_on_m - spec.throttle_on_m) <= 30.0

        # Deteksi & simpan lewat API
        res_det = client.post(f"/api/tracks/{track_id}/corners/detect")
        assert res_det.status_code == 200
        saved = res_det.json()
        assert len(saved) == len(DEFAULT_CORNERS)

        # Edit lewat API PUT
        saved[2]["name"] = "T3 Hairpin"
        saved[2]["brake_start_m"] = 1300.0
        res_put = client.put(f"/api/tracks/{track_id}/corners", json=saved)
        assert res_put.status_code == 200
        updated = res_put.json()
        assert updated[2]["name"] == "T3 Hairpin"
        assert updated[2]["brake_start_m"] == 1300.0
