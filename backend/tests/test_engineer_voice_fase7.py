"""Tes Fase 7.4 & 7.5: 11 tool Race Engineer, LLM mock, alur PTT->STT->LLM->TTS, dan logging latensi."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.coach.cues import CoachEngine
from app.config import AppConfig, CoachConfig, VoiceConfig
from app.engineer.llm import MockEngineerLlm, create_engineer_llm
from app.engineer.tools import TOOL_SPECS, EngineerToolbox
from app.main import create_app
from app.state.live_state import LiveState
from app.state.pipeline import TelemetryPipeline
from app.store.db import TelemetryStore
from app.voice.ptt import MockPttController
from app.voice.queue import VoicePriority, VoiceQueue
from app.voice.service import VoiceEngineerService
from app.voice.stt import MockAudioRecorder, MockSttEngine
from app.voice.tts import MockTtsEngine
from tools.synth_session import CornerMistake, simulate_session


def _build_populated_pipeline(tmp_path: Path) -> tuple[TelemetryPipeline, TelemetryStore, CoachEngine]:
    store = TelemetryStore(tmp_path / "eng_tools.db")
    store.init_db()
    vq = VoiceQueue()
    coach = CoachEngine(
        store=store,
        config=CoachConfig(enabled=True, quiet_gap_s=0.0, min_time_loss_s=0.12),
        voice_queue=vq,
    )
    pipeline = TelemetryPipeline(store=store, coach=coach)
    sim = simulate_session(
        target_player_laps=2,
        tick_hz=20.0,
        num_active_cars=6,
        enable_safety_car=False,
        enable_pit_stop=False,
        player_mistakes=(CornerMistake(corner_number=3, laps=(2,), late_brake_m=22.0),),
    )
    for rec in sim.packets:
        pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)
    return pipeline, store, coach


def test_all_11_engineer_tools_return_real_telemetry(tmp_path: Path) -> None:
    pipeline, store, coach = _build_populated_pipeline(tmp_path)
    try:
        toolbox = EngineerToolbox(state=pipeline.state, store=store, coach=coach)
        assert len(TOOL_SPECS) >= 13

        expected_names = {
            "get_tyres",
            "get_fuel",
            "get_ers",
            "get_damage",
            "get_gaps",
            "get_rival",
            "get_car",
            "get_standings",
            "get_weather_forecast",
            "get_pit_window",
            "get_penalties",
            "get_lap_compare",
            "get_session_info",
        }
        assert expected_names.issubset({spec["name"] for spec in TOOL_SPECS})

        tyres = toolbox.get_tyres()
        assert tyres["available"] is True
        assert tyres["wheel_order"] == ["RL", "RR", "FL", "FR"]
        assert tyres["max_wear_pct"] > 0.0

        fuel = toolbox.get_fuel()
        assert fuel["available"] is True
        assert fuel["fuel_in_tank_kg"] > 0.0

        ers = toolbox.get_ers()
        assert ers["available"] is True
        assert 0.0 <= ers["ers_pct"] <= 100.0

        dmg = toolbox.get_damage()
        assert dmg["available"] is True
        assert "front_left_wing" in dmg

        gaps = toolbox.get_gaps()
        assert gaps["available"] is True
        assert gaps["position"] >= 1

        rival_leader = toolbox.get_rival("leader")
        assert rival_leader["available"] is True
        assert rival_leader["position"] == 1

        weather = toolbox.get_weather_forecast()
        assert weather["available"] is True
        assert "current_weather" in weather

        pit = toolbox.get_pit_window()
        assert pit["available"] is True
        assert "ideal_lap" in pit

        pen = toolbox.get_penalties()
        assert pen["available"] is True
        assert pen["penalties_s"] == 0

        cmp_lap = toolbox.get_lap_compare()
        assert cmp_lap["available"] is True
        assert cmp_lap["best_lap_ms"] is not None

        sess = toolbox.get_session_info()
        assert sess["available"] is True
        assert sess["packets_processed"] > 100
    finally:
        store.close()


def test_mock_engineer_llm_uses_tools_and_handles_missing_data(tmp_path: Path) -> None:
    # 1. State kosong: harus jujur bilang data belum tersedia
    empty_box = EngineerToolbox(state=LiveState())
    empty_llm = create_engineer_llm(AppConfig(), empty_box)
    assert isinstance(empty_llm, MockEngineerLlm)
    empty_reply = empty_llm.ask("Gimana kondisi ban?")
    assert empty_reply.tool_calls[0]["name"] == "get_tyres"
    assert "belum tersedia" in empty_reply.answer.lower()

    # 2. State terisi dari sesi sintetis
    pipeline, store, coach = _build_populated_pipeline(tmp_path)
    try:
        box = EngineerToolbox(state=pipeline.state, store=store, coach=coach)
        llm = MockEngineerLlm(box, max_words=20)
        prompts_and_tools = [
            ("Cek keausan ban sekarang", "get_tyres"),
            ("Fuel aman sampai finish?", "get_fuel"),
            ("ERS berapa persen dan DRS aktif?", "get_ers"),
            ("Ada damage di front wing?", "get_damage"),
            ("Gap ke depan berapa?", "get_gaps"),
            ("Rival P1 pakai ban apa?", "get_rival"),
            ("Kapan hujan turun?", "get_weather_forecast"),
            ("Pit window buka lap berapa?", "get_pit_window"),
            ("Kita ada penalti?", "get_penalties"),
            ("Delta lap terakhir gimana?", "get_lap_compare"),
            ("Sesi ini status Safety Car apa?", "get_session_info"),
        ]
        for q, expected_tool in prompts_and_tools:
            rep = llm.ask(q)
            assert rep.used_mock is True
            assert len(rep.tool_calls) >= 1
            assert rep.tool_calls[0]["name"] == expected_tool
            assert len(rep.answer.split()) <= 20
    finally:
        store.close()


def test_full_ptt_voice_flow_latency_under_target(tmp_path: Path, caplog: object) -> None:
    pipeline, store, coach = _build_populated_pipeline(tmp_path)
    vq = VoiceQueue()
    cfg = AppConfig(voice=VoiceConfig(latency_target_s=2.5, volume=0.9))
    toolbox = EngineerToolbox(state=pipeline.state, store=store, coach=coach)
    ptt = MockPttController()
    recorder = MockAudioRecorder()
    stt = MockSttEngine(["Cek ban sama suhu sekarang"], simulated_latency_s=0.01)
    llm = MockEngineerLlm(toolbox)
    tts = MockTtsEngine(simulated_duration_s=0.01)

    svc = VoiceEngineerService(
        config=cfg,
        toolbox=toolbox,
        voice_queue=vq,
        ptt=ptt,
        recorder=recorder,
        stt=stt,
        llm=llm,
        tts=tts,
    )
    with caplog.at_level(logging.INFO):  # type: ignore[attr-defined]
        svc.start()
        try:
            # Simulasikan PTT ditekan dan dilepas
            ptt.simulate_hold(0.03)

            # Tunggu suara selesai diputar oleh worker
            import time

            deadline = time.perf_counter() + 2.0
            while not tts.spoken_texts and time.perf_counter() < deadline:
                time.sleep(0.01)

            assert len(tts.spoken_texts) == 1
            recent = svc.recent_interactions(5)
            assert len(recent) == 1
            lat = recent[0]["latency"]
            assert lat["stt_s"] >= 0.01
            assert lat["llm_s"] >= 0.0
            assert lat["tts_start_s"] >= 0.0
            assert lat["total_s"] < 2.5
            assert lat["within_target"] is True
            assert any('[STT] "Cek ban sama suhu sekarang"' in rec.message for rec in caplog.records)  # type: ignore[attr-defined]
            assert any("[VOICE LATENCY]" in rec.message for rec in caplog.records)  # type: ignore[attr-defined]

            # Cek jalur warning jika latensi melebihi target
            cfg_tight = AppConfig(voice=VoiceConfig(latency_target_s=0.001))
            svc_slow = VoiceEngineerService(
                config=cfg_tight,
                toolbox=toolbox,
                voice_queue=VoiceQueue(),
                ptt=MockPttController(),
                recorder=MockAudioRecorder(),
                stt=MockSttEngine(["Cek fuel"], simulated_latency_s=0.02),
                llm=llm,
                tts=MockTtsEngine(),
                start_tts_worker=False,
            )
            slow_res = svc_slow.process_ptt_release()
            assert slow_res.latency.within_target is False
            assert any("melebihi target" in rec.message for rec in caplog.records)  # type: ignore[attr-defined]
        finally:
            svc.stop()
            store.close()


def test_engineer_ask_and_voice_status_api(tmp_path: Path) -> None:
    app = create_app(AppConfig(), enable_udp=False, db_path=tmp_path / "voice_api.db")
    sim = simulate_session(target_player_laps=1, tick_hz=20.0, num_active_cars=4, enable_safety_car=False, enable_pit_stop=False)
    with TestClient(app) as client:
        for rec in sim.packets:
            app.state.pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)

        res = client.post("/api/engineer/ask", json={"question": "Gimana kondisi fuel?"})
        assert res.status_code == 200
        body = res.json()
        assert "fuel" in body["answer"].lower()
        assert body["latency"]["total_s"] < 2.5

        st = client.get("/api/voice/status")
        assert st.status_code == 200
        st_body = st.json()
        assert st_body["started"] is True
        assert st_body["mocks"]["tts"] is True
        assert st_body["last_interaction"] is not None


def test_voice_replay_without_game_mode(tmp_path: Path) -> None:
    """Mode uji tanpa game: replay file .bin sintetis + pertanyaan mock melewati alur lengkap."""
    from tools.synth_session import write_synth_session
    from tools.voice_replay_test import run_voice_replay_test

    bin_path = tmp_path / "replay_test.bin"
    write_synth_session(
        bin_path,
        target_player_laps=2,
        tick_hz=20.0,
        num_active_cars=4,
        enable_safety_car=False,
        enable_pit_stop=False,
    )

    results = run_voice_replay_test(
        file_path=bin_path,
        use_synth=False,
        speed="max",
        mock_voice=True,
        mock_questions=["Gimana kondisi ban?", "Gap ke depan berapa?"],
        db_path=tmp_path / "replay_voice.db",
    )
    assert len(results) == 2
    assert "ban" in results[0].answer.lower()
    assert "posisi" in results[1].answer.lower() or "gap" in results[1].answer.lower()
    for r in results:
        assert r.latency.total_s < 2.5
        assert r.latency.within_target is True


def test_ptt_release_stt_error_keeps_listener_alive_and_next_release_works(
    tmp_path: Path, caplog: object
) -> None:
    """Reproduksi Bug 13: error STT saat rilis PTT ucapkan 'Radio bermasalah', listener tetap hidup."""
    import time
    from types import SimpleNamespace
    from app.engineer.llm import RADIO_ERROR_REPLY
    from app.voice.ptt import JoystickPttListener
    from app.voice.stt import BaseSttEngine, SttResult

    pipeline, store, coach = _build_populated_pipeline(tmp_path)
    vq = VoiceQueue()
    cfg = AppConfig(voice=VoiceConfig(latency_target_s=2.5, volume=0.9))
    toolbox = EngineerToolbox(state=pipeline.state, store=store, coach=coach)

    button_down = {"value": False}

    class _FakeJs:
        def init(self) -> None:
            pass

        def get_name(self) -> str:
            return "Controller (XBOX 360 For Windows)"

        def get_numbuttons(self) -> int:
            return 12

        def get_button(self, idx: int) -> int:
            return 1 if (idx == 8 and button_down["value"]) else 0

    fake_js = _FakeJs()
    fake_pygame = SimpleNamespace(
        init=lambda: None,
        quit=lambda: None,
        joystick=SimpleNamespace(
            init=lambda: None,
            get_count=lambda: 1,
            Joystick=lambda _i: fake_js,
        ),
        event=SimpleNamespace(
            pump=lambda: None,
            clear=lambda: None,
        ),
    )

    class _FlakyStt(BaseSttEngine):
        is_mock = True

        def __init__(self) -> None:
            self.calls = 0

        def transcribe(self, wav_bytes: bytes) -> SttResult:
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("Library cublas64_12.dll is not found")
            return SttResult(
                text="Gimana kondisi ban?",
                raw_text="Gimana kondisi ban?",
                language="id",
                latency_s=0.01,
                is_mock=True,
            )

    ptt = JoystickPttListener(
        name_contains="Fantech",
        button_index=8,
        poll_hz=100.0,
        pygame_module=fake_pygame,
    )
    flaky_stt = _FlakyStt()
    tts = MockTtsEngine(simulated_duration_s=0.01)
    svc = VoiceEngineerService(
        config=cfg,
        toolbox=toolbox,
        voice_queue=vq,
        ptt=ptt,
        recorder=MockAudioRecorder(),
        stt=flaky_stt,
        llm=MockEngineerLlm(toolbox),
        tts=tts,
    )

    with caplog.at_level(logging.ERROR):  # type: ignore[attr-defined]
        svc.start()
        try:
            # Rilis PTT #1: STT gagal -> harus ucapkan "Radio bermasalah" & thread listener tetap hidup
            button_down["value"] = True
            deadline = time.perf_counter() + 1.0
            while not ptt.is_pressed and time.perf_counter() < deadline:
                time.sleep(0.01)
            assert ptt.is_pressed is True

            button_down["value"] = False
            deadline = time.perf_counter() + 2.0
            while len(tts.spoken_texts) < 1 and time.perf_counter() < deadline:
                time.sleep(0.01)

            assert len(tts.spoken_texts) == 1
            assert tts.spoken_texts[0] == RADIO_ERROR_REPLY
            assert ptt._thread is not None and ptt._thread.is_alive()
            assert any("Gagal memproses rilis PTT" in rec.message for rec in caplog.records)  # type: ignore[attr-defined]

            # Rilis PTT #2: STT normal -> harus tetap diproses tanpa restart
            button_down["value"] = True
            deadline = time.perf_counter() + 1.0
            while not ptt.is_pressed and time.perf_counter() < deadline:
                time.sleep(0.01)
            assert ptt.is_pressed is True

            button_down["value"] = False
            deadline = time.perf_counter() + 2.0
            while len(tts.spoken_texts) < 2 and time.perf_counter() < deadline:
                time.sleep(0.01)

            assert flaky_stt.calls == 2
            assert len(tts.spoken_texts) == 2
            assert "ban" in tts.spoken_texts[1].lower()
            assert ptt._thread is not None and ptt._thread.is_alive()
        finally:
            svc.stop()
            store.close()
