"""Tes reproduksi & verifikasi Bug 17: penyimpanan log radio per sesi ke logs/<tanggal>_<jam>.log (UTF-8 LF)."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.config import AlertsConfig, AppConfig
from app.engineer.alerts import AutoRadioEngine
from app.main import create_app
from app.session_log import attach_session_file_logger, detach_session_file_logger
from app.state.pipeline import TelemetryPipeline
from app.udp.recorder import iter_recorded_packets
from app.voice.queue import VoicePriority, VoiceQueue
from tools.synth_session import simulate_session


def _latest_real_recording() -> Path | None:
    rec_dir = REPO_ROOT / "recordings"
    if not rec_dir.exists():
        return None
    race1 = rec_dir / "20261127_213745_session.bin"
    if race1.exists():
        return race1
    files = sorted(rec_dir.glob("*.bin"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0] if files else None


def test_logs_dir_in_gitignore() -> None:
    gi = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
    lines = [line.strip() for line in gi.splitlines()]
    assert "logs/" in lines


def test_session_radio_log_file_utf8_lf_and_rotates_per_session(tmp_path: Path) -> None:
    logs_dir = tmp_path / "logs"
    app = create_app(
        AppConfig(),
        enable_udp=False,
        enable_file_log=True,
        logs_dir=logs_dir,
        mock_voice=True,
        db_path=tmp_path / "test.db",
    )

    sim1 = simulate_session(
        target_player_laps=1,
        tick_hz=20.0,
        num_active_cars=2,
        session_uid=111111,
        enable_safety_car=False,
        enable_pit_stop=False,
    )
    sim2 = simulate_session(
        target_player_laps=1,
        tick_hz=20.0,
        num_active_cars=2,
        session_uid=222222,
        enable_safety_car=False,
        enable_pit_stop=False,
    )

    with TestClient(app) as client:
        first_log_path: Path | None = app.state.session_log_path
        assert first_log_path is not None
        assert first_log_path.parent == logs_dir
        assert re.match(r"^\d{8}_\d{6}\.log$", first_log_path.name)

        # Sesi #1 masuk + PTT release + radio otomatis + pelatih
        for rec in sim1.packets[:10]:
            app.state.pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)
        app.state.voice_service.process_ptt_release()
        app.state.voice_queue.enqueue(VoicePriority.CRITICAL, "auto:tyre_wear", "Wear ban FL 65 persen.")
        app.state.voice_queue.enqueue(VoicePriority.COACH, "coach", "T3, brake 15 meter lebih awal.")

        # Sesi #2 baru masuk (session_uid berubah) -> otomatis rotasi ke file log baru!
        for rec in sim2.packets[:10]:
            app.state.pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)
        second_log_path: Path | None = app.state.session_log_path
        assert second_log_path is not None
        assert second_log_path != first_log_path
        app.state.voice_queue.enqueue(VoicePriority.INFO, "auto:drs_ahead", "DRS range ke depan, gap 0,7 detik.")

        assert client.get("/api/health").status_code == 200

    raw1 = first_log_path.read_bytes()
    assert not raw1.startswith(b"\xef\xbb\xbf"), "File log tidak boleh mengandung UTF-8 BOM"
    assert b"\r\n" not in raw1, "File log wajib memakai akhir baris LF (tanpa CRLF)"
    content1 = raw1.decode("utf-8")
    assert '[STT] "Gimana kondisi ban' in content1
    assert "[VOICE LATENCY]" in content1
    assert "[VOICE ENGINEER/engineer]" in content1
    assert "[VOICE CRITICAL/auto:tyre_wear] Wear ban FL 65 persen." in content1
    assert "[VOICE COACH/coach] T3, brake 15 meter lebih awal." in content1

    raw2 = second_log_path.read_bytes()
    assert not raw2.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" not in raw2
    content2 = raw2.decode("utf-8")
    assert "Sesi F1 berganti (session_uid=222222)" in content2
    assert "[VOICE INFO/auto:drs_ahead] DRS range ke depan, gap 0,7 detik." in content2


def test_bug17_real_recording_writes_session_log(tmp_path: Path) -> None:
    rec_path = _latest_real_recording()
    if rec_path is None:
        pytest.skip("Belum ada rekaman asli di recordings/*.bin")

    log_path, handler = attach_session_file_logger(tmp_path / "logs")
    try:
        alerts = AutoRadioEngine(config=AlertsConfig(), voice_queue=VoiceQueue())
        pipeline = TelemetryPipeline(expected_format=2025, alerts=alerts)
        for rec in iter_recorded_packets(rec_path):
            pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)
    finally:
        detach_session_file_logger(handler)

    assert log_path.is_file()
    raw_bytes = log_path.read_bytes()
    assert not raw_bytes.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" not in raw_bytes
    content = raw_bytes.decode("utf-8")
    assert "Log radio sesi disimpan ke" in content
    assert "[VOICE " in content
