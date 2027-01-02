"""Deteksi tikungan otomatis dari jejak lap acuan (titik rem, apex/min speed, throttle-on, exit)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Any

from app.store.traces import ResampledTrace


@dataclass(slots=True)
class CornerDefinition:
    """Definisi rentang jarak satu tikungan di suatu trek."""

    corner_number: int
    name: str
    brake_start_m: float
    apex_m: float
    throttle_on_m: float
    exit_end_m: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CornerDefinition:
        num = int(data["corner_number"])
        return cls(
            corner_number=num,
            name=str(data.get("name") or f"T{num}"),
            brake_start_m=float(data["brake_start_m"]),
            apex_m=float(data["apex_m"]),
            throttle_on_m=float(data["throttle_on_m"]),
            exit_end_m=float(data["exit_end_m"]),
        )


def detect_corners(
    trace: ResampledTrace,
    *,
    brake_threshold: float = 0.15,
    throttle_on_threshold: float = 0.30,
    min_brake_span_m: float = 12.0,
    min_speed_drop_kph: float = 20.0,
    min_corner_gap_m: float = 70.0,
    exit_window_m: float = 100.0,
) -> list[CornerDefinition]:
    """Deteksi daftar tikungan T1..Tn dari jejak lap acuan berbasis pengereman -> apex -> throttle-on."""
    dists = trace.distances
    n = len(dists)
    if n < 20:
        return []

    # 1. Temukan segmen pengereman kontinu (brake >= brake_threshold)
    raw_zones: list[tuple[int, int]] = []
    in_brake = False
    start_idx = 0
    for i in range(n):
        if trace.brake[i] >= brake_threshold:
            if not in_brake:
                in_brake = True
                start_idx = i
        else:
            if in_brake:
                raw_zones.append((start_idx, i - 1))
                in_brake = False
    if in_brake:
        raw_zones.append((start_idx, n - 1))

    # 2. Gabungkan zona rem yang sangat berdekatan (mis. trail braking / double tap)
    merged_zones: list[tuple[int, int]] = []
    for z_start, z_end in raw_zones:
        if merged_zones and (dists[z_start] - dists[merged_zones[-1][1]]) < min_corner_gap_m:
            merged_zones[-1] = (merged_zones[-1][0], z_end)
        else:
            merged_zones.append((z_start, z_end))

    # 3. Filter zona yang valid (panjang rem cukup atau penurunan kecepatan cukup)
    corners: list[CornerDefinition] = []
    track_end = dists[-1]

    for idx_z, (b_start_i, b_end_i) in enumerate(merged_zones):
        brake_span = dists[b_end_i] - dists[b_start_i]
        next_brake_i = merged_zones[idx_z + 1][0] if (idx_z + 1) < len(merged_zones) else n

        # Cari apex (min speed) dari awal rem hingga sebelum zona rem berikutnya (maks +280 m setelah b_end)
        search_end_i = b_end_i
        max_search_d = dists[b_end_i] + 220.0
        while search_end_i + 1 < next_brake_i and dists[search_end_i + 1] <= max_search_d:
            search_end_i += 1

        apex_i = b_start_i
        min_spd = trace.speed[b_start_i]
        for j in range(b_start_i, search_end_i + 1):
            if trace.speed[j] < min_spd:
                min_spd = trace.speed[j]
                apex_i = j

        entry_spd = trace.speed[max(0, b_start_i - 1)]
        speed_drop = entry_spd - min_spd
        if brake_span < min_brake_span_m and speed_drop < min_speed_drop_kph:
            continue
        if speed_drop < min_speed_drop_kph * 0.6:
            continue

        # Cari throttle-on point setelah apex (throttle >= throttle_on_threshold)
        thr_i = apex_i
        for j in range(apex_i, min(next_brake_i, n)):
            if trace.throttle[j] >= throttle_on_threshold and trace.brake[j] < brake_threshold:
                thr_i = j
                break

        brake_start_m = round(dists[b_start_i], 1)
        apex_m = round(dists[apex_i], 1)
        throttle_on_m = round(max(apex_m, dists[thr_i]), 1)
        next_brake_d = dists[next_brake_i] - 10.0 if next_brake_i < n else track_end
        exit_end_m = round(min(track_end, next_brake_d, throttle_on_m + exit_window_m), 1)
        if exit_end_m <= throttle_on_m:
            exit_end_m = round(min(track_end, throttle_on_m + 30.0), 1)

        num = len(corners) + 1
        corners.append(
            CornerDefinition(
                corner_number=num,
                name=f"T{num}",
                brake_start_m=brake_start_m,
                apex_m=apex_m,
                throttle_on_m=throttle_on_m,
                exit_end_m=exit_end_m,
            )
        )

    return corners


def corners_look_partial(saved: Sequence[CornerDefinition], detected: Sequence[CornerDefinition]) -> bool:
    """Daftar lama yang dulu dideteksi dari jejak separuh: beberapa tikungan pertama atau terakhir tidak ada.

    Daftar yang namanya pernah diubah dianggap buatan pemakai dan tidak dinilai.
    """
    if not saved or any(c.name != f"T{c.corner_number}" for c in saved):
        return False
    start, end = min(c.brake_start_m for c in saved), max(c.exit_end_m for c in saved)
    return sum(c.exit_end_m < start for c in detected) >= 2 or sum(c.brake_start_m > end for c in detected) >= 2


__all__ = ["CornerDefinition", "corners_look_partial", "detect_corners"]
