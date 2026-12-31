"""Tes reproduksi & verifikasi Bug 31:
Prompt audio Gemini harus memuat daftar semua nama pembalap di sesi beserta ejaan fonetik Indonesia
(Hadjar="Hajar", Tsunoda, Antonelli, Bortoleto, dll.) dan glosarium istilah F1 (teammate, rekan setim, box, gap, undercut).
Menguji 5 audio uji EdgeTTS Ardi (id-ID-ArdiNeural) ke Gemini sungguhan pada rekaman terbaru.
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
from app.engineer.tools import EngineerToolbox
from app.state.live_state import LiveState
from app.state.pipeline import TelemetryPipeline
from app.udp.recorder import iter_recorded_packets
from app.voice.tts import EdgeTtsEngine


def _latest_real_recording() -> Path | None:
    rec_dir = REPO_ROOT / "recordings"
    if not rec_dir.exists():
        return None
    files = sorted(rec_dir.glob("*.bin"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0] if files else None


def _load_state(rec_path: Path, target_time_s: float = 120.0) -> LiveState:
    pipeline = TelemetryPipeline(expected_format=2025)
    for rec in iter_recorded_packets(rec_path):
        pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)
        if pipeline.state.player_car.lap_num >= 2 and float(pipeline.state.session.session_time) >= target_time_s:
            return pipeline.state
    return pipeline.state


def test_audio_prompt_includes_driver_phonetics_and_f1_glossary() -> None:
    rec_path = _latest_real_recording()
    if rec_path is None:
        pytest.skip("Belum ada rekaman asli di recordings/*.bin")

    state = _load_state(rec_path, target_time_s=120.0)
    tb = EngineerToolbox(state=state)
    llm = GeminiEngineerLlm(api_key="dummy", model="gemini-3.5-flash-lite", toolbox=tb)
    prompt = llm._build_live_context_prompt("", audio_mode=True)

    assert "Daftar pembalap di sesi ini" in prompt
    assert "Glosarium istilah F1" in prompt
    assert "teammate" in prompt.lower()
    assert "rekan setim" in prompt.lower()
    assert "undercut" in prompt.lower()
    assert "HADJAR(Hajar)" in prompt
    assert "TSUNODA(" in prompt
    assert "BORTOLETO(" in prompt
    assert "ANTONELLI(" in prompt


def test_real_gemini_audio_bug31_five_indonesian_edge_tts_questions() -> None:
    """Uji 5 pertanyaan wajib Bug 31 dengan audio EdgeTTS Ardi (id-ID-ArdiNeural) ke Gemini sungguhan."""
    cfg = load_config()
    if not cfg.gemini_api_key.strip():
        pytest.skip("GEMINI_API_KEY tidak tersedia di .env")
    rec_path = _latest_real_recording()
    if rec_path is None:
        pytest.skip("Belum ada rekaman asli di recordings/*.bin")

    state = _load_state(rec_path, target_time_s=120.0)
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
    edge = EdgeTtsEngine(voice="id-ID-ArdiNeural", rate="+0%", timeout_s=5.0)

    tm = state.player_teammate()
    hadjar = next((c for c in state.standings if "hadjar" in c.driver_name.lower()), None)
    tsunoda = next((c for c in state.standings if "tsunoda" in c.driver_name.lower()), None)
    bortoleto = next((c for c in state.standings if "bortoleto" in c.driver_name.lower()), None)
    assert tm is not None and hadjar is not None and tsunoda is not None and bortoleto is not None

    # 1. teammate aku posisi berapa?
    r1 = llm.ask_audio(edge.synthesize("teammate aku posisi berapa?"))
    assert "teammate" in r1.transcript.lower() or "rekan" in r1.transcript.lower() or "tim" in r1.transcript.lower(), f"STT salah: {r1.transcript!r}"
    assert tm.driver_name.lower() in r1.answer.lower() and str(tm.position) in r1.answer, f"Jawaban salah: {r1.answer!r}"

    # 2. Hadjar posisi berapa?
    r2 = llm.ask_audio(edge.synthesize("Hadjar posisi berapa?"))
    assert "hadjar" in r2.transcript.lower() or "hajar" in r2.transcript.lower(), f"STT salah: {r2.transcript!r}"
    assert "hadjar" in r2.answer.lower() and str(hadjar.position) in r2.answer, f"Jawaban salah: {r2.answer!r}"

    # 3. Tsunoda di mana?
    r3 = llm.ask_audio(edge.synthesize("Tsunoda di mana?"))
    assert "tsunoda" in r3.transcript.lower(), f"STT salah: {r3.transcript!r}"
    assert "tsunoda" in r3.answer.lower() and str(tsunoda.position) in r3.answer, f"Jawaban salah: {r3.answer!r}"

    # 4. Bortoleto pakai ban apa?
    r4 = llm.ask_audio(edge.synthesize("Bortoleto pakai ban apa?"))
    assert "bortoleto" in r4.transcript.lower(), f"STT salah: {r4.transcript!r}"
    assert "bortoleto" in r4.answer.lower() and any(
        comp in r4.answer.lower() for comp in ("soft", "medium", "hard", "inter", "wet")
    ), f"Jawaban salah: {r4.answer!r}"

    # 5. rekan setim aku di mana?
    r5 = llm.ask_audio(edge.synthesize("rekan setim aku di mana?"))
    assert "rekan" in r5.transcript.lower() or "teammate" in r5.transcript.lower() or "setim" in r5.transcript.lower(), f"STT salah: {r5.transcript!r}"
    assert tm.driver_name.lower() in r5.answer.lower() and str(tm.position) in r5.answer, f"Jawaban salah: {r5.answer!r}"
