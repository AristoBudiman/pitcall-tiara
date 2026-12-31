"""Parser dan packer Packet 2 — Lap Data (format 2025: 1285 byte, 2026: 1399 byte).

Termasuk penanganan otomatis / terkonfigurasi untuk isu tertukarnya field
m_gridPosition dan m_driverStatus sesuai format paket yang benar-benar dikirim game.
"""

from __future__ import annotations

import logging
import struct
from dataclasses import dataclass
from typing import Literal

from app.parser.header import (
    HEADER_SIZE,
    MAX_CARS_2025,
    MAX_CARS_2026,
    PacketHeader,
    PacketId,
    max_cars_for_format,
    pack_header,
    parse_header,
)

logger = logging.getLogger(__name__)

LAP_DATA_FORMAT = "<IIHBHBHBHBfff14BBHHBfB"
LAP_DATA_STRUCT = struct.Struct(LAP_DATA_FORMAT)
LAP_DATA_SIZE: int = 57

LAP_PACKET_TAIL_STRUCT = struct.Struct("<BB")
PACKET_LAP_DATA_SIZE_2025: int = 1285
PACKET_LAP_DATA_SIZE_2026: int = 1399

SwapMode = Literal["auto"] | bool


@dataclass(slots=True, frozen=True)
class LapData:
    last_lap_time_in_ms: int
    current_lap_time_in_ms: int
    sector1_time_ms_part: int
    sector1_time_minutes_part: int
    sector2_time_ms_part: int
    sector2_time_minutes_part: int
    delta_to_car_in_front_ms_part: int
    delta_to_car_in_front_minutes_part: int
    delta_to_race_leader_ms_part: int
    delta_to_race_leader_minutes_part: int
    lap_distance: float
    total_distance: float
    safety_car_delta: float
    car_position: int
    current_lap_num: int
    pit_status: int
    num_pit_stops: int
    sector: int
    current_lap_invalid: int
    penalties: int
    total_warnings: int
    corner_cutting_warnings: int
    num_unserved_drive_through_pens: int
    num_unserved_stop_go_pens: int
    grid_position: int
    driver_status: int
    result_status: int
    pit_lane_timer_active: int
    pit_lane_time_in_lane_in_ms: int
    pit_stop_timer_in_ms: int
    pit_stop_should_serve_pen: int
    speed_trap_fastest_speed: float
    speed_trap_fastest_lap: int


@dataclass(slots=True, frozen=True)
class PacketLapData:
    header: PacketHeader
    lap_data: tuple[LapData, ...]
    time_trial_pb_car_idx: int
    time_trial_rival_car_idx: int
    swapped_status_grid: bool = False


def detect_lapdata_status_grid_swap(
    raw_grid_slots: list[int],
    raw_status_slots: list[int],
    result_statuses: list[int],
    max_cars: int,
) -> bool:
    """Deteksi apakah slot m_gridPosition dan m_driverStatus tertukar.

    Aturan mode 'auto':
    Jika nilai gridPosition semua mobil aktif berada di 0..4 sementara driverStatus
    ada yang > 4 (atau berada di 1..max_cars dan unik untuk >= 2 mobil aktif),
    maka kedua field tertukar.
    """
    active_indices = [i for i, rs in enumerate(result_statuses) if rs >= 2]
    if not active_indices:
        active_indices = [
            i
            for i in range(len(raw_grid_slots))
            if raw_grid_slots[i] != 0 or raw_status_slots[i] != 0
        ]
    if not active_indices:
        return False

    grids = [raw_grid_slots[i] for i in active_indices]
    statuses = [raw_status_slots[i] for i in active_indices]

    if not all(0 <= g <= 4 for g in grids):
        return False

    any_status_gt_4 = any(s > 4 for s in statuses)
    unique_valid_grids_in_status = (
        len(statuses) >= 2
        and all(1 <= s <= max_cars for s in statuses)
        and len(set(statuses)) == len(statuses)
    )
    return any_status_gt_4 or unique_valid_grids_in_status


class LapDataSwapResolver:
    """Menyimpan status log satu kali untuk deteksi otomatis swap LapData."""

    def __init__(self, mode: SwapMode = "auto") -> None:
        self.mode: SwapMode = mode
        self._logged_sessions: set[int] = set()

    def should_swap(
        self,
        session_uid: int,
        raw_grid_slots: list[int],
        raw_status_slots: list[int],
        result_statuses: list[int],
        max_cars: int,
    ) -> bool:
        if self.mode is True:
            return True
        if self.mode is False:
            return False

        swapped = detect_lapdata_status_grid_swap(
            raw_grid_slots, raw_status_slots, result_statuses, max_cars
        )
        if swapped and session_uid not in self._logged_sessions:
            self._logged_sessions.add(session_uid)
            logger.warning(
                "Deteksi otomatis LapData (sessionUID=%#x): m_gridPosition dan m_driverStatus "
                "tertukar di paket; menukar urutan keduanya.",
                session_uid,
            )
        return swapped


_DEFAULT_AUTO_RESOLVER = LapDataSwapResolver(mode="auto")


def parse_lap_data_packet(
    data: bytes | memoryview,
    *,
    swap_status_grid: SwapMode = "auto",
    resolver: LapDataSwapResolver | None = None,
) -> PacketLapData:
    """Urai PacketLapData (ID 2) untuk format 2025 atau 2026."""
    header = parse_header(data)
    if header.packet_id != PacketId.LAP_DATA:
        raise ValueError(f"Bukan paket LapData: packet_id={header.packet_id}")

    max_cars = max_cars_for_format(header.packet_format)
    expected_size = (
        PACKET_LAP_DATA_SIZE_2025
        if header.packet_format == 2025
        else PACKET_LAP_DATA_SIZE_2026
    )
    if len(data) < expected_size:
        raise ValueError(f"Ukuran PacketLapData tidak valid: {len(data)} < {expected_size}")

    raw_rows: list[tuple[int | float, ...]] = []
    offset = HEADER_SIZE
    for _ in range(max_cars):
        raw_rows.append(LAP_DATA_STRUCT.unpack_from(data, offset))
        offset += LAP_DATA_SIZE

    pb_idx, rival_idx = LAP_PACKET_TAIL_STRUCT.unpack_from(data, offset)

    # Indeks di tuple hasil unpack LAP_DATA_STRUCT:
    # 0..12 = 13 nilai waktu/jarak
    # 13..23 = car_position .. num_unserved_stop_go_pens (11 byte)
    # 24 = slot m_gridPosition, 25 = slot m_driverStatus, 26 = m_resultStatus
    raw_grids = [int(r[24]) for r in raw_rows]
    raw_statuses = [int(r[25]) for r in raw_rows]
    result_statuses = [int(r[26]) for r in raw_rows]

    if resolver is not None:
        do_swap = resolver.should_swap(
            header.session_uid, raw_grids, raw_statuses, result_statuses, max_cars
        )
    elif swap_status_grid == "auto":
        do_swap = _DEFAULT_AUTO_RESOLVER.should_swap(
            header.session_uid, raw_grids, raw_statuses, result_statuses, max_cars
        )
    else:
        do_swap = bool(swap_status_grid)

    cars: list[LapData] = []
    for r in raw_rows:
        grid_pos = int(r[25]) if do_swap else int(r[24])
        driver_stat = int(r[24]) if do_swap else int(r[25])
        cars.append(
            LapData(
                last_lap_time_in_ms=int(r[0]),
                current_lap_time_in_ms=int(r[1]),
                sector1_time_ms_part=int(r[2]),
                sector1_time_minutes_part=int(r[3]),
                sector2_time_ms_part=int(r[4]),
                sector2_time_minutes_part=int(r[5]),
                delta_to_car_in_front_ms_part=int(r[6]),
                delta_to_car_in_front_minutes_part=int(r[7]),
                delta_to_race_leader_ms_part=int(r[8]),
                delta_to_race_leader_minutes_part=int(r[9]),
                lap_distance=float(r[10]),
                total_distance=float(r[11]),
                safety_car_delta=float(r[12]),
                car_position=int(r[13]),
                current_lap_num=int(r[14]),
                pit_status=int(r[15]),
                num_pit_stops=int(r[16]),
                sector=int(r[17]),
                current_lap_invalid=int(r[18]),
                penalties=int(r[19]),
                total_warnings=int(r[20]),
                corner_cutting_warnings=int(r[21]),
                num_unserved_drive_through_pens=int(r[22]),
                num_unserved_stop_go_pens=int(r[23]),
                grid_position=grid_pos,
                driver_status=driver_stat,
                result_status=int(r[26]),
                pit_lane_timer_active=int(r[27]),
                pit_lane_time_in_lane_in_ms=int(r[28]),
                pit_stop_timer_in_ms=int(r[29]),
                pit_stop_should_serve_pen=int(r[30]),
                speed_trap_fastest_speed=float(r[31]),
                speed_trap_fastest_lap=int(r[32]),
            )
        )

    return PacketLapData(
        header=header,
        lap_data=tuple(cars),
        time_trial_pb_car_idx=int(pb_idx),
        time_trial_rival_car_idx=int(rival_idx),
        swapped_status_grid=do_swap,
    )


def pack_lap_data_packet(
    packet: PacketLapData,
    *,
    swapped_wire_order: bool = False,
) -> bytes:
    """Kemas PacketLapData ke bytes little-endian (mendukung urutan resmi atau tertukar untuk tes)."""
    max_cars = max_cars_for_format(packet.header.packet_format)
    if len(packet.lap_data) != max_cars:
        raise ValueError(f"Jumlah mobil LapData harus {max_cars}, dapat {len(packet.lap_data)}")

    parts = [pack_header(packet.header)]
    for c in packet.lap_data:
        wire_slot_24 = c.driver_status if swapped_wire_order else c.grid_position
        wire_slot_25 = c.grid_position if swapped_wire_order else c.driver_status
        parts.append(
            LAP_DATA_STRUCT.pack(
                c.last_lap_time_in_ms,
                c.current_lap_time_in_ms,
                c.sector1_time_ms_part,
                c.sector1_time_minutes_part,
                c.sector2_time_ms_part,
                c.sector2_time_minutes_part,
                c.delta_to_car_in_front_ms_part,
                c.delta_to_car_in_front_minutes_part,
                c.delta_to_race_leader_ms_part,
                c.delta_to_race_leader_minutes_part,
                c.lap_distance,
                c.total_distance,
                c.safety_car_delta,
                c.car_position,
                c.current_lap_num,
                c.pit_status,
                c.num_pit_stops,
                c.sector,
                c.current_lap_invalid,
                c.penalties,
                c.total_warnings,
                c.corner_cutting_warnings,
                c.num_unserved_drive_through_pens,
                c.num_unserved_stop_go_pens,
                wire_slot_24,
                wire_slot_25,
                c.result_status,
                c.pit_lane_timer_active,
                c.pit_lane_time_in_lane_in_ms,
                c.pit_stop_timer_in_ms,
                c.pit_stop_should_serve_pen,
                c.speed_trap_fastest_speed,
                c.speed_trap_fastest_lap,
            )
        )
    parts.append(
        LAP_PACKET_TAIL_STRUCT.pack(
            packet.time_trial_pb_car_idx,
            packet.time_trial_rival_car_idx,
        )
    )
    return b"".join(parts)
