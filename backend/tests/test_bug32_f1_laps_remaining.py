"""Tes reproduksi & verifikasi Bug 32:
Konvensi sisa lap F1: sisa lap termasuk lap yang sedang berjalan
(Lap 1/5 = 5 lap lagi, Lap 4/5 = 2 lap lagi, Lap 5/5 = 1 lap lagi / Last lap).
'Last lap' hanya boleh diucapkan saat lap terakhir benar-benar dimulai.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.config import load_config
from app.engineer.llm import GeminiEngineerLlm, MockEngineerLlm
from app.engineer.tools import EngineerToolbox
from app.state.live_state import f1_laps_remaining
from app.state.pipeline import TelemetryPipeline
from app.udp.recorder import iter_recorded_packets


def _latest_real_recording() -> Path | None:
    rec_dir = REPO_ROOT / "recordings"
    if not rec_dir.exists():
        return None
    files = sorted(rec_dir.glob("*.bin"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0] if files else None


def test_f1_laps_remaining_convention_all_laps() -> None:
    assert f1_laps_remaining(1, 5) == 5
    assert f1_laps_remaining(2, 5) == 4
    assert f1_laps_remaining(3, 5) == 3
    assert f1_laps_remaining(4, 5) == 2
    assert f1_laps_remaining(5, 5) == 1
    assert f1_laps_remaining(6, 5) == 0
    assert f1_laps_remaining(1, 0) is None


def test_bug32_real_recording_laps_1_to_5_context_and_mock() -> None:
    rec_path = _latest_real_recording()
    if rec_path is None:
        pytest.skip("Belum ada rekaman asli di recordings/*.bin")

    pipeline = TelemetryPipeline(expected_format=2025)
    tb = EngineerToolbox(state=pipeline.state)
    llm = GeminiEngineerLlm(api_key="dummy", model="gemini-3.5-flash-lite", toolbox=tb)
    mock = MockEngineerLlm(tb, max_words=20)

    checked_laps: dict[int, tuple[int | None, bool, str, str]] = {}
    for rec in iter_recorded_packets(rec_path):
        pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)
        st = pipeline.state
        lap_no = st.player_car.lap_num
        if 1 <= lap_no <= 5 and lap_no not in checked_laps and st.session.total_laps == 5 and st.player_car.lap_distance > 50:
            sess = tb.get_session_info()
            ctx = llm._build_live_context_prompt("berapa lap lagi?")
            ans = mock.ask("berapa lap lagi?").answer
            checked_laps[lap_no] = (sess["laps_remaining"], sess["is_last_lap"], ctx, ans)
            if len(checked_laps) == 5:
                break

    assert set(checked_laps.keys()) == {1, 2, 3, 4, 5}
    for lap_no in (1, 2, 3, 4):
        rem, is_last, ctx, ans = checked_laps[lap_no]
        assert rem == 5 - lap_no + 1
        assert is_last is False
        assert f"sisa_lap={rem}(termasuk_lap_ini,BUKAN_last_lap)" in ctx
        assert f"sisa {rem} lap" in ans.lower()
        assert "last lap" not in ans.lower()

    rem5, is_last5, ctx5, ans5 = checked_laps[5]
    assert rem5 == 1
    assert is_last5 is True
    assert "sisa_lap=1(LAST_LAP)" in ctx5
    assert "last lap" in ans5.lower()


def test_real_gemini_bug32_lap4_and_lap5_f1_convention() -> None:
    cfg = load_config()
    if not cfg.gemini_api_key.strip():
        pytest.skip("GEMINI_API_KEY tidak tersedia di .env")
    rec_path = _latest_real_recording()
    if rec_path is None:
        pytest.skip("Belum ada rekaman asli di recordings/*.bin")

    pipeline = TelemetryPipeline(expected_format=2025)
    tb = EngineerToolbox(state=pipeline.state, alerts_config=cfg.alerts)
    llm = GeminiEngineerLlm(
        api_key=cfg.gemini_api_key.strip(),
        model=cfg.engineer.model,
        fallback_models=cfg.engineer.fallback_models,
        toolbox=tb,
        max_words=cfg.engineer.max_words,
        max_output_tokens=cfg.engineer.max_output_tokens,
        thinking_level=cfg.engineer.thinking_level,
        timeout_s=cfg.engineer.timeout_s,
    )

    got_l4 = None
    got_l5 = None
    for rec in iter_recorded_packets(rec_path):
        pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)
        st = pipeline.state
        if st.session.total_laps == 5 and st.player_car.lap_distance > 100:
            if st.player_car.lap_num == 4 and got_l4 is None:
                got_l4 = llm.ask("berapa lap lagi?").answer
            elif st.player_car.lap_num == 5 and got_l5 is None:
                got_l5 = llm.ask("berapa lap lagi?").answer
                break

    assert got_l4 is not None and got_l5 is not None
    assert ("2" in got_l4 or "dua" in got_l4.lower()), f"Lap 4/5 harus bilang 2 lap lagi: {got_l4!r}"
    assert "last lap" not in got_l4.lower() and "lap terakhir" not in got_l4.lower(), f"Lap 4/5 tidak boleh bilang last lap: {got_l4!r}"
    assert ("last lap" in got_l5.lower() or "lap terakhir" in got_l5.lower() or "1" in got_l5), f"Lap 5/5 harus bilang last lap: {got_l5!r}"
