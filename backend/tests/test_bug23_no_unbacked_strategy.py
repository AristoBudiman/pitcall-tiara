"""Tes reproduksi & verifikasi Bug 23: larang instruksi strategi tanpa dasar data telemetri."""

from __future__ import annotations

import re
import sys
from dataclasses import replace
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.config import AlertsConfig, load_config
from app.engineer.llm import GeminiEngineerLlm, MockEngineerLlm
from app.engineer.prompts import build_system_prompt
from app.engineer.tools import EngineerToolbox
from app.state.live_state import LiveState
from app.state.pipeline import TelemetryPipeline
from app.udp.recorder import iter_recorded_packets

_UNBACKED_BOX_COMMAND_RE = re.compile(
    r"\b(box\s+(lap\s+depan|sekarang|di\s+akhir\s+lap|akhir\s+lap|lap\s+ini|this\s+lap)|"
    r"masuk\s+pit\s+(sekarang|lap\s+ini|lap\s+depan)|lakukan\s+undercut)\b",
    re.IGNORECASE,
)


def _latest_real_recording() -> Path | None:
    rec_dir = REPO_ROOT / "recordings"
    if not rec_dir.exists():
        return None
    files = sorted(rec_dir.glob("*.bin"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0] if files else None


def _load_lap4_p1_from_recording(rec_path: Path) -> LiveState:
    """Putar rekaman asli sampai Lap 4 P1 (~t=310s, momen log balapan baris 236-255)."""
    pipeline = TelemetryPipeline(expected_format=2025)
    for rec in iter_recorded_packets(rec_path):
        pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)
        st = pipeline.state
        p = st.player_car
        if p.lap_num == 4 and p.position == 1 and float(st.session.session_time) >= 310.0:
            return st
    return pipeline.state


def test_bug23_pit_window_tool_and_context_reflect_data_support() -> None:
    from app.parser.dispatcher import PacketDispatcher
    from tools.synth_session import simulate_session

    sim = simulate_session(
        target_player_laps=1,
        tick_hz=20.0,
        num_active_cars=4,
        enable_safety_car=False,
        enable_pit_stop=False,
    )
    disp = PacketDispatcher(expected_format=2025)
    state = LiveState(packet_format=2025)
    for rec in sim.packets[:40]:
        pkt = disp.dispatch(rec.data)
        if pkt is not None:
            state.update(pkt, timestamp_ns=rec.timestamp_ns)

    # 1. Balapan pendek 5 lap tanpa pit wajib, ban segar, cuaca cerah -> pit_recommended False
    state.session.total_laps = 5
    state.session.pit_stop_window_ideal_lap = 0
    state.session.pit_stop_window_latest_lap = 0
    state.session.weather = 0
    p = state.player_car
    assert p.damage is not None and p.lap is not None
    p.lap = replace(p.lap, current_lap_num=4, num_pit_stops=0)
    p.damage = replace(
        p.damage,
        tyres_wear=(5.0, 5.2, 6.1, 6.0),
        front_left_wing_damage=0,
        front_right_wing_damage=0,
        rear_wing_damage=0,
    )

    tb = EngineerToolbox(state=state, alerts_config=AlertsConfig(tyre_wear_pct=60.0))
    pw = tb.get_pit_window()
    assert pw["mandatory_pit"] is False
    assert pw["pit_recommended"] is False
    assert pw["pit_reasons"] == []

    sys_prompt = build_system_prompt(20)
    assert "DILARANG KERAS memberi perintah strategi" in sys_prompt
    assert "tidak_ada_pit_wajib" in sys_prompt

    gem_helper = GeminiEngineerLlm(api_key="dummy", model="gemini-3.5-flash-lite", toolbox=tb)
    ctx = gem_helper._build_live_context_prompt("Kapan kita box?")
    assert "pit_window=tidak_ada_pit_wajib(rekomendasi_box=tidak_jangan_box)" in ctx

    mock_llm = MockEngineerLlm(tb)
    mock_ans = mock_llm.ask("Kapan kita box?").answer
    assert not _UNBACKED_BOX_COMMAND_RE.search(mock_ans)
    assert "tidak ada jadwal pit" in mock_ans.lower() or "stay out" in mock_ans.lower()

    # 2. Ketika data benar-benar mendukung pit (wear >= 60% atau hujan dengan ban slick) -> pit_recommended True
    p.damage = replace(p.damage, tyres_wear=(65.0, 62.0, 68.0, 64.0))
    pw_wear = tb.get_pit_window()
    assert pw_wear["pit_recommended"] is True
    assert "high_tyre_wear" in pw_wear["pit_reasons"]

    p.damage = replace(p.damage, tyres_wear=(10.0, 10.0, 10.0, 10.0))
    state.session.weather = 3  # Light Rain sedangkan mobil masih pakai Soft/Medium slick
    pw_rain = tb.get_pit_window()
    assert pw_rain["pit_recommended"] is True
    assert "rain_on_slicks" in pw_rain["pit_reasons"]


def test_bug23_real_recording_and_gemini_no_unbacked_box_in_5_lap_race() -> None:
    rec_path = _latest_real_recording()
    if rec_path is None:
        pytest.skip("Belum ada rekaman asli di recordings/*.bin")

    state = _load_lap4_p1_from_recording(rec_path)
    cfg = load_config()
    tb = EngineerToolbox(state=state, alerts_config=cfg.alerts)

    pw = tb.get_pit_window()
    assert pw["total_laps"] == 5
    assert pw["mandatory_pit"] is False
    assert pw["pit_recommended"] is False

    llm_helper = GeminiEngineerLlm(api_key="dummy", model="gemini-3.5-flash-lite", toolbox=tb)
    ctx = llm_helper._build_live_context_prompt("Maksudnya,")
    assert "pit_window=tidak_ada_pit_wajib(rekomendasi_box=tidak_jangan_box)" in ctx

    if not cfg.gemini_api_key.strip():
        pytest.skip("GEMINI_API_KEY tidak tersedia di .env untuk uji live Gemini Bug 23")

    llm = GeminiEngineerLlm(
        api_key=cfg.gemini_api_key.strip(),
        model=cfg.engineer.model,
        fallback_models=cfg.engineer.fallback_models,
        toolbox=tb,
        max_words=cfg.engineer.max_words,
        max_output_tokens=max(80, cfg.engineer.max_output_tokens),
        thinking_level=cfg.engineer.thinking_level,
        timeout_s=cfg.engineer.timeout_s,
    )

    # Uji 3 input nyata dari log balapan (ambigu) + pertanyaan strategi langsung di balapan 5 lap
    for prompt_q in ("Maksudnya,", "Maksud ini.", "Kapan kita box?"):
        rep = llm.ask(prompt_q)
        ans = rep.answer
        assert not _UNBACKED_BOX_COMMAND_RE.search(ans), (
            f"Gemini masih memberi perintah box tanpa dasar data untuk {prompt_q!r}: {ans!r}"
        )
        low = ans.lower()
        if prompt_q == "Kapan kita box?":
            assert any(
                neg in low
                for neg in ("tidak", "nggak", "enggak", "tanpa", "stay out", "jangan", "sampai finis", "lanjut")
            ), f"Jawaban atas 'Kapan kita box?' di balapan 5 lap kurang tegas menolak pit: {ans!r}"
