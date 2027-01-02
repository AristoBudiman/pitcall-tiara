"""Pengelolaan lap acuan (best lap) dan lap ideal berbasis mini-sektor terbaik."""

from __future__ import annotations

import math
from bisect import bisect_left
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from app.coach.corners import CornerDefinition, corners_look_partial, detect_corners
from app.store.db import TelemetryStore
from app.store.traces import ResampledTrace

ReferenceMode = Literal["best", "ideal"]


@dataclass(slots=True)
class ReferenceLap:
    """Lap acuan untuk delta live, deteksi tikungan, dan perbandingan pelatih AI."""

    mode: ReferenceMode
    track_id: int
    team_id: int | None
    formula: int | None
    lap_id: int | None
    lap_time_ms: int
    source_lap_ids: list[int]
    trace: ResampledTrace


def build_ideal_trace(
    traces: Sequence[ResampledTrace],
    *,
    mini_sector_m: float = 75.0,
) -> tuple[ResampledTrace, int]:
    """Bangun lap ideal dengan memilih segmen mini-sektor tercepat dari kumpulan jejak lap valid."""
    valid_traces = [t for t in traces if len(t.distances) >= 10]
    if not valid_traces:
        raise ValueError("Tidak ada jejak valid untuk membangun lap ideal")

    if len(valid_traces) == 1:
        t0 = valid_traces[0]
        lap_ms = round((t0.times_s[-1] - t0.times_s[0]) * 1000.0)
        return t0, max(0, lap_ms)

    step_m = max(0.5, float(valid_traces[0].step_m or 2.0))
    track_len = max(t.track_length_m for t in valid_traces)
    d_start = max(t.distances[0] for t in valid_traces)
    d_end = min(t.distances[-1] for t in valid_traces)

    if d_end <= d_start + step_m:
        best = min(valid_traces, key=lambda t: t.times_s[-1] - t.times_s[0])
        lap_ms = round((best.times_s[-1] - best.times_s[0]) * 1000.0)
        return best, max(0, lap_ms)

    # Gunakan grid jarak bersama dari trace pertama dalam rentang [d_start, d_end]
    k_start = math.ceil(d_start / step_m)
    k_end = math.floor(d_end / step_m)
    grid_dists = [round(k * step_m, 4) for k in range(k_start, k_end + 1)]
    n_pts = len(grid_dists)
    if n_pts < 4:
        best = min(valid_traces, key=lambda t: t.times_s[-1] - t.times_s[0])
        lap_ms = round((best.times_s[-1] - best.times_s[0]) * 1000.0)
        return best, max(0, lap_ms)

    # Pra-petakan indeks terdekat untuk setiap trace ke grid_dists
    def _index_map(trace: ResampledTrace) -> list[int]:
        idxs: list[int] = []
        dists = trace.distances
        last_i = len(dists) - 1
        for d in grid_dists:
            pos = bisect_left(dists, d)
            if pos <= 0:
                idxs.append(0)
            elif pos >= last_i:
                idxs.append(last_i)
            else:
                idxs.append(pos - 1 if (d - dists[pos - 1]) <= (dists[pos] - d) else pos)
        return idxs

    trace_maps = [_index_map(t) for t in valid_traces]

    ms_len = max(30.0, float(mini_sector_m))
    total_span = grid_dists[-1] - grid_dists[0]
    n_sectors = max(1, int(round(total_span / ms_len)))
    actual_len = total_span / n_sectors

    # Pilih trace tercepat pada setiap mini-sektor
    distances: list[float] = []
    times_s: list[float] = []
    speed: list[float] = []
    throttle: list[float] = []
    brake: list[float] = []
    steer: list[float] = []
    gear: list[int] = []
    rpm: list[int] = []
    xs: list[float] = []
    zs: list[float] = []

    cumulative_t = 0.0
    for s_idx in range(n_sectors):
        seg_start = grid_dists[0] + s_idx * actual_len
        seg_end = grid_dists[-1] if s_idx == n_sectors - 1 else (grid_dists[0] + (s_idx + 1) * actual_len)
        i0 = bisect_left(grid_dists, seg_start)
        i1 = min(n_pts - 1, bisect_left(grid_dists, seg_end))
        if i1 <= i0:
            continue

        best_ti = 0
        best_dt = float("inf")
        for ti, tr in enumerate(valid_traces):
            m = trace_maps[ti]
            dt = tr.times_s[m[i1]] - tr.times_s[m[i0]]
            if 0.0 < dt < best_dt:
                best_dt = dt
                best_ti = ti

        win_tr = valid_traces[best_ti]
        win_map = trace_maps[best_ti]
        t_base = win_tr.times_s[win_map[i0]]

        j_start = i0 if not distances else (i0 + 1)
        for j in range(j_start, i1 + 1):
            src_i = win_map[j]
            local_dt = max(0.0, win_tr.times_s[src_i] - t_base)
            t_val = cumulative_t + local_dt
            if times_s and t_val < times_s[-1]:
                t_val = times_s[-1]
            distances.append(grid_dists[j])
            times_s.append(round(t_val, 4))
            speed.append(win_tr.speed[src_i])
            throttle.append(win_tr.throttle[src_i])
            brake.append(win_tr.brake[src_i])
            steer.append(win_tr.steer[src_i])
            gear.append(win_tr.gear[src_i])
            rpm.append(win_tr.rpm[src_i])
            xs.append(win_tr.x[src_i])
            zs.append(win_tr.z[src_i])

        if best_dt < float("inf"):
            cumulative_t += best_dt

    ideal = ResampledTrace(
        step_m=step_m,
        track_length_m=track_len,
        distances=distances,
        times_s=times_s,
        speed=speed,
        throttle=throttle,
        brake=brake,
        steer=steer,
        gear=gear,
        rpm=rpm,
        x=xs,
        z=zs,
    )
    ideal_ms = round((times_s[-1] - times_s[0]) * 1000.0) if len(times_s) >= 2 else 0
    return ideal, max(0, ideal_ms)


def resolve_reference_lap(
    store: TelemetryStore,
    *,
    track_id: int,
    team_id: int | None = None,
    formula: int | None = None,
    mode: str = "best",
    mini_sector_m: float = 75.0,
    session_uid: int | str | None = None,
    tyre_compound: int | None = None,
    exclude_lap1: bool = False,
    excluded_lap_numbers: set[int] | None = None,
) -> ReferenceLap | None:
    """Ambil lap acuan terbaik atau bangun lap ideal dari DB untuk (trek, mobil, sesi/kompon) yang valid.

    Hanya lap dengan jejak utuh yang dipakai; lap yang terekam separuh dilewati tanpa diubah.
    """
    normalized_mode: ReferenceMode = "ideal" if str(mode).lower() == "ideal" else "best"
    excl_nums = excluded_lap_numbers or set()
    session_uid_str = str(session_uid) if session_uid is not None else None

    def _filter_candidates(rows: list[dict[str, object]]) -> list[dict[str, object]]:
        out: list[dict[str, object]] = []
        for l in rows:
            if int(l.get("is_valid") or 0) != 1:
                continue
            if int(l.get("is_pit_lap") or 0) != 0:
                continue
            if int(l.get("lap_time_ms") or 0) <= 0:
                continue
            if formula is not None and int(l.get("formula") or 0) != formula:
                continue
            lnum = int(l.get("lap_number") or 0)
            if exclude_lap1 and lnum <= 1:
                continue
            if session_uid_str is not None and str(l.get("session_uid") or "") == session_uid_str and lnum in excl_nums:
                continue
            out.append(l)
        return out

    all_laps = store.list_laps(track_id=track_id, team_id=team_id, valid_only=True)
    clean_laps = [l for l in _filter_candidates(all_laps) if store.lap_trace_complete(int(l["id"]))]
    if not clean_laps:
        return None

    # Prioritaskan sesi & kompon ban sama; fallback ke kompon sama di sesi lain, lalu semua lap bersih
    candidates = clean_laps
    if session_uid_str is not None:
        same_sess = [l for l in clean_laps if str(l.get("session_uid") or "") == session_uid_str]
        if tyre_compound is not None and tyre_compound > 0:
            same_sess_comp = [l for l in same_sess if int(l.get("tyre_compound") or 0) == tyre_compound]
            same_comp = [l for l in clean_laps if int(l.get("tyre_compound") or 0) == tyre_compound]
            candidates = same_sess_comp or same_sess or same_comp or clean_laps
        elif same_sess:
            candidates = same_sess
    elif tyre_compound is not None and tyre_compound > 0:
        same_comp = [l for l in clean_laps if int(l.get("tyre_compound") or 0) == tyre_compound]
        if same_comp:
            candidates = same_comp

    if normalized_mode == "best":
        best = min(candidates, key=lambda l: int(l["lap_time_ms"]))
        trace = store.get_lap_trace(int(best["id"]))
        if trace is None or not trace.distances:
            return None
        return ReferenceLap(
            mode="best",
            track_id=track_id,
            team_id=team_id,
            formula=formula,
            lap_id=int(best["id"]),
            lap_time_ms=int(best["lap_time_ms"]),
            source_lap_ids=[int(best["id"])],
            trace=trace,
        )

    traces: list[ResampledTrace] = []
    source_ids: list[int] = []
    for lap in candidates:
        tr = store.get_lap_trace(int(lap["id"]))
        if tr is not None and len(tr.distances) >= 10:
            traces.append(tr)
            source_ids.append(int(lap["id"]))

    if not traces:
        return None

    ideal_trace, ideal_ms = build_ideal_trace(traces, mini_sector_m=mini_sector_m)
    if ideal_ms <= 0:
        ideal_ms = min(int(l["lap_time_ms"]) for l in candidates)

    return ReferenceLap(
        mode="ideal",
        track_id=track_id,
        team_id=team_id,
        formula=formula,
        lap_id=source_ids[0] if len(source_ids) == 1 else None,
        lap_time_ms=ideal_ms,
        source_lap_ids=source_ids,
        trace=ideal_trace,
    )


def corners_for_track(
    store: TelemetryStore,
    track_id: int,
    ref: ReferenceLap | None = None,
) -> list[CornerDefinition]:
    """Tikungan tersimpan, kecuali bila daftarnya ternyata berasal dari jejak separuh dan sudah ada lap acuan yang utuh."""
    saved = [CornerDefinition.from_dict(r) for r in store.get_corners(track_id)]
    if not saved:
        return []
    ref = ref or resolve_reference_lap(store, track_id=track_id)
    detected = detect_corners(ref.trace) if ref is not None else []
    return detected if corners_look_partial(saved, detected) else saved


__all__ = ["ReferenceLap", "ReferenceMode", "build_ideal_trace", "corners_for_track", "resolve_reference_lap"]
