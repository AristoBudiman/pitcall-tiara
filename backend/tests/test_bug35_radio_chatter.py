"""Tes reproduksi & verifikasi Bug 35:
Kabar otomatis race engineer ala F1 (`engineer.radio_chatter = off | minimal | normal | full`):
- Update tiap lap di lintasan lurus aman (throttle penuh, setir lurus, bukan di zona pengereman)
- Panggilan kejadian (last lap, fastest lap, perubahan posisi, cuaca, dll.)
- Prioritas UPDATE di bawah ENGINEER & CRITICAL, di atas COACH
- Koordinasi anti-tumpang tindih dengan CoachEngine
- Jadwal pesan wajar (~1-3 pesan/lap) pada rekaman balapan asli terbaru tanpa jatuh di zona pengereman.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.coach.corners import CornerDefinition
from app.coach.cues import CoachEngine
from app.config import AlertsConfig, CoachConfig, EngineerConfig
from app.engineer.alerts import AutoRadioEngine
from app.state.pipeline import TelemetryPipeline
from app.store.db import TelemetryStore
from app.udp.recorder import iter_recorded_packets
from app.voice.queue import VoicePriority, VoiceQueue


def _latest_real_recording() -> Path | None:
    rec_dir = REPO_ROOT / "recordings"
    if not rec_dir.exists():
        return None
    files = sorted(rec_dir.glob("*.bin"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0] if files else None


def test_engineer_config_radio_chatter_validation_and_priority_order() -> None:
    assert EngineerConfig().radio_chatter == "normal"
    for mode in ("off", "minimal", "normal", "full"):
        assert EngineerConfig(radio_chatter=mode).radio_chatter == mode
    with pytest.raises(ValueError):
        EngineerConfig(radio_chatter="invalid")

    # Prioritas: ENGINEER > CRITICAL > UPDATE > COACH > INFO
    assert int(VoicePriority.ENGINEER) < int(VoicePriority.CRITICAL)
    assert int(VoicePriority.CRITICAL) < int(VoicePriority.UPDATE)
    assert int(VoicePriority.UPDATE) < int(VoicePriority.COACH)
    assert int(VoicePriority.COACH) < int(VoicePriority.INFO)


def test_coach_stays_quiet_when_engineer_update_is_busy(tmp_path: Path) -> None:
    store = TelemetryStore(tmp_path / "t.db")
    store.init_db()
    try:
        vq = VoiceQueue()
        coach = CoachEngine(store=store, config=CoachConfig(), voice_queue=vq)
        pipeline = TelemetryPipeline(expected_format=2025, store=store, coach=coach)

        vq.enqueue(VoicePriority.UPDATE, "auto:lap_update", "P1. Belakang Norris 4 detik. Sisa 3 lap lagi.")
        assert vq.is_update_busy is True
        assert coach.quiet_reason(pipeline.state) == "engineer_update"

        vq.clear_pending()
        assert vq.is_update_busy is False
    finally:
        store.close()


def test_bug35_real_recording_schedule_normal_vs_off_and_no_brake_zone(tmp_path: Path) -> None:
    rec_path = _latest_real_recording()
    if rec_path is None:
        pytest.skip("Belum ada rekaman asli di recordings/*.bin")

    store = TelemetryStore(tmp_path / "coach.db")
    store.init_db()
    try:
        vq = VoiceQueue(history_maxlen=500)
        coach = CoachEngine(store=store, config=CoachConfig(), voice_queue=vq)
        alerts = AutoRadioEngine(
            config=AlertsConfig(),
            voice_queue=vq,
            radio_chatter="normal",
            corners_provider=lambda: coach.corners,
        )
        pipeline = TelemetryPipeline(
            expected_format=2025,
            store=store,
            coach=coach,
            alerts=alerts,
        )

        emitted = []
        orig_proc = alerts.process

        def _cap(state, *, packet=None, session_reset=False):
            res = orig_proc(state, packet=packet, session_reset=session_reset)
            emitted.extend(res)
            return res

        alerts.process = _cap  # type: ignore[method-assign]

        for rec in iter_recorded_packets(rec_path):
            pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)
            # Simulasikan worker mengambil pesan secara periodik agar queue tidak menumpuk
            if vq.pending_count() > 0:
                vq.pop_next()

        lap_updates = [a for a in emitted if a.rule == "lap_update"]
        last_laps = [a for a in emitted if a.rule == "last_lap"]
        assert len(lap_updates) >= 2, f"Harus ada update lap di mode normal: {emitted}"
        assert len(last_laps) == 1, f"Harus ada tepat 1 panggilan last_lap: {last_laps}"

        # Tidak ada lap_update yang jatuh di zona pengereman
        for a in lap_updates:
            assert a.details.get("on_straight") is True
            assert a.details.get("in_brake_zone") is False
            assert a.priority == VoicePriority.UPDATE

        # Per lap jumlah pesan normal wajar (<= 4 pesan/lap)
        by_lap: dict[int, int] = {}
        for a in emitted:
            by_lap[a.lap_num] = by_lap.get(a.lap_num, 0) + 1
        assert all(cnt <= 4 for cnt in by_lap.values()), f"Terlalu banyak pesan per lap: {by_lap}"

        # Mode off tidak boleh memicu lap_update atau last_lap
        alerts_off = AutoRadioEngine(config=AlertsConfig(), voice_queue=VoiceQueue(), radio_chatter="off")
        pl_off = TelemetryPipeline(expected_format=2025, alerts=alerts_off)
        emitted_off = []
        orig_off = alerts_off.process

        def _cap_off(state, *, packet=None, session_reset=False):
            res = orig_off(state, packet=packet, session_reset=session_reset)
            emitted_off.extend(res)
            return res

        alerts_off.process = _cap_off  # type: ignore[method-assign]
        for rec in iter_recorded_packets(rec_path):
            pl_off.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)
        assert not any(a.rule in ("lap_update", "last_lap", "fastest_lap", "position_change") for a in emitted_off)
    finally:
        store.close()
