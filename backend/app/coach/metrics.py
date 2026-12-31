"""Perhitungan metrik per tikungan dan ringkasan tikungan terburuk."""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Any

from app.coach.corners import CornerDefinition
from app.store.traces import ResampledTrace, interpolate_time_at_distance


@dataclass(slots=True)
class CornerMetrics:
    """Metrik performa satu tikungan dibanding lap acuan."""

    corner_number: int
    name: str
    brake_start_m: float | None
    ref_brake_start_m: float | None
    brake_delta_m: float | None
    brake_peak: float
    ref_brake_peak: float
    brake_duration_m: float
    min_speed_kph: float
    ref_min_speed_kph: float
    min_speed_delta_kph: float
    throttle_on_m: float | None
    ref_throttle_on_m: float | None
    throttle_delta_m: float | None
    exit_speed_kph: float
    ref_exit_speed_kph: float
    exit_speed_delta_kph: float
    min_gear: int
    ref_min_gear: int
    time_loss_s: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _slice_indices(trace: ResampledTrace, start_m: float, end_m: float) -> tuple[int, int] | None:
    dists = trace.distances
    if not dists:
        return None
    i0 = bisect_left(dists, start_m)
    i1 = bisect_left(dists, end_m)
    i0 = max(0, min(len(dists) - 1, i0))
    i1 = max(i0, min(len(dists) - 1, i1))
    if i1 <= i0:
        return None
    return i0, i1


def _speed_at_distance(trace: ResampledTrace, distance_m: float) -> float:
    dists = trace.distances
    if not dists:
        return 0.0
    if distance_m <= dists[0]:
        return trace.speed[0]
    if distance_m >= dists[-1]:
        return trace.speed[-1]
    pos = bisect_left(dists, distance_m)
    if pos == 0:
        return trace.speed[0]
    d0, d1 = dists[pos - 1], dists[pos]
    if abs(d1 - d0) <= 1e-6:
        return trace.speed[pos]
    t = (distance_m - d0) / (d1 - d0)
    return trace.speed[pos - 1] + (trace.speed[pos] - trace.speed[pos - 1]) * t


def _extract_single_trace_metrics(
    trace: ResampledTrace,
    corner: CornerDefinition,
    *,
    brake_threshold: float = 0.15,
    throttle_on_threshold: float = 0.30,
    search_pre_m: float = 65.0,
    search_post_m: float = 120.0,
) -> tuple[float | None, float, float, float, int, float | None, float]:
    """Ekstrak (brake_start_m, brake_peak, brake_duration_m, min_speed, min_gear, throttle_on_m, exit_speed)."""
    win_start = max(0.0, corner.brake_start_m - search_pre_m)
    win_end = min(trace.distances[-1], corner.exit_end_m + search_post_m)
    span = _slice_indices(trace, win_start, win_end)
    if span is None:
        return None, 0.0, 0.0, 0.0, 0, None, 0.0
    i0, i1 = span

    # 1. Titik rem, peak, durasi (dalam jendela sebelum throttle_on + margin)
    brake_start_m: float | None = None
    brake_end_m: float | None = None
    brake_peak = 0.0
    brake_limit_m = corner.apex_m + 60.0
    for i in range(i0, i1 + 1):
        d = trace.distances[i]
        if d > brake_limit_m and brake_start_m is not None:
            break
        b = trace.brake[i]
        if b > brake_peak:
            brake_peak = b
        if b >= brake_threshold:
            if brake_start_m is None:
                brake_start_m = d
            brake_end_m = d

    brake_duration_m = (
        max(0.0, brake_end_m - brake_start_m)
        if (brake_start_m is not None and brake_end_m is not None)
        else 0.0
    )

    # 2. Apex / min speed dan min gear di sekitar [brake_start - 20, throttle_on + 60]
    apex_start_m = max(win_start, (brake_start_m or corner.brake_start_m) - 10.0)
    apex_end_m = min(win_end, corner.throttle_on_m + 60.0)
    apex_span = _slice_indices(trace, apex_start_m, apex_end_m) or (i0, i1)
    a0, a1 = apex_span
    apex_i = a0
    min_speed = trace.speed[a0]
    min_gear = trace.gear[a0]
    for i in range(a0, a1 + 1):
        if trace.speed[i] < min_speed:
            min_speed = trace.speed[i]
            apex_i = i
        if trace.gear[i] > 0 and (min_gear <= 0 or trace.gear[i] < min_gear):
            min_gear = trace.gear[i]

    # 3. Throttle-on point setelah apex
    throttle_on_m: float | None = None
    for i in range(apex_i, i1 + 1):
        if trace.throttle[i] >= throttle_on_threshold and trace.brake[i] < brake_threshold:
            throttle_on_m = trace.distances[i]
            break

    # 4. Exit speed (+100 m sesudah apex acuan)
    exit_probe_m = min(trace.distances[-1], corner.apex_m + 100.0)
    exit_speed = _speed_at_distance(trace, exit_probe_m)

    return (
        round(brake_start_m, 1) if brake_start_m is not None else None,
        round(brake_peak, 3),
        round(brake_duration_m, 1),
        round(min_speed, 1),
        int(min_gear),
        round(throttle_on_m, 1) if throttle_on_m is not None else None,
        round(exit_speed, 1),
    )


def analyze_corner(
    corner: CornerDefinition,
    lap_trace: ResampledTrace,
    ref_trace: ResampledTrace,
) -> CornerMetrics:
    """Hitung metrik satu tikungan dan time loss lap terhadap lap acuan."""
    if not lap_trace.distances or not ref_trace.distances:
        return CornerMetrics(
            corner_number=corner.corner_number,
            name=corner.name,
            brake_start_m=None,
            ref_brake_start_m=corner.brake_start_m,
            brake_delta_m=None,
            brake_peak=0.0,
            ref_brake_peak=0.0,
            brake_duration_m=0.0,
            min_speed_kph=0.0,
            ref_min_speed_kph=0.0,
            min_speed_delta_kph=0.0,
            throttle_on_m=None,
            ref_throttle_on_m=corner.throttle_on_m,
            throttle_delta_m=None,
            exit_speed_kph=0.0,
            ref_exit_speed_kph=0.0,
            exit_speed_delta_kph=0.0,
            min_gear=0,
            ref_min_gear=0,
            time_loss_s=0.0,
        )

    b_lap, bp_lap, bd_lap, v_lap, g_lap, thr_lap, ex_lap = _extract_single_trace_metrics(lap_trace, corner)
    b_ref, bp_ref, _bd_ref, v_ref, g_ref, thr_ref, ex_ref = _extract_single_trace_metrics(ref_trace, corner)

    # Time loss dihitung dari sebelum titik rem hingga akhir zona keluar (+40 m margin)
    d_min = max(lap_trace.distances[0], ref_trace.distances[0])
    d_max = min(lap_trace.distances[-1], ref_trace.distances[-1])
    seg_start = max(d_min, corner.brake_start_m - 40.0)
    seg_end = min(d_max, max(corner.exit_end_m, corner.apex_m + 100.0) + 40.0)

    time_loss_s = 0.0
    if seg_end > seg_start:
        t_lap_0 = interpolate_time_at_distance(lap_trace, seg_start)
        t_lap_1 = interpolate_time_at_distance(lap_trace, seg_end)
        t_ref_0 = interpolate_time_at_distance(ref_trace, seg_start)
        t_ref_1 = interpolate_time_at_distance(ref_trace, seg_end)
        if None not in (t_lap_0, t_lap_1, t_ref_0, t_ref_1):
            assert t_lap_0 is not None and t_lap_1 is not None
            assert t_ref_0 is not None and t_ref_1 is not None
            time_loss_s = round((t_lap_1 - t_lap_0) - (t_ref_1 - t_ref_0), 4)

    brake_delta_m = (
        round(b_lap - b_ref, 1) if (b_lap is not None and b_ref is not None) else None
    )
    throttle_delta_m = (
        round(thr_lap - thr_ref, 1) if (thr_lap is not None and thr_ref is not None) else None
    )

    return CornerMetrics(
        corner_number=corner.corner_number,
        name=corner.name,
        brake_start_m=b_lap,
        ref_brake_start_m=b_ref,
        brake_delta_m=brake_delta_m,
        brake_peak=bp_lap,
        ref_brake_peak=bp_ref,
        brake_duration_m=bd_lap,
        min_speed_kph=v_lap,
        ref_min_speed_kph=v_ref,
        min_speed_delta_kph=round(v_lap - v_ref, 1),
        throttle_on_m=thr_lap,
        ref_throttle_on_m=thr_ref,
        throttle_delta_m=throttle_delta_m,
        exit_speed_kph=ex_lap,
        ref_exit_speed_kph=ex_ref,
        exit_speed_delta_kph=round(ex_lap - ex_ref, 1),
        min_gear=g_lap,
        ref_min_gear=g_ref,
        time_loss_s=time_loss_s,
    )


def analyze_lap_corners(
    corners: Sequence[CornerDefinition],
    lap_trace: ResampledTrace,
    ref_trace: ResampledTrace,
) -> list[CornerMetrics]:
    """Analisis seluruh tikungan dalam satu lap terhadap lap acuan."""
    return [analyze_corner(c, lap_trace, ref_trace) for c in corners]


def summarize_worst_corners(
    metrics: Sequence[CornerMetrics],
    *,
    top_n: int = 3,
) -> list[CornerMetrics]:
    """Kembalikan maksimal top_n tikungan dengan time_loss_s terbesar (> 0)."""
    losing = [m for m in metrics if m.time_loss_s > 0.0]
    losing.sort(key=lambda m: m.time_loss_s, reverse=True)
    return losing[: max(0, top_n)]


__all__ = [
    "CornerMetrics",
    "analyze_corner",
    "analyze_lap_corners",
    "summarize_worst_corners",
]
