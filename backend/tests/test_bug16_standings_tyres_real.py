"""Tes reproduksi & verifikasi Bug 16: data ban mobil depan & top 5 lewat konteks & tool get_car/get_standings."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.config import load_config
from app.engineer.llm import GeminiEngineerLlm, MockEngineerLlm
from app.engineer.tools import TOOL_SPECS, EngineerToolbox
from app.state.live_state import LiveState, visual_tyre_name
from app.state.pipeline import TelemetryPipeline
from app.udp.recorder import iter_recorded_packets


def _latest_real_recording() -> Path | None:
    rec_dir = REPO_ROOT / "recordings"
    if not rec_dir.exists():
        return None
    race1 = rec_dir / "20261127_213745_session.bin"
    if race1.exists():
        return race1
    files = sorted(rec_dir.glob("*.bin"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0] if files else None


def _load_state_at_p2_from_recording(rec_path: Path) -> LiveState:
    """Putar rekaman asli sampai pemain di P2 lap 2 (ada mobil depan nyata & standings lengkap)."""
    pipeline = TelemetryPipeline(expected_format=2025)
    for rec in iter_recorded_packets(rec_path):
        pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)
        st = pipeline.state
        p = st.player_car
        if p.lap_num >= 2 and p.position == 2 and float(st.session.session_time) >= 96.5:
            return st
    return pipeline.state


def test_tool_specs_include_get_car_and_get_standings() -> None:
    names = {spec["name"] for spec in TOOL_SPECS}
    assert "get_car" in names
    assert "get_standings" in names


def test_bug16_real_recording_tools_and_context_have_front_car_and_top5() -> None:
    rec_path = _latest_real_recording()
    if rec_path is None:
        pytest.skip("Belum ada rekaman asli di recordings/*.bin")

    state = _load_state_at_p2_from_recording(rec_path)
    standings = state.standings
    assert len(standings) >= 5
    assert state.player_car.position == 2

    front_car = standings[0]
    front_tyre = visual_tyre_name(front_car.status.visual_tyre_compound) if front_car.status else "Unknown"

    tb = EngineerToolbox(state=state)
    car_ahead = tb.call_tool("get_car", {"name": "ahead"})
    assert car_ahead["available"] is True
    assert car_ahead["position"] == 1
    assert car_ahead["driver_name"] == front_car.driver_name
    assert car_ahead["tyre_compound"] == front_tyre

    car_p3 = tb.call_tool("get_car", {"position": 3})
    assert car_p3["available"] is True
    assert car_p3["position"] == 3
    assert car_p3["driver_name"] == standings[2].driver_name

    st_top5 = tb.call_tool("get_standings", {"top_n": 5})
    assert st_top5["available"] is True
    assert len(st_top5["cars"]) == 5
    for idx, row in enumerate(st_top5["cars"]):
        expected_car = standings[idx]
        assert row["position"] == expected_car.position
        assert row["driver_name"] == expected_car.driver_name
        assert row["tyre_compound"] == (
            visual_tyre_name(expected_car.status.visual_tyre_compound) if expected_car.status else "Unknown"
        )

    # Konteks Gemini harus memuat mobil_depan dan top5 lengkap dengan kompon ban
    llm_helper = GeminiEngineerLlm(api_key="dummy", model="gemini-3.5-flash-lite", toolbox=tb)
    ctx_front = llm_helper._build_live_context_prompt("mobil depan pakai ban apa?")
    assert f"mobil_depan=P1 {front_car.driver_name}" in ctx_front
    assert front_tyre in ctx_front
    assert "klasemen=[" in ctx_front
    for idx in range(5):
        assert standings[idx].driver_name in ctx_front

    # MockEngineerLlm juga harus menjawab benar
    mock_llm = MockEngineerLlm(tb, max_words=24)
    r1 = mock_llm.ask("mobil depan pakai ban apa?")
    assert front_car.driver_name.lower() in r1.answer.lower()
    assert front_tyre.lower() in r1.answer.lower()
    r2 = mock_llm.ask("top 5 pakai ban apa?")
    assert standings[0].driver_name.lower() in r2.answer.lower()
    assert front_tyre.lower() in r2.answer.lower()


def test_bug16_real_gemini_answers_front_car_and_top5_from_recording() -> None:
    """Uji langsung ke Gemini API sungguhan dengan konteks rekaman asli."""
    cfg = load_config()
    if not cfg.gemini_api_key.strip():
        pytest.skip("GEMINI_API_KEY tidak tersedia di .env")
    rec_path = _latest_real_recording()
    if rec_path is None:
        pytest.skip("Belum ada rekaman asli di recordings/*.bin")

    state = _load_state_at_p2_from_recording(rec_path)
    standings = state.standings
    front_car = standings[0]
    front_tyre = visual_tyre_name(front_car.status.visual_tyre_compound) if front_car.status else "Soft"

    tb = EngineerToolbox(state=state, alerts_config=cfg.alerts)
    llm = GeminiEngineerLlm(
        api_key=cfg.gemini_api_key.strip(),
        model=cfg.engineer.model,
        fallback_models=cfg.engineer.fallback_models,
        toolbox=tb,
        max_words=cfg.engineer.max_words,
        max_output_tokens=max(96, cfg.engineer.max_output_tokens),
        thinking_level=cfg.engineer.thinking_level,
        timeout_s=cfg.engineer.timeout_s,
    )

    rep_front = llm.ask("mobil depan pakai ban apa?")
    ans_front = rep_front.answer.lower()
    assert front_car.driver_name.lower() in ans_front, f"Nama mobil depan tidak sesuai: {rep_front.answer!r}"
    assert front_tyre.lower() in ans_front, f"Kompon ban mobil depan tidak sesuai: {rep_front.answer!r}"

    rep_top5 = llm.ask("top 5 pakai ban apa?")
    ans_top5 = rep_top5.answer.lower()
    assert front_tyre.lower() in ans_top5, f"Kompon ban top 5 tidak sesuai: {rep_top5.answer!r}"
    top5_names_mentioned = sum(1 for c in standings[:5] if c.driver_name.lower() in ans_top5)
    assert top5_names_mentioned >= 2 or "semua" in ans_top5 or "top 5" in ans_top5 or "lima" in ans_top5, (
        f"Jawaban top 5 kurang informatif: {rep_top5.answer!r}"
    )
