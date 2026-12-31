"""Tes reproduksi & verifikasi Bug 27:
Engineer tidak boleh bingung identitas pemain vs mobil lain.
Konteks wajib menandai jelas PEMAIN(KAMU) (nama, tim, posisi) dan [KAMU] di klasemen,
serta jawaban tentang mobil lain harus menyebut nama mobil itu tanpa tertukar dengan pemain.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.engineer.llm import GeminiEngineerLlm, MockEngineerLlm
from app.engineer.prompts import build_system_prompt
from app.engineer.tools import EngineerToolbox
from app.state.live_state import LiveState, team_name
from app.state.pipeline import TelemetryPipeline
from app.udp.recorder import iter_recorded_packets


def _latest_real_recording() -> Path | None:
    rec_dir = REPO_ROOT / "recordings"
    if not rec_dir.exists():
        return None
    files = sorted(rec_dir.glob("*.bin"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0] if files else None


def _load_race2_state(rec_path: Path, target_time_s: float = 180.0) -> LiveState:
    pipeline = TelemetryPipeline(expected_format=2025)
    for rec in iter_recorded_packets(rec_path):
        pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)
        st = pipeline.state
        if st.player_car.lap_num >= 2 and float(st.session.session_time) >= target_time_s:
            return st
    return pipeline.state


def test_team_name_lookup_from_official_spec() -> None:
    assert team_name(0) == "Mercedes"
    assert team_name(1) == "Ferrari"
    assert team_name(2) == "Red Bull Racing"
    assert team_name(8) == "McLaren"
    assert team_name(485) == "Audi '26"
    assert team_name(486) == "Cadillac '26"


def test_system_prompt_enforces_player_identity_rules() -> None:
    prompt = build_system_prompt(20)
    assert "PEMAIN(KAMU)" in prompt
    assert "[KAMU]" in prompt
    assert "JANGAN PERNAH menukar" in prompt


def test_bug27_context_clearly_marks_player_vs_other_cars_on_real_recording() -> None:
    rec_path = _latest_real_recording()
    if rec_path is None:
        pytest.skip("Belum ada rekaman asli di recordings/*.bin")

    state = _load_race2_state(rec_path, target_time_s=100.0)
    p = state.player_car
    tb = EngineerToolbox(state=state)
    llm = GeminiEngineerLlm(api_key="dummy", model="gemini-3.5-flash-lite", toolbox=tb)

    ctx = llm._build_live_context_prompt("aku posisi berapa?")
    assert f"PEMAIN(KAMU)={p.driver_name}(P{p.position}" in ctx
    assert f"Tim={p.team_name}" in ctx
    assert f"{p.driver_name} [KAMU]" in ctx

    # Pastikan tidak ada mobil lain yang ditandai [KAMU]
    assert ctx.count("[KAMU]") == 1

    # MockEngineerLlm menjawab posisi pemain dengan jelas
    mock = MockEngineerLlm(tb, max_words=20)
    rep = mock.ask("aku posisi berapa?")
    assert f"p{p.position}" in rep.answer.lower()
    assert "kamu" in rep.answer.lower()
