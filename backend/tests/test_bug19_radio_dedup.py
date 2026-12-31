"""Tes reproduksi & verifikasi Bug 19:
Deduplikasi pesan radio di AutoRadioEngine dan VoiceQueue (mencegah 8x drs_behind,
7x fuel_low, 2x tyre_temp di milidetik yang sama + kedaluwarsa pesan basi di antrean).
"""

from __future__ import annotations

import sys
import time
from dataclasses import replace
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.config import AlertsConfig
from app.engineer.alerts import AutoRadioEngine
from app.parser.dispatcher import PacketDispatcher
from app.state.live_state import LiveState
from app.state.pipeline import TelemetryPipeline
from app.udp.recorder import iter_recorded_packets
from app.voice.queue import VoicePriority, VoiceQueue
from app.voice.tts import MockTtsEngine
from tools.synth_session import simulate_session


def _latest_real_recording() -> Path | None:
    rec_dir = REPO_ROOT / "recordings"
    if not rec_dir.exists():
        return None
    files = sorted(rec_dir.glob("*.bin"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0] if files else None


def test_voice_queue_dedups_identical_and_same_category_bursts() -> None:
    """Reproduksi langsung log balapan: 8x drs_behind, 7x fuel_low, 2x tyre_temp dalam milidetik sama."""
    vq = VoiceQueue()

    # 8x drs_behind identik / kategori sama (gap berubah sedikit 0,6 -> 0,5)
    for gap_txt in ("0,6", "0,6", "0,6", "0,6", "0,6", "0,5", "0,5", "0,5"):
        vq.enqueue(
            VoicePriority.INFO,
            "auto:drs_behind",
            f"VERSTAPPEN di belakang masuk DRS, gap {gap_txt}.",
            metadata={"rule": "drs_behind"},
        )

    # 7x fuel_low identik
    for _ in range(7):
        vq.enqueue(
            VoicePriority.CRITICAL,
            "auto:fuel_low",
            "Fuel kritis kurang 0,3 lap! Lift and coast.",
            metadata={"rule": "fuel_low"},
        )

    # 2x tyre_temp di milidetik sama
    for wheel in ("FL", "FR"):
        vq.enqueue(
            VoicePriority.CRITICAL,
            "auto:tyre_temp",
            f"Suhu ban {wheel} 110 derajat, dinginkan ban.",
            metadata={"rule": "tyre_temp"},
        )

    # Hanya boleh ada TEPAT 3 item di antrean (1 fuel_low, 1 tyre_temp, 1 drs_behind)!
    assert vq.pending_count() == 3
    assert vq.dedup_dropped_count == (8 - 1) + (7 - 1) + (2 - 1)

    # Sementara itu, streaming 2 kalimat BERBEDA dari Race Engineer tetap masuk keduanya
    vq.enqueue(VoicePriority.ENGINEER, "engineer", "P1, aman.")
    vq.enqueue(VoicePriority.ENGINEER, "engineer", "Gap ke belakang 7,5 detik.")
    # Kalimat Engineer yang identik persis tetap di-dedup
    vq.enqueue(VoicePriority.ENGINEER, "engineer", "Gap ke belakang 7,5 detik.")
    assert vq.pending_count() == 5


def test_voice_queue_worker_dedup_while_speaking_and_expires_stale_info() -> None:
    """Saat pesan sedang diucapkan TTS, burst kategori sama tidak boleh antre ulang; pesan INFO basi dilewati."""
    tts = MockTtsEngine(simulated_duration_s=0.15)
    vq = VoiceQueue(info_ttl_s=0.05)

    # Masukkan pesan INFO yang sudah kedaluwarsa sebelum worker jalan
    stale = vq.enqueue(
        VoicePriority.INFO,
        "auto:drs_behind",
        "VERSTAPPEN di belakang masuk DRS, gap 0,6.",
    )
    stale.created_at = time.time() - 5.0
    time.sleep(0.02)

    vq.start_worker(tts)
    try:
        # Tunggu worker membuang pesan basi
        deadline = time.perf_counter() + 1.0
        while vq.expired_dropped_count < 1 and time.perf_counter() < deadline:
            time.sleep(0.01)
        assert vq.expired_dropped_count == 1
        assert tts.spoken_texts == []

        # Sekarang kirim 1 pesan aktif + 5 duplikat saat sedang bicara
        vq.enqueue(VoicePriority.CRITICAL, "auto:tyre_temp", "Suhu ban FL 111 derajat, dinginkan ban.")
        deadline = time.perf_counter() + 1.0
        while not tts.is_speaking and time.perf_counter() < deadline:
            time.sleep(0.005)
        for _ in range(5):
            vq.enqueue(VoicePriority.CRITICAL, "auto:tyre_temp", "Suhu ban FL 111 derajat, dinginkan ban.")

        deadline = time.perf_counter() + 1.0
        while len(tts.spoken_texts) < 1 and time.perf_counter() < deadline:
            time.sleep(0.01)
        time.sleep(0.05)
        assert tts.spoken_texts == ["Suhu ban FL 111 derajat, dinginkan ban."]
        assert vq.pending_count() == 0
    finally:
        vq.stop_worker()


def test_auto_radio_engine_same_frame_and_jitter_never_duplicates() -> None:
    sim = simulate_session(
        target_player_laps=1,
        tick_hz=20.0,
        num_active_cars=2,
        enable_safety_car=False,
        enable_pit_stop=False,
    )
    disp = PacketDispatcher(expected_format=2025)
    state = LiveState(packet_format=2025)
    for rec in sim.packets[:40]:
        pkt = disp.dispatch(rec.data)
        if pkt is not None:
            state.update(pkt, timestamp_ns=rec.timestamp_ns)

    vq = VoiceQueue()
    engine = AutoRadioEngine(config=AlertsConfig(tyre_wear_pct=60.0), voice_queue=vq)
    assert state.player_car.damage is not None

    # Simulasikan 9 paket berbeda dalam frame yang sama + sedikit jitter timestamp mundur sub-detik
    state.session.overall_frame_identifier = 500
    state.session.session_time = 120.556
    state.player_car.damage = replace(state.player_car.damage, tyres_wear=(64.0, 50.0, 50.0, 50.0))

    fired_total = 0
    for jitter in (0.0, 0.0, -0.004, 0.001, -0.012, 0.0, 0.002, 0.0):
        state.session.session_time = 120.556 + jitter
        fired_total += len(engine.process(state))

    assert fired_total == 1
    assert vq.pending_count() == 1


def test_bug19_real_recording_zero_queue_or_alert_duplicates() -> None:
    rec_path = _latest_real_recording()
    if rec_path is None:
        pytest.skip("Belum ada rekaman asli di recordings/*.bin")

    vq = VoiceQueue(history_maxlen=500)
    alerts_engine = AutoRadioEngine(config=AlertsConfig(), voice_queue=vq)
    pipeline = TelemetryPipeline(expected_format=2025, alerts=alerts_engine)

    emitted_alerts = []
    orig_process = alerts_engine.process

    def _capture(state: LiveState, *, packet=None, session_reset: bool = False):  # type: ignore[no-untyped-def]
        res = orig_process(state, packet=packet, session_reset=session_reset)
        emitted_alerts.extend(res)
        return res

    alerts_engine.process = _capture  # type: ignore[method-assign]

    for rec in iter_recorded_packets(rec_path):
        pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)

    # Tidak boleh ada 2 alert dari rule yang sama dalam selang < 10 detik
    last_time_by_rule: dict[str, float] = {}
    for a in emitted_alerts:
        if a.rule in last_time_by_rule:
            assert (a.session_time - last_time_by_rule[a.rule]) >= 10.0, (
                f"Duplikasi alert rule={a.rule} pada t={last_time_by_rule[a.rule]}s dan t={a.session_time}s"
            )
        last_time_by_rule[a.rule] = a.session_time

    # Di VoiceQueue tanpa worker sekalipun, tidak boleh ada dua pesan pending dari kategori auto:<rule> yang sama!
    pending_sources = [m.source for _p, _s, m in vq._heap]
    assert len(pending_sources) == len(set(pending_sources)), (
        f"Kategori sama mengantre ganda di VoiceQueue: {pending_sources}"
    )
