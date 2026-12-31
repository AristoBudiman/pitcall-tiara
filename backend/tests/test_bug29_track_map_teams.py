"""Tes verifikasi Bug 29:
Tabel teamId & warna tim resmi format 2025 & 2026 dari spesifikasi resmi EA,
singkatan 3 huruf pembalap (driver_short), dan penandaan pemain + teammate di payload WebSocket.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.api.ws import build_live_snapshot
from app.state.live_state import TEAM_COLORS, TEAM_NAMES, driver_tla, team_color, team_name
from app.state.pipeline import TelemetryPipeline
from app.udp.recorder import iter_recorded_packets

_HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _latest_real_recording() -> Path | None:
    rec_dir = REPO_ROOT / "recordings"
    if not rec_dir.exists():
        return None
    files = sorted(rec_dir.glob("*.bin"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0] if files else None


def test_official_team_ids_2025_and_2026_have_names_and_valid_colors() -> None:
    # 10 tim F1 2025 (Data Output from F1 25 v3.pdf hal. 23)
    expected_2025 = {
        0: "Mercedes",
        1: "Ferrari",
        2: "Red Bull Racing",
        3: "Williams",
        4: "Aston Martin",
        5: "Alpine",
        6: "RB",
        7: "Haas",
        8: "McLaren",
        9: "Sauber",
    }
    for tid, name in expected_2025.items():
        assert TEAM_NAMES[tid] == name
        assert team_name(tid) == name
        assert _HEX_RE.match(TEAM_COLORS[tid])

    # 11 tim F1 2026 (Data Output from F1 25 2026 Season Pack v1.2 hal. 25)
    expected_2026 = {
        476: "Mercedes '26",
        477: "Ferrari '26",
        478: "Red Bull Racing '26",
        479: "Williams '26",
        480: "Aston Martin '26",
        481: "Alpine '26",
        482: "RB '26",
        483: "Haas '26",
        484: "McLaren '26",
        485: "Audi '26",
        486: "Cadillac '26",
    }
    for tid, name in expected_2026.items():
        assert TEAM_NAMES[tid] == name
        assert _HEX_RE.match(TEAM_COLORS[tid])

    # Semua entri TEAM_NAMES harus punya warna hex valid di TEAM_COLORS
    for tid in TEAM_NAMES:
        assert tid in TEAM_COLORS, f"team_id={tid} belum punya warna di TEAM_COLORS"
        assert _HEX_RE.match(team_color(tid))


def test_driver_tla_three_letter_codes() -> None:
    assert driver_tla("ANTONELLI") == "ANT"
    assert driver_tla("VERSTAPPEN") == "VER"
    assert driver_tla("Max Verstappen") == "VER"
    assert driver_tla("Andrea-Kimi Antonelli") == "ANT"
    assert driver_tla("Car 5", 4) == "C05"
    assert driver_tla("", 0) == "C01"


def test_ws_snapshot_exposes_team_colors_tla_and_teammate_on_real_recording() -> None:
    rec_path = _latest_real_recording()
    if rec_path is None:
        pytest.skip("Belum ada rekaman asli di recordings/*.bin")

    pipeline = TelemetryPipeline(expected_format=2025)
    for rec in iter_recorded_packets(rec_path):
        pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)
        if pipeline.state.player_car.lap_num >= 2 and pipeline.state.session.session_time >= 100.0:
            break

    snap = build_live_snapshot(pipeline.state)
    cars = snap["cars"]
    assert len(cars) >= 15

    players = [c for c in cars if c["is_player"]]
    teammates = [c for c in cars if c["is_teammate"]]
    assert len(players) == 1
    assert len(teammates) == 1
    assert players[0]["team_id"] == teammates[0]["team_id"]
    assert players[0]["team_color"] == teammates[0]["team_color"]

    for c in cars:
        assert _HEX_RE.match(c["team_color"])
        assert len(c["driver_short"]) == 3
        assert c["driver_short"].isupper()
