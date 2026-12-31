"""Tes Fase 5: perbandingan 2 lap, delta berbasis jarak, dan mini-sektor via API."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.config import AppConfig
from app.main import create_app
from tools.synth_session import CornerMistake, simulate_session


def test_compare_laps_endpoint_and_mini_sectors(tmp_path: Path) -> None:
    db_path = tmp_path / "fase5.db"
    cfg = AppConfig()
    app = create_app(cfg, enable_udp=False, db_path=db_path)

    # Buat sesi sintetis 2 lap: lap 1 bersih, lap 2 rem telat di T3 & gas telat di T5
    sim = simulate_session(
        target_player_laps=2,
        tick_hz=20.0,
        enable_safety_car=False,
        enable_pit_stop=False,
        player_mistakes=(
            CornerMistake(corner_number=3, laps=(2,), late_brake_m=22.0, min_speed_delta_kph=-12.0),
            CornerMistake(corner_number=5, laps=(2,), late_throttle_m=25.0),
        ),
    )

    with TestClient(app) as client:
        pipeline = app.state.pipeline
        for rec in sim.packets:
            pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)

        laps_res = client.get("/api/laps")
        assert laps_res.status_code == 200
        laps = laps_res.json()
        assert len(laps) >= 2

        lap_a = laps[0]["id"]
        lap_b = laps[1]["id"]
        cmp_res = client.get(f"/api/laps/compare?lap_a={lap_a}&lap_b={lap_b}&mini_sector_m=75")
        assert cmp_res.status_code == 200
        data = cmp_res.json()

        assert data["lap_a"]["id"] == lap_a
        assert data["lap_b"]["id"] == lap_b
        n = len(data["distances"])
        assert n > 500
        assert len(data["delta_s"]) == n
        for ch in ("times_s", "speed", "throttle", "brake", "steer", "gear", "rpm", "x", "z"):
            assert len(data["a"][ch]) == n
            assert len(data["b"][ch]) == n

        # Karena lap 2 punya kesalahan di T3 & T5, delta akhir harus positif (lap B lebih lambat)
        assert data["delta_s"][-1] > 0.1

        # Mini-sektor harus terbagi rapi dan mengandung sektor 'slower' di sekitar T3 (~1310-1570 m)
        ms = data["mini_sectors"]
        assert len(ms) >= 20
        t3_sectors = [m for m in ms if m["start_m"] <= 1550 and m["end_m"] >= 1310]
        assert any(m["status"] == "slower" and m["delta_s"] > 0.02 for m in t3_sectors)
        for m in ms:
            assert m["status"] in ("faster", "slower", "neutral")
            assert len(m["points"]) >= 2


def test_lap_analysis_charts_no_horizontal_overflow_feedback_loop() -> None:
    """Reproduksi Bug 1: CSS Grid tanpa min-width:0 + ResizeObserver menyebabkan grafik uPlot melebar tak terbatas."""
    css = (REPO_ROOT / "frontend" / "src" / "index.css").read_text(encoding="utf-8")
    tsx = (
        REPO_ROOT / "frontend" / "src" / "components" / "SyncedTelemetryCharts.tsx"
    ).read_text(encoding="utf-8")

    # 1. CSS Grid (.panel-grid dan .card) harus punya min-width: 0 / minmax(0, 1fr) agar tidak melar mengikuti canvas
    assert "minmax(0, 1fr)" in css, ".panel-grid harus pakai grid-template-columns: minmax(0, 1fr)"
    assert ".card {\n" in css
    card_block = css.split(".card {", 1)[1].split("}", 1)[0]
    assert "min-width: 0" in card_block, ".card harus punya min-width: 0 agar grid item tidak overflow"

    uplot_stack_block = css.split(".uplot-stack {", 1)[1].split("}", 1)[0]
    assert "min-width: 0" in uplot_stack_block
    assert "max-width: 100%" in uplot_stack_block

    # 2. SyncedTelemetryCharts tidak boleh menghitung width = container.clientWidth - 4 (lebih besar dari inner box .uplot-panel)
    assert "container.clientWidth - 4" not in tsx
    assert "entry.contentRect.width - 4" not in tsx
    assert "lastWidth" in tsx or "prevWidth" in tsx

