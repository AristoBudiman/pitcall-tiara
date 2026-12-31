"""Tes unit & integrasi Item 36:
- Pengelompokan tim/konstruktor (get_team, both_in_top10_teams)
- Waktu sektor, mini-sektor, dan top speed semua mobil (compare_with_car)
- Tren gap per lap (player_gap_trends)
- Siapa yang sudah pit, fastest lap, biggest mover, set ban/setup/Time Trial
- Ingatan percakapan 3 tanya-jawab terakhir di GeminiEngineerLlm.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.engineer.llm import GeminiEngineerLlm
from app.engineer.tools import EngineerToolbox
from app.state.pipeline import TelemetryPipeline
from app.udp.recorder import iter_recorded_packets


def _latest_real_recording() -> Path | None:
    rec_dir = REPO_ROOT / "recordings"
    if not rec_dir.exists():
        return None
    files = sorted(rec_dir.glob("*.bin"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0] if files else None


def test_bug36_conversation_memory_keeps_last_3_turns() -> None:
    from app.state.live_state import LiveState

    tb = EngineerToolbox(LiveState())
    llm = GeminiEngineerLlm(api_key="dummy", model="gemini-2.5-flash", toolbox=tb)
    llm.record_turn("Verstappen posisi berapa?", "Verstappen di P7.")
    llm.record_turn("Dia pakai ban apa?", "Verstappen pakai Soft, umur 3 lap.")
    llm.record_turn("Gap ke depan berapa?", "Gap ke depan 1,4 detik.")
    llm.record_turn("Lap lalu berapa?", "Lap lalu gap 1,8 detik, makin dekat.")

    hist = llm.conversation_history
    assert len(hist) == 3
    assert hist[0][0] == "Dia pakai ban apa?"
    assert hist[-1][0] == "Lap lalu berapa?"

    llm.clear_history()
    assert llm.conversation_history == []


def test_bug36_real_recording_teams_minisectors_trends_and_tools() -> None:
    rec_path = _latest_real_recording()
    if rec_path is None:
        pytest.skip("Belum ada rekaman asli di recordings/*.bin")

    pipeline = TelemetryPipeline(expected_format=2025)
    for rec in iter_recorded_packets(rec_path):
        pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)
        p = pipeline.state.player_car
        if p.lap_num == 3 and p.lap is not None and p.lap.lap_distance > 2000.0:
            break

    tb = EngineerToolbox(pipeline.state)
    st = tb.get_standings(top_n=24)
    assert st["available"] is True
    assert len(st["teams"]) >= 5
    assert st["fastest_lap"] is not None
    assert st["fastest_lap"]["lap_time_ms"] > 0

    mcl = tb.get_team("McLaren")
    assert mcl["available"] is True
    assert len(mcl["cars"]) == 2

    gaps = tb.get_gaps()
    assert gaps["prev_lap"] is not None
    assert gaps["gap_behind_trend"] in ("makin_dekat", "makin_jauh", "stabil")

    cmp_res = tb.compare_with_car("behind")
    assert cmp_res["available"] is True
    assert cmp_res["player_top_speed_kph"] > 200
    assert cmp_res["target_top_speed_kph"] > 200
    assert len(cmp_res["mini_sector_deltas_s"]) >= 3

    # Di sesi Race, get_time_trial harus jujur bilang tidak tersedia
    tt = tb.get_time_trial()
    assert tt["available"] is False
