"""Tes reproduksi & verifikasi Bug 26:
Konteks engineer menyertakan klasemen lengkap semua mobil (posisi, nama, tim, gap ke pemain & leader,
kompon + umur ban, pit/DNF), identitas teammate, dan data lap eksplisit (lap_sekarang, total_lap, sisa_lap),
serta memahami sinonim pertanyaan lap dan teammate.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.engineer.llm import GeminiEngineerLlm, MockEngineerLlm
from app.engineer.prompts import enforce_radio_style
from app.engineer.tools import EngineerToolbox
from app.state.live_state import LiveState
from app.state.pipeline import TelemetryPipeline
from app.udp.recorder import iter_recorded_packets


def _latest_real_recording() -> Path | None:
    rec_dir = REPO_ROOT / "recordings"
    if not rec_dir.exists():
        return None
    files = sorted(rec_dir.glob("*.bin"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0] if files else None


def _load_state_at_time(rec_path: Path, target_time_s: float) -> LiveState:
    pipeline = TelemetryPipeline(expected_format=2025)
    for rec in iter_recorded_packets(rec_path):
        pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)
        if pipeline.state.player_car.lap_num >= 2 and float(pipeline.state.session.session_time) >= target_time_s:
            return pipeline.state
    return pipeline.state


def test_enforce_radio_style_preserves_top10_list() -> None:
    top10 = (
        "P1 Antonelli, P2 Norris, P3 Russell, P4 Hamilton, P5 Piastri, "
        "P6 Leclerc, P7 Verstappen, P8 Albon, P9 Sainz, P10 Tsunoda."
    )
    out = enforce_radio_style(top10, max_words=20)
    assert "P10 Tsunoda" in out


def test_bug26_full_standings_teammate_and_laps_on_real_recording() -> None:
    rec_path = _latest_real_recording()
    if rec_path is None:
        pytest.skip("Belum ada rekaman asli di recordings/*.bin")

    # Titik t=100s (L2/5, ANTONELLI P1, RUSSELL teammate P3, VERSTAPPEN P7 di luar Top 5)
    state = _load_state_at_time(rec_path, target_time_s=100.0)
    standings = state.standings
    assert len(standings) >= 15

    tm = state.player_teammate()
    assert tm is not None
    assert tm.team_id == state.player_car.team_id
    assert not tm.is_player

    tb = EngineerToolbox(state=state)
    st_res = tb.get_standings(24)
    assert st_res["available"] is True
    assert len(st_res["cars"]) == len(standings)
    assert st_res["teammate"] is not None
    assert st_res["teammate"]["driver_name"] == tm.driver_name
    for row in st_res["cars"]:
        assert "team_name" in row
        assert "gap_to_player_s" in row
        assert "gap_to_leader_s" in row
        assert "is_dnf" in row

    llm = GeminiEngineerLlm(api_key="dummy", model="gemini-3.5-flash-lite", toolbox=tb)
    ctx = llm._build_live_context_prompt("Verstappen posisi berapa?")
    assert "lap_sekarang=" in ctx
    assert "total_lap=" in ctx
    assert "sisa_lap=" in ctx
    assert f"teammate=P{tm.position} {tm.driver_name}" in ctx
    assert f"{tm.driver_name} [TEAMMATE]" in ctx
    assert "klasemen=[" in ctx

    # Semua 20 mobil (termasuk P6..P20 seperti VERSTAPPEN) harus ada di konteks!
    for c in standings:
        assert c.driver_name in ctx

    # Uji MockEngineerLlm untuk sinonim lap, top 10, dan teammate
    mock = MockEngineerLlm(tb, max_words=20)
    r_top10 = mock.ask("top 10 siapa aja?")
    assert f"p10 {standings[9].driver_name.lower()}" in r_top10.answer.lower()

    r_tm = mock.ask("teammate aku di mana?")
    assert tm.driver_name.lower() in r_tm.answer.lower()
    assert f"p{tm.position}" in r_tm.answer.lower()

    r_lap1 = mock.ask("berapa lap lagi?")
    r_lap2 = mock.ask("lap ke berapa sekarang?")
    assert f"lap {state.player_car.lap_num}" in r_lap1.answer.lower()
    assert f"lap {state.player_car.lap_num}" in r_lap2.answer.lower()
