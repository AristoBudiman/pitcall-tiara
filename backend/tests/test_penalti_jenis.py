"""Kalimat radio penalti menurut jenisnya. 255 berarti tidak ada nilai waktu dan tidak pernah dibacakan."""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.config import AlertsConfig  # noqa: E402
from app.engineer.alerts import AutoRadioEngine, penalty_radio  # noqa: E402
from app.parser.dispatcher import PacketDispatcher  # noqa: E402
from app.parser.header import PacketId  # noqa: E402
from app.parser.packets import PacketEventData, PenaltyDetails  # noqa: E402
from app.state.live_state import LiveState, _format_event_summary  # noqa: E402
from app.voice.queue import VoicePriority, VoiceQueue  # noqa: E402
from tools.synth import make_header  # noqa: E402
from tools.synth_session import simulate_session  # noqa: E402


def _d(kind: int, reason: int = 0, time: int = 255) -> PenaltyDetails:
    return PenaltyDetails(kind, reason, 0, 255, time, 2, 0)


@pytest.mark.parametrize("kind", range(20))
@pytest.mark.parametrize("time", [0, 255])
def test_255_tidak_pernah_dibacakan(kind: int, time: int) -> None:
    for reason in range(55):
        said = penalty_radio(_d(kind, reason, time))
        if said is not None:
            assert "255" not in said[0] and " 0 " not in said[0]
            assert len(said[0].split()) <= 12
    assert "255" not in _format_event_summary("PENA", _d(kind, 0, time), [])


def test_jenis_dibedakan() -> None:
    texts = {k: (penalty_radio(_d(k, 4, 5)) or ("",))[0] for k in (0, 1, 2, 3, 4, 5, 6, 10, 11, 14, 17)}
    assert len(set(texts.values())) == len(texts)
    assert texts[4] == "Penalti 5 detik diterima."
    # dari balapan asli 31 Desember 2026: jenis 5, sebab 4, waktu 255, dulu dibacakan "Penalti 255 detik"
    assert penalty_radio(_d(5, 4)) == ("Peringatan steward: tabrakan. Hati-hati.", False)
    # keluar dari balapan atas kemauan sendiri tidak perlu dikabarkan
    assert penalty_radio(_d(16, 42)) is None


def _state() -> LiveState:
    sim = simulate_session(target_player_laps=1, tick_hz=20.0, num_active_cars=4, enable_safety_car=False, enable_pit_stop=False)
    disp, state = PacketDispatcher(expected_format=2025), LiveState(packet_format=2025)
    for rec in sim.packets[:60]:
        if (pkt := disp.dispatch(rec.data)) is not None:
            state.update(pkt, timestamp_ns=rec.timestamp_ns)
    return state


def test_event_dan_lapdata_tidak_dikabarkan_dua_kali() -> None:
    state, vq = _state(), VoiceQueue()
    eng = AutoRadioEngine(config=AlertsConfig(), voice_queue=vq)
    p = state.player_car
    assert p.lap is not None
    eng.process(state)
    state.session.session_time += 2.0
    pkt = PacketEventData(
        header=make_header(PacketId.EVENT, session_time=state.session.session_time, frame_identifier=999),
        event_string_code="PENA",
        details=PenaltyDetails(0, 0, p.car_index, 255, 255, 2, 0),
    )
    first = [a for a in eng.process(state, packet=pkt) if a.rule == "penalty"]
    assert [a.priority for a in first] == [VoicePriority.CRITICAL] and "drive through" in first[0].text
    state.session.session_time += 0.5
    p.lap = replace(p.lap, num_unserved_drive_through_pens=1)
    assert not [a for a in eng.process(state) if a.rule == "penalty"]
    # tanpa event, LapData tetap menjadi cadangan
    state.session.session_time += 30.0
    p.lap = replace(p.lap, num_unserved_drive_through_pens=2)
    assert [a for a in eng.process(state) if a.rule == "penalty"]
