"""Tes reproduksi & verifikasi Bug 28 (serta uji live Gemini untuk Bug 26–28):
- Hanya jawab "Ulangi pesan, suara tidak jelas." jika audio benar-benar tidak terdengar.
- Jika pertanyaan jelas tetapi data tidak tersedia, katakan datanya tidak ada (bukan suara tidak jelas).
- Verifikasi 7 pertanyaan wajib pada konteks rekaman asli terbaru terhadap Gemini sungguhan.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.config import load_config
from app.engineer.llm import GeminiEngineerLlm
from app.engineer.prompts import build_system_prompt
from app.engineer.tools import EngineerToolbox
from app.state.live_state import LiveState
from app.state.pipeline import TelemetryPipeline
from app.udp.recorder import iter_recorded_packets
from app.voice.tts import make_silent_wav


def _latest_real_recording() -> Path | None:
    rec_dir = REPO_ROOT / "recordings"
    if not rec_dir.exists():
        return None
    files = sorted(rec_dir.glob("*.bin"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0] if files else None


def _load_state_from_recording(
    rec_path: Path,
    *,
    min_time_s: float = 100.0,
    min_lap: int = 2,
    want_position: int | None = None,
) -> LiveState:
    pipeline = TelemetryPipeline(expected_format=2025)
    for rec in iter_recorded_packets(rec_path):
        pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)
        st = pipeline.state
        p = st.player_car
        if (
            p.lap_num >= min_lap
            and float(st.session.session_time) >= min_time_s
            and (want_position is None or p.position == want_position)
        ):
            return st
    return pipeline.state


def test_prompts_distinguish_unclear_audio_from_missing_data() -> None:
    sys_prompt = build_system_prompt(20)
    assert "BEDAKAN SUARA TIDAK JELAS VS DATA TIDAK ADA" in sys_prompt
    assert "DILARANG bilang suara tidak jelas" in sys_prompt

    llm = GeminiEngineerLlm(api_key="dummy", model="gemini-3.5-flash-lite", toolbox=EngineerToolbox(LiveState()))
    audio_prompt = llm._build_live_context_prompt("", audio_mode=True)
    assert "TIDAK_TERDENGAR" in audio_prompt
    assert "JANGAN bilang suara tidak jelas" in audio_prompt or "datanya tidak tersedia" in audio_prompt


def test_real_gemini_missing_data_never_says_suara_tidak_jelas() -> None:
    """Pertanyaan jelas tentang pembalap yang tidak ada di grid harus dijawab data tidak tersedia, bukan suara tidak jelas."""
    cfg = load_config()
    if not cfg.gemini_api_key.strip():
        pytest.skip("GEMINI_API_KEY tidak tersedia di .env")
    rec_path = _latest_real_recording()
    if rec_path is None:
        pytest.skip("Belum ada rekaman asli di recordings/*.bin")

    state = _load_state_from_recording(rec_path, min_time_s=100.0, min_lap=2)
    tb = EngineerToolbox(state=state, alerts_config=cfg.alerts)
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

    rep = llm.ask("Senna posisi berapa?")
    ans_low = rep.answer.lower()
    assert rep.answer != "Radio bermasalah"
    assert "suara tidak jelas" not in ans_low, f"Salah balas suara tidak jelas: {rep.answer!r}"
    assert "ulangi pesan" not in ans_low, f"Salah balas ulangi pesan: {rep.answer!r}"


def test_real_gemini_silent_audio_says_unclear() -> None:
    """Audio hening murni ke ask_audio harus menghasilkan transcript kosong & 'Ulangi pesan, suara tidak jelas.'."""
    cfg = load_config()
    if not cfg.gemini_api_key.strip():
        pytest.skip("GEMINI_API_KEY tidak tersedia di .env")

    tb = EngineerToolbox(state=LiveState(), alerts_config=cfg.alerts)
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
    rep = llm.ask_audio(make_silent_wav(duration_ms=1000, sample_rate=16000))
    assert rep.answer != "Radio bermasalah"
    assert rep.transcript == ""
    assert "tidak jelas" in rep.answer.lower() or "ulangi" in rep.answer.lower()


def test_real_gemini_seven_questions_bug26_to_28_on_latest_recording() -> None:
    """Uji 7 pertanyaan wajib pada konteks rekaman asli terbaru terhadap Gemini sungguhan."""
    cfg = load_config()
    if not cfg.gemini_api_key.strip():
        pytest.skip("GEMINI_API_KEY tidak tersedia di .env")
    rec_path = _latest_real_recording()
    if rec_path is None:
        pytest.skip("Belum ada rekaman asli di recordings/*.bin")

    # Titik 1: t=100s L2 P1 (ANTONELLI P1, RUSSELL teammate P3, VERSTAPPEN P7)
    state_p1 = _load_state_from_recording(rec_path, min_time_s=100.0, min_lap=2)
    tb1 = EngineerToolbox(state=state_p1, alerts_config=cfg.alerts)
    llm1 = GeminiEngineerLlm(
        api_key=cfg.gemini_api_key.strip(),
        model=cfg.engineer.model,
        fallback_models=cfg.engineer.fallback_models,
        toolbox=tb1,
        max_words=cfg.engineer.max_words,
        max_output_tokens=cfg.engineer.max_output_tokens,
        thinking_level=cfg.engineer.thinking_level,
        timeout_s=cfg.engineer.timeout_s,
    )

    p1 = state_p1.player_car
    tm1 = state_p1.player_teammate()
    ver1 = next((c for c in state_p1.standings if "verstappen" in c.driver_name.lower()), None)
    assert tm1 is not None and ver1 is not None

    # 1. top 10 siapa aja?
    r1 = llm1.ask("top 10 siapa aja?")
    assert "suara tidak jelas" not in r1.answer.lower()
    assert state_p1.standings[0].driver_name.lower() in r1.answer.lower()
    assert state_p1.standings[9].driver_name.lower() in r1.answer.lower()

    # 2. Verstappen posisi berapa?
    r2 = llm1.ask("Verstappen posisi berapa?")
    assert "verstappen" in r2.answer.lower()
    assert (f"p{ver1.position}" in r2.answer.lower()) or (f"posisi {ver1.position}" in r2.answer.lower()) or (str(ver1.position) in r2.answer)
    assert "verstappen posisi satu" not in r2.answer.lower() and "verstappen p1" not in r2.answer.lower()

    # 3. teammate aku di mana?
    r3 = llm1.ask("teammate aku di mana?")
    assert tm1.driver_name.lower() in r3.answer.lower()
    assert (f"p{tm1.position}" in r3.answer.lower()) or (str(tm1.position) in r3.answer)

    # 4. berapa lap lagi? (konvensi F1: termasuk lap berjalan)
    from app.state.live_state import f1_laps_remaining

    sisa = f1_laps_remaining(p1.lap_num, state_p1.session.total_laps)
    r4 = llm1.ask("berapa lap lagi?")
    assert "suara tidak jelas" not in r4.answer.lower()
    assert str(sisa) in r4.answer or (sisa == 4 and "empat" in r4.answer.lower())

    # 5. lap ke berapa sekarang?
    r5 = llm1.ask("lap ke berapa sekarang?")
    assert str(p1.lap_num) in r5.answer or (p1.lap_num == 2 and "dua" in r5.answer.lower())

    # 6. aku posisi berapa?
    r6 = llm1.ask("aku posisi berapa?")
    assert f"p{p1.position}" in r6.answer.lower() or "satu" in r6.answer.lower() or "memimpin" in r6.answer.lower()

    # 7. mobil depan siapa dan pakai ban apa? (di titik P2 L1 t>=4s saat ada NORRIS di depan!)
    state_p2 = _load_state_from_recording(rec_path, min_time_s=4.0, min_lap=1, want_position=2)
    tb2 = EngineerToolbox(state=state_p2, alerts_config=cfg.alerts)
    llm2 = GeminiEngineerLlm(
        api_key=cfg.gemini_api_key.strip(),
        model=cfg.engineer.model,
        fallback_models=cfg.engineer.fallback_models,
        toolbox=tb2,
        max_words=cfg.engineer.max_words,
        max_output_tokens=cfg.engineer.max_output_tokens,
        thinking_level=cfg.engineer.thinking_level,
        timeout_s=cfg.engineer.timeout_s,
    )
    front_car = state_p2.standings[0]
    r7 = llm2.ask("mobil depan siapa dan pakai ban apa?")
    assert front_car.driver_name.lower() in r7.answer.lower()
    assert "soft" in r7.answer.lower()
