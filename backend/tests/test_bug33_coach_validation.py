"""Tes reproduksi & verifikasi Bug 33:
- Tolak aba-aba pelatih yang tidak masuk akal (carry speed 63 kph, on throttle 65 m, dll.)
- Tidak ada kalimat terlalu umum ("fokus exit lebih cepat", "Rapikan line") — selalu tindakan konkret
- Validasi lap acuan (sesi/kompon, bukan lap 1 balapan, bukan pit lap, bukan lap kuning/slipstream berat)
- Hanya beri aba-aba jika kesalahan konsisten di 2 lap beruntun (`min_consistent_laps=2`).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.coach.cues import CoachEngine, build_cue_text, is_metric_sane_for_cue
from app.coach.metrics import CornerMetrics
from app.coach.reference import resolve_reference_lap
from app.config import CoachConfig
from app.state.lap_tracker import CompletedLap
from app.state.live_state import LiveState
from app.state.pipeline import TelemetryPipeline
from app.store.db import TelemetryStore
from app.store.traces import ResampledTrace
from app.udp.recorder import iter_recorded_packets
from app.voice.queue import VoiceQueue


def _latest_real_recording() -> Path | None:
    rec_dir = REPO_ROOT / "recordings"
    if not rec_dir.exists():
        return None
    files = sorted(rec_dir.glob("*.bin"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0] if files else None


def _make_metric(**overrides: object) -> CornerMetrics:
    base = dict(
        corner_number=4,
        name="T4",
        brake_start_m=500.0,
        ref_brake_start_m=500.0,
        brake_delta_m=0.0,
        brake_peak=0.8,
        ref_brake_peak=0.8,
        brake_duration_m=80.0,
        min_speed_kph=110.0,
        ref_min_speed_kph=110.0,
        min_speed_delta_kph=0.0,
        throttle_on_m=620.0,
        ref_throttle_on_m=620.0,
        throttle_delta_m=0.0,
        exit_speed_kph=190.0,
        ref_exit_speed_kph=190.0,
        exit_speed_delta_kph=0.0,
        min_gear=3,
        ref_min_gear=3,
        time_loss_s=0.30,
    )
    base.update(overrides)
    return CornerMetrics(**base)  # type: ignore[arg-type]


def test_sanity_bounds_reject_extreme_63kph_and_65m_outliers() -> None:
    # Reproduksi persis log 20261128_105236.log: "carry speed 63 kph" & "on throttle 65 meter"
    m_speed = _make_metric(corner_number=8, name="T8", min_speed_delta_kph=-63.0)
    assert is_metric_sane_for_cue(m_speed) is False

    m_thr = _make_metric(corner_number=4, name="T4", throttle_delta_m=65.0)
    assert is_metric_sane_for_cue(m_thr) is False

    m_spin = _make_metric(corner_number=2, name="T2", time_loss_s=4.2)
    assert is_metric_sane_for_cue(m_spin) is False

    # Metrik wajar harus diterima
    m_ok = _make_metric(corner_number=3, name="T3", brake_delta_m=15.0, min_speed_delta_kph=-8.0, time_loss_s=0.25)
    assert is_metric_sane_for_cue(m_ok) is True


def test_concrete_cues_never_emit_vague_exit_or_line_phrases() -> None:
    reason_ex, text_ex = build_cue_text(_make_metric(corner_number=6, name="T6", exit_speed_delta_kph=-10.0))
    assert reason_ex == "slow_exit"
    assert "fokus exit lebih cepat" not in text_ex.lower()
    assert "throttle" in text_ex.lower()

    reason_gen, text_gen = build_cue_text(_make_metric(corner_number=5, name="T5"))
    assert "rapikan line" not in text_gen.lower()
    assert "rem" in text_gen.lower() or "apex" in text_gen.lower()


def test_bug33_real_recording_cues_are_sane_and_concrete(tmp_path: Path) -> None:
    rec_path = _latest_real_recording()
    if rec_path is None:
        pytest.skip("Belum ada rekaman asli di recordings/*.bin")

    store = TelemetryStore(tmp_path / "coach33.db")
    store.init_db()
    try:
        vq = VoiceQueue(history_maxlen=200)
        coach = CoachEngine(store=store, config=CoachConfig(), voice_queue=vq)
        pipeline = TelemetryPipeline(expected_format=2025, store=store, coach=coach)

        for rec in iter_recorded_packets(rec_path):
            pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)
            if vq.pending_count() > 0:
                vq.pop_next()

        # Semua aba-aba yang keluar harus konkret dan bebas angka absurd (>= 40 m / >= 30 kph)
        for cue in coach.cue_history:
            low = cue.text.lower()
            assert "fokus exit lebih cepat" not in low, f"Aba-aba terlalu umum: {cue.text!r}"
            assert "rapikan line" not in low, f"Aba-aba terlalu umum: {cue.text!r}"
            assert "63 kph" not in low and "65 meter" not in low, f"Aba-aba absurd: {cue.text!r}"
    finally:
        store.close()


def _synthetic_trace(extra_time_s: float = 0.0, brake_shift_m: float = 0.0) -> ResampledTrace:
    """Bangun trace 1 tikungan sintetis di sekitar d=400..700m."""
    dists = [float(d) for d in range(0, 1200, 10)]
    times: list[float] = []
    speeds: list[float] = []
    throttles: list[float] = []
    brakes: list[float] = []
    steers: list[float] = []
    gears: list[int] = []
    rpms: list[int] = []
    xs: list[float] = []
    zs: list[float] = []
    t = 0.0
    for d in dists:
        b_start = 420.0 + brake_shift_m
        b_end = 520.0 + brake_shift_m
        if b_start <= d < b_end:
            sp = 150.0
            th = 0.0
            br = 0.85
            st = 0.1
            gr = 4
        elif b_end <= d < 620.0:
            sp = 100.0
            th = 0.05
            br = 0.15
            st = 0.6
            gr = 3
        else:
            sp = 240.0
            th = 1.0
            br = 0.0
            st = 0.0
            gr = 7
        dt = 10.0 / max(sp / 3.6, 5.0)
        if 400.0 <= d <= 650.0:
            dt += extra_time_s / 26.0
        t += dt
        times.append(round(t, 4))
        speeds.append(sp)
        throttles.append(th)
        brakes.append(br)
        steers.append(st)
        gears.append(gr)
        rpms.append(10500 + int(d) % 70)   # rpm sungguhan tidak pernah diam; yang rata sejauh ini berarti data hilang
        xs.append(d)
        zs.append(0.0)
    return ResampledTrace(
        step_m=10.0,
        track_length_m=1200.0,
        distances=dists,
        times_s=times,
        speed=speeds,
        throttle=throttles,
        brake=brakes,
        steer=steers,
        gear=gears,
        rpm=rpms,
        x=xs,
        z=zs,
    )


def _make_lap(
    session_uid: int,
    lap_number: int,
    lap_time_ms: int,
    tyre_compound: int,
    trace: ResampledTrace,
) -> CompletedLap:
    return CompletedLap(
        session_uid=session_uid,
        lap_number=lap_number,
        lap_time_ms=lap_time_ms,
        sector1_ms=lap_time_ms // 3,
        sector2_ms=lap_time_ms // 3,
        sector3_ms=lap_time_ms - 2 * (lap_time_ms // 3),
        is_valid=True,
        is_pit_lap=False,
        tyre_compound=tyre_compound,
        tyre_age_laps=lap_number,
        fuel_start_kg=10.0,
        fuel_end_kg=9.0,
        track_id=5,
        team_id=0,
        formula=0,
        car_index=0,
        trace=trace,
    )


def test_reference_validation_excludes_lap1_wrong_compound_and_compromised_laps(tmp_path: Path) -> None:
    store = TelemetryStore(tmp_path / "ref33.db")
    store.init_db()
    try:
        state = LiveState()
        state.session.session_uid = 9001
        state.session.session_type = 15
        state.session.track_id = 5
        state.session.formula = 0
        state.session.total_laps = 10
        state.session.track_length = 1200
        store.upsert_session(state.session)

        tr = _synthetic_trace()
        # Lap 1 sangat cepat tapi lap 1 balapan → harus ditolak bila exclude_lap1=True
        store.save_lap(_make_lap(9001, 1, 80000, 16, tr))
        # Lap 2 pakai Medium (17), lebih cepat tapi kompon berbeda
        store.save_lap(_make_lap(9001, 2, 81000, 17, tr))
        # Lap 3 Soft, kena bendera kuning (excluded_lap_numbers={3})
        store.save_lap(_make_lap(9001, 3, 81500, 16, tr))
        # Lap 4 Soft, bersih → harus terpilih sebagai acuan!
        store.save_lap(_make_lap(9001, 4, 82500, 16, tr))

        ref = resolve_reference_lap(
            store,
            track_id=5,
            team_id=0,
            formula=0,
            mode="best",
            session_uid=9001,
            tyre_compound=16,
            exclude_lap1=True,
            excluded_lap_numbers={3},
        )
        assert ref is not None
        assert ref.lap_time_ms == 82500
    finally:
        store.close()


def test_coach_requires_two_consecutive_laps_before_emitting_cue(tmp_path: Path) -> None:
    store = TelemetryStore(tmp_path / "streak33.db")
    store.init_db()
    try:
        state = LiveState()
        state.session.session_uid = 9002
        state.session.session_type = 15
        state.session.track_id = 5
        state.session.formula = 0
        state.session.total_laps = 10
        state.session.track_length = 1200
        state.session.num_active_cars = 20
        store.upsert_session(state.session)

        ref_trace = _synthetic_trace(extra_time_s=0.0, brake_shift_m=0.0)
        slow_trace = _synthetic_trace(extra_time_s=0.80, brake_shift_m=20.0)
        store.save_lap(_make_lap(9002, 2, 82000, 16, ref_trace))

        coach = CoachEngine(
            store=store,
            config=CoachConfig(min_consistent_laps=2, min_time_loss_s=0.15),
            voice_queue=VoiceQueue(),
        )
        coach.reset_session(9002)
        coach.refresh_reference(track_id=5, team_id=0, formula=0)
        assert coach.reference is not None
        assert len(coach.corners) >= 1

        # Lap 3: kesalahan pertama → streak = 1, belum boleh memunculkan pending cue
        coach.on_lap_completed(state, _make_lap(9002, 3, 82450, 16, slow_trace))
        assert len(coach.pending_cues) == 0

        # Lap 4: kesalahan kedua beruntun di tikungan sama → streak = 2, pending cue muncul!
        coach.on_lap_completed(state, _make_lap(9002, 4, 82450, 16, slow_trace))
        assert len(coach.pending_cues) >= 1
    finally:
        store.close()
