"""Tes Fase 7.2 & 7.3: PTT (mock, keyboard mapping, fallback), find_button, dan STT mock."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.config import PttConfig, VoiceConfig
from app.voice.ptt import (
    KEY_TO_VK,
    KeyboardPttListener,
    MockPttController,
    create_ptt_controller,
    resolve_vk_code,
)
from app.voice.stt import (
    F1_INITIAL_PROMPT,
    MockAudioRecorder,
    MockSttEngine,
    create_audio_recorder,
    create_stt_engine,
    normalize_f1_transcript,
)
from app.voice.tts import wav_duration_seconds
from tools.find_button import format_ptt_snippet, main as find_button_main


def test_mock_ptt_controller_callbacks_and_duration() -> None:
    events: list[tuple[str, float | None]] = []
    ptt = MockPttController(
        on_press=lambda: events.append(("press", None)),
        on_release=lambda dur: events.append(("release", dur)),
    )
    ptt.start()
    assert ptt.started is True
    assert ptt.is_pressed is False

    dur = ptt.simulate_hold(0.03)
    assert dur >= 0.02
    assert ptt.is_pressed is False
    assert len(events) == 2
    assert events[0][0] == "press"
    assert events[1][0] == "release" and (events[1][1] or 0.0) >= 0.02

    ptt.stop()
    assert ptt.started is False


def test_keyboard_vk_mapping_and_joystick_fallback(monkeypatch) -> None:
    assert KEY_TO_VK["f8"] == 0x77
    assert resolve_vk_code("F8") == 0x77
    assert resolve_vk_code("space") == 0x20

    # Jika tidak ada perangkat joystick terdeteksi, device="joystick" harus aman fallback ke keyboard
    from app.voice.ptt import JoystickPttListener

    monkeypatch.setattr(JoystickPttListener, "_find_joystick", staticmethod(lambda *_a, **_kw: None))
    ctrl = create_ptt_controller(PttConfig(device="joystick", keyboard_key="f8"))
    assert isinstance(ctrl, KeyboardPttListener)
    assert ctrl.key_name == "f8"

    mock_ctrl = create_ptt_controller(PttConfig(device="joystick"), mock=True)
    assert isinstance(mock_ctrl, MockPttController)


def test_fantech_r2_xbox360_alias_matching_and_device_name_in_status() -> None:
    """Reproduksi Bug 8: Fantech terbaca 'Controller (XBOX 360 For Windows)' meski filter 'Fantech'."""
    from types import SimpleNamespace
    from app.voice.ptt import JoystickPttListener

    class _FakeJs:
        def __init__(self, name: str) -> None:
            self._name = name

        def init(self) -> None:
            pass

        def get_name(self) -> str:
            return self._name

        def get_numbuttons(self) -> int:
            return 12

    devices = [
        _FakeJs("Virtual HID Gamepad"),
        _FakeJs("Controller (XBOX 360 For Windows)"),
    ]
    fake_pygame = SimpleNamespace(
        joystick=SimpleNamespace(
            get_count=lambda: len(devices),
            Joystick=lambda i: devices[i],
        )
    )

    # Dengan >1 perangkat dan filter 'Fantech', alias XBOX 360 harus tetap mencocokkan Fantech
    matched = JoystickPttListener._find_joystick(fake_pygame, "Fantech")
    assert matched is not None
    assert matched.get_name() == "Controller (XBOX 360 For Windows)"


def test_joystick_ptt_background_env_and_same_thread_init_pump(monkeypatch) -> None:
    """Reproduksi Bug 11: SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS=1 sebelum init & pump di thread yang sama."""
    import os
    import threading
    import time
    from types import SimpleNamespace
    from app.voice.ptt import JoystickPttListener

    monkeypatch.delenv("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", raising=False)
    main_tid = threading.get_ident()
    recorded: dict[str, object] = {
        "env_at_init": None,
        "init_tid": None,
        "pump_tids": [],
        "quit_tid": None,
    }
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

    def _fake_init() -> None:
        recorded["env_at_init"] = os.environ.get("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS")
        recorded["init_tid"] = threading.get_ident()

    def _fake_pump() -> None:
        pump_tids = recorded["pump_tids"]
        assert isinstance(pump_tids, list)
        pump_tids.append(threading.get_ident())

    def _fake_quit() -> None:
        recorded["quit_tid"] = threading.get_ident()

    fake_pygame = SimpleNamespace(
        init=_fake_init,
        quit=_fake_quit,
        joystick=SimpleNamespace(
            init=lambda: None,
            get_count=lambda: 1,
            Joystick=lambda _i: fake_js,
        ),
        event=SimpleNamespace(
            pump=_fake_pump,
            clear=lambda: None,
        ),
    )

    events: list[str] = []
    listener = JoystickPttListener(
        name_contains="Fantech",
        button_index=8,
        poll_hz=100.0,
        pygame_module=fake_pygame,
        on_press=lambda: events.append("press"),
        on_release=lambda _dur: events.append("release"),
    )
    listener.start()
    try:
        assert recorded["env_at_init"] == "1"
        assert recorded["init_tid"] is not None
        assert recorded["init_tid"] != main_tid
        assert listener.device_name == "Controller (XBOX 360 For Windows)"
        assert listener.detected_joysticks == ["Controller (XBOX 360 For Windows)"]

        button_down["value"] = True
        deadline = time.perf_counter() + 1.0
        while "press" not in events and time.perf_counter() < deadline:
            time.sleep(0.01)
        assert events == ["press"]

        button_down["value"] = False
        deadline = time.perf_counter() + 1.0
        while "release" not in events and time.perf_counter() < deadline:
            time.sleep(0.01)
        assert events == ["press", "release"]

        pump_tids = recorded["pump_tids"]
        assert isinstance(pump_tids, list) and len(pump_tids) > 0
        assert all(tid == recorded["init_tid"] for tid in pump_tids)
    finally:
        listener.stop()

    assert recorded["quit_tid"] == recorded["init_tid"]


def test_ptt_debug_cli_mock(capsys: object) -> None:
    from tools.ptt_debug import main as ptt_debug_main

    rc = ptt_debug_main(["--mock", "--button", "8"])
    assert rc == 0
    captured = capsys.readouterr()  # type: ignore[attr-defined]
    assert "TEKAN tombol #8" in captured.out
    assert "LEPAS tombol #8" in captured.out



def test_find_button_cli_mock(capsys: object) -> None:
    rc = find_button_main(["--mock", "--filter", "Fantech"])
    assert rc == 0
    snippet = format_ptt_snippet("Fantech Wheel", 4)
    assert 'joystick_name_contains = "Fantech"' in snippet
    assert "joystick_button = 4" in snippet


def test_stt_f1_normalization_and_mock_pipeline() -> None:
    assert "DRS" in F1_INITIAL_PROMPT and "Safety Car" in F1_INITIAL_PROMPT

    raw = "gimana di er es sama i er es, terus sefti kar masuk atau anderkat?"
    norm = normalize_f1_transcript(raw)
    assert "DRS" in norm
    assert "ERS" in norm
    assert "Safety Car" in norm
    assert "undercut" in norm

    rec = create_audio_recorder(mock=True)
    assert isinstance(rec, MockAudioRecorder)
    rec.start()
    wav = rec.stop()
    assert wav_duration_seconds(wav) > 0.0

    stt = MockSttEngine(["Cek vi es si dan pit windo lap ini"])
    res = stt.transcribe(wav)
    assert res.is_mock is True
    assert "VSC" in res.text
    assert "pit window" in res.text
    assert res.latency_s >= 0.0

    # Mode mock eksplisit harus selalu menghasilkan MockSttEngine
    mock_stt = create_stt_engine(VoiceConfig(stt_model="mock", stt_language="id"))
    assert isinstance(mock_stt, MockSttEngine)
    mock_stt_flag = create_stt_engine(VoiceConfig(stt_model="small", stt_language="id"), mock=True)
    assert isinstance(mock_stt_flag, MockSttEngine)


def test_faster_whisper_real_warmup_and_numpy_transcribe() -> None:
    """Reproduksi Bug 6 & Bug 12: warm-up vad_filter=False & transkripsi CPU sungguhan dengan ucapan sintetis."""
    import pytest

    pytest.importorskip("faster_whisper")
    from app.voice.stt import FasterWhisperStt
    from app.voice.tts import PiperTtsEngine, create_tts_engine, make_silent_wav

    cfg_voice = VoiceConfig()
    assert cfg_voice.stt_model == "base"
    assert cfg_voice.stt_device == "cpu"
    assert cfg_voice.stt_compute_type == "int8"

    stt = create_stt_engine(cfg_voice)
    assert isinstance(stt, FasterWhisperStt)
    assert stt.model_size == "base"
    assert stt.device == "cpu"
    assert stt.compute_type == "int8"

    # Pastikan warmup benar-benar memanggil transcribe(..., vad_filter=False)
    vad_flags: list[bool] = []
    orig_transcribe = stt.transcribe

    def _spy_transcribe(wav_bytes: object, *, vad_filter: bool = True) -> object:
        vad_flags.append(vad_filter)
        return orig_transcribe(wav_bytes, vad_filter=vad_filter)

    stt.transcribe = _spy_transcribe  # type: ignore[method-assign]
    assert stt.warmup() is True
    assert stt.is_warmed_up is True
    assert vad_flags == [False]
    stt.transcribe = orig_transcribe  # type: ignore[method-assign]

    res_silent = stt.transcribe(make_silent_wav(duration_ms=200, sample_rate=16000))
    assert res_silent.is_mock is False
    assert isinstance(res_silent.text, str)
    assert res_silent.latency_s >= 0.0

    # Transkripsi ucapan sintetis sungguhan di CPU ("gimana kondisi ban")
    onnx_files = sorted((REPO_ROOT / "voices").glob("*.onnx"))
    if onnx_files:
        piper = create_tts_engine(
            VoiceConfig(tts_engine="piper", piper_voice=str(onnx_files[0])),
            root_dir=REPO_ROOT,
        )
        assert isinstance(piper, PiperTtsEngine)
        speech_wav = piper.synthesize("gimana kondisi ban")
        res_speech = stt.transcribe(speech_wav)
        assert res_speech.is_mock is False
        lowered = res_speech.text.lower()
        assert any(word in lowered for word in ("ban", "kondisi", "gimana")), (
            f"Transkrip tidak memuat kata yang diharapkan: {res_speech.text!r}"
        )
        assert res_speech.latency_s > 0.0


def test_faster_whisper_fast_decode_options_passed() -> None:
    """Pastikan FasterWhisperStt meneruskan opsi decode cepat (beam_size=1, without_timestamps, condition_on_previous_text=False)."""
    from types import SimpleNamespace
    from app.voice.stt import FasterWhisperStt
    from app.voice.tts import make_silent_wav

    captured: dict[str, object] = {}

    class _FakeModel:
        def transcribe(self, audio: object, **kwargs: object) -> tuple[list[object], object]:
            _ = audio
            captured.update(kwargs)
            return [SimpleNamespace(text="Kapan box")], SimpleNamespace(language="id")

    stt = FasterWhisperStt(model_size="base", language="id", device="cpu", compute_type="int8")
    stt._model = _FakeModel()
    res = stt.transcribe(make_silent_wav(duration_ms=100, sample_rate=16000))
    assert res.text == "Kapan box"
    assert captured["beam_size"] == 1
    assert captured["without_timestamps"] is True
    assert captured["condition_on_previous_text"] is False
    assert captured["language"] == "id"
    assert captured["initial_prompt"] == F1_INITIAL_PROMPT


