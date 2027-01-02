"""Resampling jejak lap berbasis jarak (default 2 m) serta kompresi/dekompresi blob."""

from __future__ import annotations

import math
import struct
import zlib
from bisect import bisect_left
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

_TRACE_MAGIC = b"F1TR"
_TRACE_VERSION = 1
_TRACE_HEADER_STRUCT = struct.Struct("<4sBffI")
_TRACE_POINT_STRUCT = struct.Struct("<8fbH")


@dataclass(slots=True, frozen=True)
class RawTraceSample:
    """Satu sampel telemetri mentah per frame sebelum di-resample ke grid jarak."""

    lap_distance: float
    lap_time_s: float
    speed: float
    throttle: float
    brake: float
    steer: float
    gear: int
    rpm: int
    x: float
    z: float
    frame_id: int
    session_time: float


@dataclass(slots=True)
class ResampledTrace:
    """Jejak lap tersampel ulang per jarak tetap (mis. 2 m)."""

    step_m: float
    track_length_m: float
    distances: list[float]
    times_s: list[float]
    speed: list[float]
    throttle: list[float]
    brake: list[float]
    steer: list[float]
    gear: list[int]
    rpm: list[int]
    x: list[float]
    z: list[float]

    def __len__(self) -> int:
        return len(self.distances)

    def to_dict(self) -> dict[str, Any]:
        return {
            "step_m": self.step_m,
            "track_length_m": self.track_length_m,
            "num_points": len(self.distances),
            "distances": self.distances,
            "times_s": self.times_s,
            "speed": self.speed,
            "throttle": self.throttle,
            "brake": self.brake,
            "steer": self.steer,
            "gear": self.gear,
            "rpm": self.rpm,
            "x": self.x,
            "z": self.z,
        }


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def resample_trace(
    samples: Sequence[RawTraceSample],
    step_m: float = 2.0,
    track_length_m: float | None = None,
) -> ResampledTrace:
    """Sampel ulang sampel telemetri mentah ke grid jarak kelipatan step_m."""
    if step_m <= 0:
        raise ValueError(f"step_m harus > 0, dapat {step_m}")

    max_allowed_dist = (float(track_length_m) + 5.0) if (track_length_m and track_length_m > 0) else None
    ordered: list[RawTraceSample] = []
    for s in samples:
        if s.lap_distance < 0.0:
            continue
        if max_allowed_dist is not None and s.lap_distance > max_allowed_dist:
            continue
        while ordered and ordered[-1].lap_distance >= s.lap_distance:
            ordered.pop()
        ordered.append(s)

    effective_len = float(track_length_m) if (track_length_m and track_length_m > 0) else (
        ordered[-1].lap_distance if ordered else 0.0
    )

    if not ordered:
        return ResampledTrace(
            step_m=float(step_m),
            track_length_m=effective_len,
            distances=[],
            times_s=[],
            speed=[],
            throttle=[],
            brake=[],
            steer=[],
            gear=[],
            rpm=[],
            x=[],
            z=[],
        )

    min_d = ordered[0].lap_distance
    max_d = ordered[-1].lap_distance
    if track_length_m and track_length_m > 0:
        max_d = min(max_d, float(track_length_m))

    k_start = math.ceil(min_d / step_m)
    k_end = math.floor(max_d / step_m)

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

    if len(ordered) == 1:
        if k_start <= k_end:
            s0 = ordered[0]
            distances.append(round(k_start * step_m, 4))
            times_s.append(round(s0.lap_time_s, 4))
            speed.append(round(s0.speed, 2))
            throttle.append(round(s0.throttle, 4))
            brake.append(round(s0.brake, 4))
            steer.append(round(s0.steer, 4))
            gear.append(int(s0.gear))
            rpm.append(int(s0.rpm))
            xs.append(round(s0.x, 3))
            zs.append(round(s0.z, 3))
        return ResampledTrace(
            step_m=float(step_m),
            track_length_m=effective_len,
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

    idx = 0
    n_ord = len(ordered)
    for k in range(k_start, k_end + 1):
        d = round(k * step_m, 4)
        while idx + 1 < n_ord and ordered[idx + 1].lap_distance < d:
            idx += 1
        if idx + 1 >= n_ord:
            s_last = ordered[-1]
            distances.append(d)
            times_s.append(round(s_last.lap_time_s, 4))
            speed.append(round(s_last.speed, 2))
            throttle.append(round(s_last.throttle, 4))
            brake.append(round(s_last.brake, 4))
            steer.append(round(s_last.steer, 4))
            gear.append(int(s_last.gear))
            rpm.append(int(s_last.rpm))
            xs.append(round(s_last.x, 3))
            zs.append(round(s_last.z, 3))
            continue

        a = ordered[idx]
        b = ordered[idx + 1]
        span = b.lap_distance - a.lap_distance
        t = 0.0 if span <= 1e-6 else max(0.0, min(1.0, (d - a.lap_distance) / span))
        nearest = a if t <= 0.5 else b

        distances.append(d)
        times_s.append(round(_lerp(a.lap_time_s, b.lap_time_s, t), 4))
        speed.append(round(_lerp(a.speed, b.speed, t), 2))
        throttle.append(round(_lerp(a.throttle, b.throttle, t), 4))
        brake.append(round(_lerp(a.brake, b.brake, t), 4))
        steer.append(round(_lerp(a.steer, b.steer, t), 4))
        gear.append(int(nearest.gear))
        rpm.append(int(nearest.rpm))
        xs.append(round(_lerp(a.x, b.x, t), 3))
        zs.append(round(_lerp(a.z, b.z, t), 3))

    return ResampledTrace(
        step_m=float(step_m),
        track_length_m=effective_len,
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


# Bagian lap yang boleh hilang di awal, di akhir, atau di tengah sebelum jejaknya dianggap tidak utuh.
COMPLETE_GAP_M = 150.0


def _longest_filled_gap(trace: ResampledTrace) -> float:
    """Lubang terpanjang yang diisi garis lurus oleh resample_trace, dalam meter.

    Di dalam lubang semua kanal berubah rata dan rpm paling banyak berganti sekali. Mobil sungguhan tidak pernah
    begitu sejauh ratusan meter, jadi lubangnya tetap dikenali pada jejak yang sudah lama tersimpan.
    """
    d, t, v, x, z, rpm = trace.distances, trace.times_s, trace.speed, trace.x, trace.z, trace.rpm
    longest, start, changed = 0.0, 0, -1
    for i in range(1, len(d) - 1):
        if (
            abs(t[i + 1] - 2 * t[i] + t[i - 1]) > 4e-4
            or abs(v[i + 1] - 2 * v[i] + v[i - 1]) > 0.04
            or abs(x[i + 1] - 2 * x[i] + x[i - 1]) > 0.005
            or abs(z[i + 1] - 2 * z[i] + z[i - 1]) > 0.005
        ):
            start, changed = i, -1
            continue
        if rpm[i + 1] != rpm[i]:
            if changed >= 0:
                start = changed
            changed = i
        if d[i + 1] - d[start] > longest:
            longest = d[i + 1] - d[start]
    return longest


def trace_is_complete(trace: ResampledTrace, lap_time_ms: int | None = None) -> bool:
    """Apakah jejaknya mencakup satu lap penuh, sehingga boleh menjadi bentuk lintasan atau acuan."""
    d, t = trace.distances, trace.times_s
    if len(d) < 20:
        return False
    # Di sebagian sirkuit grid berada ratusan meter sesudah garis, jadi lap 1 mulai di sana pada detik pertama.
    if d[0] > COMPLETE_GAP_M and not (t[0] <= 3.0 and d[0] <= 4 * COMPLETE_GAP_M):
        return False
    if d[-1] < trace.track_length_m - COMPLETE_GAP_M:
        return False
    # Tanpa panjang trek dari game, panjangnya hanya jarak terakhir yang terekam; waktu lap yang membuktikan ujungnya.
    length_unproven = trace.track_length_m - d[-1] < trace.step_m
    if length_unproven and lap_time_ms and lap_time_ms / 1000.0 - t[-1] > 3.0:
        return False
    return _longest_filled_gap(trace) <= COMPLETE_GAP_M


def interpolate_time_at_distance(trace: ResampledTrace, distance_m: float) -> float | None:
    """Cari waktu (detik) pada jarak tertentu dari ResampledTrace via interpolasi linear."""
    dists = trace.distances
    if not dists:
        return None
    if distance_m < dists[0] or distance_m > dists[-1]:
        return None
    pos = bisect_left(dists, distance_m)
    if pos == 0:
        return trace.times_s[0]
    if pos >= len(dists):
        return trace.times_s[-1]
    d0, d1 = dists[pos - 1], dists[pos]
    if abs(d1 - d0) <= 1e-6:
        return trace.times_s[pos]
    t = (distance_m - d0) / (d1 - d0)
    return _lerp(trace.times_s[pos - 1], trace.times_s[pos], t)


def compress_trace(trace: ResampledTrace) -> bytes:
    """Kemas dan kompresi ResampledTrace ke blob biner zlib."""
    n = len(trace.distances)
    buf = bytearray(_TRACE_HEADER_STRUCT.size + n * _TRACE_POINT_STRUCT.size)
    _TRACE_HEADER_STRUCT.pack_into(buf, 0, _TRACE_MAGIC, _TRACE_VERSION, trace.step_m, trace.track_length_m, n)
    offset = _TRACE_HEADER_STRUCT.size
    for i in range(n):
        gear_clamped = max(-128, min(127, int(trace.gear[i])))
        rpm_clamped = max(0, min(65535, int(trace.rpm[i])))
        _TRACE_POINT_STRUCT.pack_into(
            buf,
            offset,
            trace.distances[i],
            trace.times_s[i],
            trace.speed[i],
            trace.throttle[i],
            trace.brake[i],
            trace.steer[i],
            trace.x[i],
            trace.z[i],
            gear_clamped,
            rpm_clamped,
        )
        offset += _TRACE_POINT_STRUCT.size
    return zlib.compress(bytes(buf), level=6)


def decompress_trace(blob: bytes) -> ResampledTrace:
    """Dekompresi blob zlib menjadi ResampledTrace."""
    raw = zlib.decompress(blob)
    if len(raw) < _TRACE_HEADER_STRUCT.size:
        raise ValueError("Blob trace terlalu pendek")
    magic, version, step_m, track_length_m, n = _TRACE_HEADER_STRUCT.unpack_from(raw, 0)
    if magic != _TRACE_MAGIC or version != _TRACE_VERSION:
        raise ValueError(f"Header trace tidak dikenal: magic={magic!r}, version={version}")
    expected_len = _TRACE_HEADER_STRUCT.size + n * _TRACE_POINT_STRUCT.size
    if len(raw) != expected_len:
        raise ValueError(f"Ukuran blob trace tidak cocok: {len(raw)} != {expected_len}")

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

    offset = _TRACE_HEADER_STRUCT.size
    for _ in range(n):
        d, t_s, spd, thr, brk, str_val, x_val, z_val, g_val, rpm_val = _TRACE_POINT_STRUCT.unpack_from(
            raw, offset
        )
        distances.append(float(d))
        times_s.append(float(t_s))
        speed.append(float(spd))
        throttle.append(float(thr))
        brake.append(float(brk))
        steer.append(float(str_val))
        xs.append(float(x_val))
        zs.append(float(z_val))
        gear.append(int(g_val))
        rpm.append(int(rpm_val))
        offset += _TRACE_POINT_STRUCT.size

    return ResampledTrace(
        step_m=float(step_m),
        track_length_m=float(track_length_m),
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


def _sample_trace_at_distance(trace: ResampledTrace, distance_m: float) -> tuple[float, float, float, float, float, int, int, float, float] | None:
    """Interpolasi seluruh kanal ResampledTrace pada jarak tertentu."""
    dists = trace.distances
    if not dists or distance_m < dists[0] or distance_m > dists[-1]:
        return None
    pos = bisect_left(dists, distance_m)
    if pos == 0:
        i = 0
        return (
            trace.times_s[i],
            trace.speed[i],
            trace.throttle[i],
            trace.brake[i],
            trace.steer[i],
            trace.gear[i],
            trace.rpm[i],
            trace.x[i],
            trace.z[i],
        )
    if pos >= len(dists):
        i = len(dists) - 1
        return (
            trace.times_s[i],
            trace.speed[i],
            trace.throttle[i],
            trace.brake[i],
            trace.steer[i],
            trace.gear[i],
            trace.rpm[i],
            trace.x[i],
            trace.z[i],
        )
    d0, d1 = dists[pos - 1], dists[pos]
    if abs(d1 - d0) <= 1e-6:
        i = pos
        return (
            trace.times_s[i],
            trace.speed[i],
            trace.throttle[i],
            trace.brake[i],
            trace.steer[i],
            trace.gear[i],
            trace.rpm[i],
            trace.x[i],
            trace.z[i],
        )
    t = (distance_m - d0) / (d1 - d0)
    near = (pos - 1) if t <= 0.5 else pos
    return (
        _lerp(trace.times_s[pos - 1], trace.times_s[pos], t),
        _lerp(trace.speed[pos - 1], trace.speed[pos], t),
        _lerp(trace.throttle[pos - 1], trace.throttle[pos], t),
        _lerp(trace.brake[pos - 1], trace.brake[pos], t),
        _lerp(trace.steer[pos - 1], trace.steer[pos], t),
        trace.gear[near],
        trace.rpm[near],
        _lerp(trace.x[pos - 1], trace.x[pos], t),
        _lerp(trace.z[pos - 1], trace.z[pos], t),
    )


def compare_traces(
    trace_a: ResampledTrace,
    trace_b: ResampledTrace,
    *,
    mini_sector_m: float = 75.0,
    neutral_threshold_s: float = 0.005,
) -> dict[str, Any]:
    """Bandingkan dua ResampledTrace (A = acuan, B = pembanding) pada grid jarak bersama + mini-sektor."""
    if not trace_a.distances or not trace_b.distances:
        return {
            "step_m": trace_a.step_m,
            "track_length_m": max(trace_a.track_length_m, trace_b.track_length_m),
            "distances": [],
            "delta_s": [],
            "a": {"times_s": [], "speed": [], "throttle": [], "brake": [], "steer": [], "gear": [], "rpm": [], "x": [], "z": []},
            "b": {"times_s": [], "speed": [], "throttle": [], "brake": [], "steer": [], "gear": [], "rpm": [], "x": [], "z": []},
            "mini_sectors": [],
        }

    step_m = max(0.5, float(trace_a.step_m or trace_b.step_m or 2.0))
    d_start = max(trace_a.distances[0], trace_b.distances[0])
    d_end = min(trace_a.distances[-1], trace_b.distances[-1])
    if d_end <= d_start:
        return {
            "step_m": step_m,
            "track_length_m": max(trace_a.track_length_m, trace_b.track_length_m),
            "distances": [],
            "delta_s": [],
            "a": {"times_s": [], "speed": [], "throttle": [], "brake": [], "steer": [], "gear": [], "rpm": [], "x": [], "z": []},
            "b": {"times_s": [], "speed": [], "throttle": [], "brake": [], "steer": [], "gear": [], "rpm": [], "x": [], "z": []},
            "mini_sectors": [],
        }

    k_start = math.ceil(d_start / step_m)
    k_end = math.floor(d_end / step_m)

    distances: list[float] = []
    delta_s: list[float] = []
    a_data: dict[str, list[Any]] = {k: [] for k in ("times_s", "speed", "throttle", "brake", "steer", "gear", "rpm", "x", "z")}
    b_data: dict[str, list[Any]] = {k: [] for k in ("times_s", "speed", "throttle", "brake", "steer", "gear", "rpm", "x", "z")}

    for k in range(k_start, k_end + 1):
        d = round(k * step_m, 4)
        sa = _sample_trace_at_distance(trace_a, d)
        sb = _sample_trace_at_distance(trace_b, d)
        if sa is None or sb is None:
            continue
        distances.append(d)
        delta_s.append(round(sb[0] - sa[0], 4))

        a_data["times_s"].append(round(sa[0], 4))
        a_data["speed"].append(round(sa[1], 2))
        a_data["throttle"].append(round(sa[2], 4))
        a_data["brake"].append(round(sa[3], 4))
        a_data["steer"].append(round(sa[4], 4))
        a_data["gear"].append(int(sa[5]))
        a_data["rpm"].append(int(sa[6]))
        a_data["x"].append(round(sa[7], 2))
        a_data["z"].append(round(sa[8], 2))

        b_data["times_s"].append(round(sb[0], 4))
        b_data["speed"].append(round(sb[1], 2))
        b_data["throttle"].append(round(sb[2], 4))
        b_data["brake"].append(round(sb[3], 4))
        b_data["steer"].append(round(sb[4], 4))
        b_data["gear"].append(int(sb[5]))
        b_data["rpm"].append(int(sb[6]))
        b_data["x"].append(round(sb[7], 2))
        b_data["z"].append(round(sb[8], 2))

    # Hitung mini-sektor berbasis jarak (mis. per 75 m)
    ms_len = max(20.0, float(mini_sector_m))
    mini_sectors: list[dict[str, Any]] = []
    if len(distances) >= 2:
        total_span = distances[-1] - distances[0]
        n_sectors = max(1, int(round(total_span / ms_len)))
        actual_len = total_span / n_sectors
        for idx in range(n_sectors):
            seg_start = distances[0] + idx * actual_len
            seg_end = distances[-1] if idx == n_sectors - 1 else (distances[0] + (idx + 1) * actual_len)
            i0 = bisect_left(distances, seg_start)
            i1 = min(len(distances) - 1, bisect_left(distances, seg_end))
            if i1 <= i0:
                i1 = min(len(distances) - 1, i0 + 1)
            if i1 <= i0:
                continue
            dt_a = a_data["times_s"][i1] - a_data["times_s"][i0]
            dt_b = b_data["times_s"][i1] - b_data["times_s"][i0]
            seg_delta = round(dt_b - dt_a, 4)
            if seg_delta < -neutral_threshold_s:
                status = "faster"
            elif seg_delta > neutral_threshold_s:
                status = "slower"
            else:
                status = "neutral"

            # Ambil polyline titik (x, z) dari acuan A untuk peta lintasan
            pts: list[list[float]] = []
            stride = max(1, (i1 - i0) // 12)
            for j in range(i0, i1 + 1, stride):
                pts.append([a_data["x"][j], a_data["z"][j]])
            if pts[-1] != [a_data["x"][i1], a_data["z"][i1]]:
                pts.append([a_data["x"][i1], a_data["z"][i1]])

            mini_sectors.append(
                {
                    "index": idx + 1,
                    "start_m": round(distances[i0], 1),
                    "end_m": round(distances[i1], 1),
                    "time_a_s": round(dt_a, 4),
                    "time_b_s": round(dt_b, 4),
                    "delta_s": seg_delta,
                    "status": status,
                    "points": pts,
                }
            )

    return {
        "step_m": step_m,
        "track_length_m": max(trace_a.track_length_m, trace_b.track_length_m),
        "distances": distances,
        "delta_s": delta_s,
        "a": a_data,
        "b": b_data,
        "mini_sectors": mini_sectors,
    }


__all__ = [
    "RawTraceSample",
    "ResampledTrace",
    "compare_traces",
    "compress_trace",
    "decompress_trace",
    "interpolate_time_at_distance",
    "resample_trace",
]
