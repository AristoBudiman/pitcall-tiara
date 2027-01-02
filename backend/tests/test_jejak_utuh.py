"""Jejak lap yang tidak utuh tidak boleh menjadi bentuk lintasan, lap acuan, atau dasar tikungan."""

from __future__ import annotations

import math
import sys
from dataclasses import replace
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.coach.corners import detect_corners
from app.coach.cues import CoachEngine
from app.coach.reference import corners_for_track, resolve_reference_lap
from app.config import CoachConfig
from app.parser.dispatcher import PacketDispatcher
from app.parser.packets import PacketEventData, PacketLapData, PacketSessionData
from app.state.pipeline import TelemetryPipeline
from app.store.db import TelemetryStore
from app.store.traces import RawTraceSample, compress_trace, decompress_trace, resample_trace, trace_is_complete
from tools.synth_session import simulate_session

L = 5000.0


def sampel(dari: float = 0.0, sampai: float = L, *, lubang: tuple[float, float] | None = None, t0: float | None = None, langkah: float = 1.4) -> list[RawTraceSample]:
    out, d, i = [], dari, 0
    while d <= sampai:
        if lubang is None or not lubang[0] < d < lubang[1]:
            u = 2 * math.pi * d / L
            t = d / 62.0 if t0 is None else t0 + (d - dari) / 62.0
            out.append(RawTraceSample(d, round(t, 3), round(220 + 80 * math.sin(7 * u)), 1.0, 0.0, 0.1 * math.sin(5 * u), 6, 10000 + int(900 * math.sin(40 * u)) + i % 3, 800 * math.cos(u), 500 * math.sin(u), i, t))
        d += langkah
        i += 1
    return out


@pytest.mark.parametrize("panjang", [L, None])
def test_ukuran_kelengkapan(panjang: float | None) -> None:
    def utuh(s: list[RawTraceSample], ms: int = round(L / 62 * 1000)) -> bool:
        t = resample_trace(s, track_length_m=panjang)
        hasil = trace_is_complete(t, ms)
        assert trace_is_complete(decompress_trace(compress_trace(t)), ms) is hasil   # data tersimpan dinilai sama
        return hasil

    assert utuh(sampel())
    assert not utuh(sampel(2500))
    assert not utuh(sampel(700))
    assert not utuh(sampel(sampai=3000))
    assert not utuh(sampel(lubang=(2000, 2600)))
    assert utuh(sampel(lubang=(2000, 2060)))      # paket hilang sebentar
    assert utuh(sampel(langkah=9.0))              # kecepatan kirim rendah
    assert utuh(sampel(250, t0=0.8), ms=round((0.8 + (L - 250) / 62) * 1000))   # grid di depan garis start
    assert not utuh([])


def jalankan(pipe: TelemetryPipeline, paket: list, dari: int = 0, sampai: int | None = None) -> list:
    lap = []
    for r in paket[dari:sampai]:
        u = pipe.ingest_raw(r.data, timestamp_ns=r.timestamp_ns)
        if u is not None and u.completed_lap is not None:
            lap.append((u.completed_lap, list(pipe.state.track_outline)))
    return lap


def sesi(laps: int = 3, **k):
    k.setdefault("enable_pit_stop", False)
    return simulate_session(target_player_laps=laps, num_active_cars=1, enable_safety_car=False, tick_hz=10.0, **k)


def titik_di(sim, lap: int, bagian: float) -> int:
    """Nomor paket saat pemain sampai di bagian tertentu dari sebuah lap."""
    d = PacketDispatcher(expected_format=2025)
    for i, r in enumerate(sim.packets):
        p = d.dispatch(r.data)
        if isinstance(p, PacketLapData) and p.lap_data[0].current_lap_num == lap and p.lap_data[0].lap_distance >= bagian * sim.track_length_m:
            return i
    raise AssertionError("titik tidak ditemukan")


def menutup(garis: list, sim) -> bool:
    """Ujung bentuknya bertemu lagi, jadi bukan separuh lintasan."""
    return math.dist(garis[0], garis[-1]) < sim.track_length_m * 0.08


@pytest.mark.parametrize("bagian", [0.3, 0.5, 0.95])
def test_dibuka_di_tengah_lap(tmp_path: Path, bagian: float) -> None:
    sim = sesi()
    store = TelemetryStore(tmp_path / "a.db")
    pipe = TelemetryPipeline(store=store, coach=CoachEngine(store=store, config=CoachConfig()))
    lap = jalankan(pipe, sim.packets, titik_di(sim, 1, bagian))
    (satu, garis1), (_, garis2) = lap[:2]
    assert garis1 == [] and menutup(garis2, sim)
    # waktunya dari game, jadi tetap tersimpan dan tetap sah
    assert satu.is_valid and satu.lap_time_ms == sim.player_completed_laps_ms[0]
    baris = store.list_laps(with_trace=True)
    assert [b["trace_complete"] for b in baris] == [False, True, True]
    assert baris[0]["is_valid"] == 1
    ref = resolve_reference_lap(store, track_id=satu.track_id)
    assert ref is not None and baris[0]["id"] not in ref.source_lap_ids


def test_dibuka_sejak_awal_dan_bentuk_tidak_berganti_tiap_lap() -> None:
    sim = sesi()
    garis = [g for _, g in jalankan(TelemetryPipeline(), sim.packets)]
    assert menutup(garis[0], sim) and garis[0] == garis[1] == garis[2]


def test_dibuka_ulang_di_tengah_balapan(tmp_path: Path) -> None:
    sim, db = sesi(4), tmp_path / "b.db"
    a, b = titik_di(sim, 2, 0.4), titik_di(sim, 3, 0.6)
    store = TelemetryStore(db)
    jalankan(TelemetryPipeline(store=store, coach=CoachEngine(store=store, config=CoachConfig())), sim.packets, 0, a)
    store.close()
    store = TelemetryStore(db)
    coach = CoachEngine(store=store, config=CoachConfig())
    pipe = TelemetryPipeline(store=store, coach=coach)
    lap = jalankan(pipe, sim.packets, b)
    assert coach.reference is not None and trace_is_complete(coach.reference.trace)
    assert lap[0][1] == [] and menutup(lap[1][1], sim)


def test_lap_tercepat_yang_separuh_tetap_menjadi_waktu_terbaik(tmp_path: Path) -> None:
    sim = sesi()
    store = TelemetryStore(tmp_path / "c.db")
    coach = CoachEngine(store=store, config=CoachConfig())
    pipe = TelemetryPipeline(store=store, coach=coach)
    d = PacketDispatcher(expected_format=2025)
    d.dispatch(sim.packets[0].data)
    jalankan(pipe, sim.packets, titik_di(sim, 1, 0.5), titik_di(sim, 3, 0.2))
    lap2 = store.list_laps(with_trace=True)[1]
    cepat = replace(jalankan(TelemetryPipeline(), sim.packets, titik_di(sim, 1, 0.5))[0][0], lap_number=9, lap_time_ms=lap2["lap_time_ms"] - 4000)
    store.save_lap(cepat)
    coach.on_lap_completed(pipe.state, cepat)
    assert pipe.state.best_lap_ms == cepat.lap_time_ms
    assert coach.reference is not None and coach.reference.lap_time_ms == lap2["lap_time_ms"]


def test_flashback_dan_pit_tidak_ditolak() -> None:
    sim = sesi(3, include_flashback=True, enable_pit_stop=True, pit_lap=1)
    lap = jalankan(TelemetryPipeline(), sim.packets)
    assert [trace_is_complete(x.trace, x.lap_time_ms) for x, _ in lap] == [True, True, True]
    assert lap[0][0].is_pit_lap and lap[0][1]
    assert lap[1][1] != lap[0][1] and lap[2][1] == lap[1][1]   # jalur pit diganti sekali oleh lap bersih


def test_flashback_melewati_garis_start_menyambung_lap_lama() -> None:
    """Lap 2 baru berjalan sebentar, lalu pemain mundur ke akhir lap 1: lap 1 tetap punya jejak utuh."""
    sim = sesi(2)
    a, b = titik_di(sim, 1, 0.9), titik_di(sim, 2, 0.05)
    pipe = TelemetryPipeline()
    jalankan(pipe, sim.packets, 0, b)
    d, lap = PacketDispatcher(expected_format=2025), []
    for r in sim.packets[a:b]:
        p = d.dispatch(r.data)
        if p is None or isinstance(p, (PacketEventData, PacketSessionData)):
            continue
        p = replace(p, header=replace(p.header, overall_frame_identifier=p.header.overall_frame_identifier + 100_000))
        pipe.state.update(p)
        u = pipe.tracker.process(pipe.state, p)
        if u.completed_lap is not None:
            lap.append(u.completed_lap)
    assert len(lap) == 1 and lap[0].lap_number == 1
    assert trace_is_complete(lap[0].trace, lap[0].lap_time_ms)


def test_ganti_sirkuit_mengosongkan_bentuk() -> None:
    pipe = TelemetryPipeline()
    a, b = sesi(1), sesi(2, session_uid=77, track_length_m=3600.0)
    jalankan(pipe, a.packets)
    assert pipe.state.track_outline
    jalankan(pipe, b.packets, 0, titik_di(b, 1, 0.5))
    assert pipe.state.track_outline == []
    assert menutup(jalankan(pipe, b.packets, titik_di(b, 1, 0.5))[0][1], b)


def test_data_lama_diperbaiki_saat_dibaca_tanpa_mengubahnya(tmp_path: Path) -> None:
    sim = sesi()
    store = TelemetryStore(tmp_path / "d.db")
    utuh = jalankan(TelemetryPipeline(), sim.packets)[1][0]
    separuh = jalankan(TelemetryPipeline(), sim.packets, titik_di(sim, 1, 0.5))[0][0]
    store.save_lap(replace(separuh, lap_time_ms=utuh.lap_time_ms - 3000))
    sudut = [c.to_dict() for c in detect_corners(separuh.trace)]
    store.save_corners(utuh.track_id, sudut)
    assert resolve_reference_lap(store, track_id=utuh.track_id) is None
    assert len(corners_for_track(store, utuh.track_id)) == len(sudut)   # belum ada yang lebih baik
    store.save_lap(utuh)
    benar = detect_corners(utuh.trace)
    assert len(benar) > len(sudut)
    assert corners_for_track(store, utuh.track_id) == benar
    assert len(store.get_corners(utuh.track_id)) == len(sudut) and len(store.list_laps()) == 2
    # nama yang diubah pemakai berarti daftarnya sengaja dibuat begitu
    store.save_corners(utuh.track_id, [{**c, "name": f"Tikungan {c['corner_number']}"} for c in sudut])
    assert len(corners_for_track(store, utuh.track_id)) == len(sudut)
