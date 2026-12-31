"""Simulator sesi balapan sintetis realistis F1 25 / 2026 untuk pengujian otomatis.

Mensimulasikan:
- Lintasan tertutup berbentuk stadion multi-tikungan (koordinat dunia X/Z kontinu)
- 22 mobil aktif (atau 24 pada format 2026) dengan variasi pace & posisi dinamis 1..N
- Profil akselerasi di trek lurus dan pengereman / apex / exit di tiap tikungan (T1..T6)
- Bertambahnya nomor lap, pencatatan waktu lap & sektor, keausan ban, dan konsumsi fuel/ERS
- Kejadian Safety Car (SCAR, DRSD/DRSE), pit stop (pitStatus, pitLimiter, reset ban, TMPT),
  overtake (OVTK), fastest lap (FTLP), serta SSTA/SEND.
"""

from __future__ import annotations

import argparse
import logging
import math
import random
import sys
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.parser.header import PacketId, max_cars_for_format  # noqa: E402
from app.parser.packets import (  # noqa: E402
    CarDamageData,
    CarMotionData,
    CarStatusData,
    CarTelemetryData,
    DRSDisabledDetails,
    FastestLapDetails,
    FlashbackDetails,
    LapData,
    OvertakeDetails,
    PacketCarDamageData,
    PacketCarStatusData,
    PacketCarTelemetryData,
    PacketEventData,
    PacketLapData,
    PacketMotionData,
    SafetyCarDetails,
    TeamMateInPitsDetails,
    pack_car_damage_packet,
    pack_car_status_packet,
    pack_car_telemetry_packet,
    pack_event_packet,
    pack_lap_data_packet,
    pack_motion_packet,
    pack_session_packet,
)
from app.udp.recorder import RecordedPacket, write_recorded_packets  # noqa: E402
from tools.synth import (  # noqa: E402
    _f32,
    build_participants_packet,
    build_session_packet,
    make_header,
)

logger = logging.getLogger(__name__)


@dataclass(slots=True, frozen=True)
class CornerSpec:
    """Definisi geometri & target kecepatan satu tikungan pada lintasan sintetis."""

    number: int
    brake_start_m: float
    apex_m: float
    throttle_on_m: float
    exit_end_m: float
    min_speed_kph: float
    entry_speed_kph: float = 315.0
    steer_sign: float = 1.0  # +1 kanan, -1 kiri


@dataclass(slots=True, frozen=True)
class CornerMistake:
    """Kesalahan mengemudi opsional pada tikungan tertentu (untuk tes pelatih Fase 6)."""

    corner_number: int
    laps: tuple[int, ...] | None = None  # None = semua lap
    late_brake_m: float = 0.0
    late_throttle_m: float = 0.0
    min_speed_delta_kph: float = 0.0


@dataclass(slots=True, frozen=True)
class DrivingNoise:
    """Variasi acak realistis per lap & tikungan (titik rem, min speed, throttle-on)."""

    brake_m: float = 3.0
    min_speed_kph: float = 2.0
    throttle_m: float = 3.0
    seed: int = 42


DEFAULT_TRACK_LENGTH_M: float = 3000.0

DEFAULT_CORNERS: tuple[CornerSpec, ...] = (
    CornerSpec(1, brake_start_m=320.0, apex_m=410.0, throttle_on_m=455.0, exit_end_m=560.0, min_speed_kph=110.0, steer_sign=1.0),
    CornerSpec(2, brake_start_m=820.0, apex_m=900.0, throttle_on_m=945.0, exit_end_m=1040.0, min_speed_kph=145.0, steer_sign=-1.0),
    CornerSpec(3, brake_start_m=1310.0, apex_m=1410.0, throttle_on_m=1460.0, exit_end_m=1570.0, min_speed_kph=95.0, steer_sign=1.0),
    CornerSpec(4, brake_start_m=1820.0, apex_m=1895.0, throttle_on_m=1940.0, exit_end_m=2030.0, min_speed_kph=160.0, steer_sign=-1.0),
    CornerSpec(5, brake_start_m=2280.0, apex_m=2370.0, throttle_on_m=2420.0, exit_end_m=2530.0, min_speed_kph=105.0, steer_sign=1.0),
    CornerSpec(6, brake_start_m=2710.0, apex_m=2785.0, throttle_on_m=2830.0, exit_end_m=2930.0, min_speed_kph=135.0, steer_sign=1.0),
)


def track_pose(lap_distance_m: float, track_length_m: float = DEFAULT_TRACK_LENGTH_M) -> tuple[float, float, float]:
    """Hitung koordinat dunia (x, z) dan sudut yaw (radian) untuk lintasan tertutup berbentuk."""
    u = (lap_distance_m % track_length_m) / track_length_m
    theta = 2.0 * math.pi * u
    # Bentuk sirkuit non-lingkaran halus (oval berlekuk) dengan keliling ~3000 m
    x = 560.0 * math.cos(theta) + 85.0 * math.cos(3.0 * theta)
    z = 340.0 * math.sin(theta) - 65.0 * math.sin(2.0 * theta)

    dx = -560.0 * math.sin(theta) - 255.0 * math.sin(3.0 * theta)
    dz = 340.0 * math.cos(theta) - 130.0 * math.cos(2.0 * theta)
    yaw = math.atan2(dx, dz)
    return x, z, yaw


def evaluate_driving_controls(
    lap_dist: float,
    lap_num: int,
    corners: tuple[CornerSpec, ...] = DEFAULT_CORNERS,
    mistakes: tuple[CornerMistake, ...] = (),
    top_speed_kph: float = 325.0,
) -> tuple[float, float, float, float]:
    """Kembalikan (target_speed_kph, throttle, brake, steer) pada posisi lap_dist."""
    for c in corners:
        late_brake = 0.0
        late_throttle = 0.0
        min_spd_delta = 0.0
        for m in mistakes:
            if m.corner_number == c.number and (m.laps is None or lap_num in m.laps):
                late_brake += m.late_brake_m
                late_throttle += m.late_throttle_m
                min_spd_delta += m.min_speed_delta_kph

        b_start = c.brake_start_m + late_brake
        apex = c.apex_m + max(0.0, late_brake * 0.35)
        t_on = c.throttle_on_m + late_throttle
        e_end = max(t_on + 40.0, c.exit_end_m + late_throttle)
        # Rem telat membuat pengemudi overshoot & kehilangan kecepatan minimum/keluar
        apex_speed = max(65.0, c.min_speed_kph + min_spd_delta - (0.35 * max(0.0, late_brake)))

        if b_start <= lap_dist < apex:
            frac = (lap_dist - b_start) / max(1.0, apex - b_start)
            spd = c.entry_speed_kph - frac * (c.entry_speed_kph - apex_speed)
            brake = 0.95 if frac < 0.75 else max(0.25, 0.95 * (1.0 - (frac - 0.75) / 0.25))
            steer = c.steer_sign * (0.15 + 0.35 * frac)
            return spd, 0.0, brake, steer

        if apex <= lap_dist < t_on:
            frac = (lap_dist - apex) / max(1.0, t_on - apex)
            spd = apex_speed + frac * 8.0
            steer = c.steer_sign * (0.55 - 0.20 * frac)
            return spd, 0.15 * frac, 0.0, steer

        if t_on <= lap_dist <= e_end:
            frac = (lap_dist - t_on) / max(1.0, e_end - t_on)
            spd = (apex_speed + 8.0) + frac * (top_speed_kph - (apex_speed + 8.0)) * 0.75
            throttle = min(1.0, 0.35 + 0.65 * frac)
            steer = c.steer_sign * 0.35 * (1.0 - frac)
            return spd, throttle, 0.0, steer

    return top_speed_kph, 1.0, 0.0, 0.0


@dataclass(slots=True)
class _SimCar:
    car_idx: int
    grid_pos: int
    pace_factor: float
    lap_num: int = 1
    lap_distance: float = 0.0
    total_distance: float = 0.0
    current_lap_ms: int = 0
    last_lap_ms: int = 0
    sector1_ms: int = 0
    sector2_ms: int = 0
    speed_kph: float = 180.0
    pit_status: int = 0
    num_pit_stops: int = 0
    pit_lane_ms: int = 0
    pit_stop_ms: int = 0
    tyres_age_laps: int = 1
    tyre_wear_pct: float = 2.0
    fuel_kg: float = 32.0
    ers_joules: float = 3_500_000.0
    completed_laps_ms: list[int] = field(default_factory=list)


@dataclass(slots=True, frozen=True)
class SynthSessionResult:
    packets: list[RecordedPacket]
    player_completed_laps_ms: tuple[int, ...]
    events_emitted: tuple[str, ...]
    track_length_m: float
    corners: tuple[CornerSpec, ...]


def simulate_session(
    *,
    target_player_laps: int = 3,
    tick_hz: float = 20.0,
    packet_format: int = 2025,
    num_active_cars: int = 22,
    player_car_index: int = 0,
    track_length_m: float = DEFAULT_TRACK_LENGTH_M,
    corners: tuple[CornerSpec, ...] = DEFAULT_CORNERS,
    player_mistakes: tuple[CornerMistake, ...] = (),
    driving_noise: DrivingNoise | None = None,
    enable_safety_car: bool = True,
    safety_car_lap: int = 2,
    enable_pit_stop: bool = True,
    pit_lap: int = 2,
    include_flashback: bool = False,
    session_uid: int = 0x51742025BEEF0001,
    swapped_lapdata_wire: bool = False,
) -> SynthSessionResult:
    """Jalankan simulasi balapan multi-lap dan kembalikan aliran paket UDP biner lengkap."""
    effective_player_mistakes = list(player_mistakes)
    if driving_noise is not None:
        rng = random.Random(driving_noise.seed)
        for lap_i in range(1, target_player_laps + 2):
            for c in corners:
                effective_player_mistakes.append(
                    CornerMistake(
                        corner_number=c.number,
                        laps=(lap_i,),
                        late_brake_m=rng.uniform(-driving_noise.brake_m, driving_noise.brake_m),
                        late_throttle_m=rng.uniform(-driving_noise.throttle_m, driving_noise.throttle_m),
                        min_speed_delta_kph=rng.uniform(-driving_noise.min_speed_kph, driving_noise.min_speed_kph),
                    )
                )
    player_mistakes_tuple = tuple(effective_player_mistakes)
    max_cars = max_cars_for_format(packet_format)
    n_active = min(num_active_cars, max_cars)
    dt = 1.0 / tick_hz
    dt_ms = max(1, round(1000.0 / tick_hz))
    step_ns = int(1_000_000_000 / tick_hz)
    base_ts_ns = 1_730_000_000_000_000_000

    sec2_start = track_length_m / 3.0
    sec3_start = (2.0 * track_length_m) / 3.0

    # Inisialisasi mobil aktif di sekitar garis start (grid 1..n_active)
    cars: list[_SimCar] = []
    for i in range(max_cars):
        if i < n_active:
            # Pemain mulai di P4 agar bisa overtake dan punya gap depan/belakang
            grid_map = [4, 1, 2, 3] + list(range(5, n_active + 1))
            g_pos = grid_map[i] if i < len(grid_map) else (i + 1)
            pace = 1.015 if i == player_car_index else (1.005 - 0.003 * g_pos)
            start_offset = float((n_active - g_pos) * 8.0)  # semua >= 0 m di lap 1
            cars.append(
                _SimCar(
                    car_idx=i,
                    grid_pos=g_pos,
                    pace_factor=pace,
                    lap_num=1,
                    lap_distance=start_offset,
                    total_distance=start_offset,
                )
            )
        else:
            cars.append(_SimCar(car_idx=i, grid_pos=0, pace_factor=0.0, lap_num=0))

    packets: list[RecordedPacket] = []
    events_emitted: list[str] = []
    frame_id = 0
    overall_frame_id = 0
    session_time = 0.0

    def _emit(raw: bytes, tick_idx: int) -> None:
        packets.append(RecordedPacket(timestamp_ns=base_ts_ns + tick_idx * step_ns, data=raw))

    def _emit_event(code: str, details: object, tick_idx: int) -> None:
        hdr = make_header(
            PacketId.EVENT,
            packet_format=packet_format,
            session_uid=session_uid,
            session_time=session_time,
            frame_identifier=frame_id,
            overall_frame_identifier=overall_frame_id,
            player_car_index=player_car_index,
        )
        pkt = PacketEventData(header=hdr, event_string_code=code, details=details)  # type: ignore[arg-type]
        _emit(pack_event_packet(pkt), tick_idx)
        events_emitted.append(code)

    # Paket pembuka sesi: SSTA, Participants, Session
    _emit_event("SSTA", None, 0)
    _, part_raw = build_participants_packet(
        packet_format=packet_format,
        header=make_header(
            PacketId.PARTICIPANTS,
            packet_format=packet_format,
            session_uid=session_uid,
            session_time=0.0,
            frame_identifier=0,
            overall_frame_identifier=0,
            player_car_index=player_car_index,
        ),
        num_active_cars=n_active,
    )
    _emit(part_raw, 0)

    base_session_pkt, _ = build_session_packet(
        packet_format=packet_format,
        header=make_header(
            PacketId.SESSION,
            packet_format=packet_format,
            session_uid=session_uid,
            session_time=0.0,
            frame_identifier=0,
            overall_frame_identifier=0,
            player_car_index=player_car_index,
        ),
    )

    sc_active = False
    sc_deployed_once = False
    sc_cleared_once = False
    teammate_pit_announced = False
    flashback_done = False
    best_lap_ms: int | None = None
    prev_player_pos: int | None = None

    max_ticks = int(target_player_laps * 120 * tick_hz)
    tick = 0

    while tick < max_ticks and cars[player_car_index].lap_num <= target_player_laps:
        tick += 1
        frame_id += 1
        overall_frame_id += 1
        session_time = tick * dt

        player = cars[player_car_index]

        # Kelola jendela Safety Car pada lap yang ditentukan
        if enable_safety_car and player.lap_num == safety_car_lap:
            frac_lap = player.lap_distance / track_length_m
            if 0.18 <= frac_lap < 0.45 and not sc_deployed_once:
                sc_active = True
                sc_deployed_once = True
                _emit_event("SCAR", SafetyCarDetails(safety_car_type=1, event_type=0), tick)
                _emit_event("DRSD", DRSDisabledDetails(reason=1), tick)
            elif frac_lap >= 0.45 and sc_active and not sc_cleared_once:
                sc_active = False
                sc_cleared_once = True
                _emit_event("SCAR", SafetyCarDetails(safety_car_type=1, event_type=3), tick)
                _emit_event("DRSE", None, tick)

        # Opsional flashback 1 detik untuk menguji reset jejak di Fase 3
        if (
            include_flashback
            and not flashback_done
            and player.lap_num == 1
            and player.lap_distance > 650.0
        ):
            flashback_done = True
            rewind_ticks = max(1, int(tick_hz))
            frame_id = max(1, frame_id - rewind_ticks)
            session_time = max(0.1, session_time - 1.0)
            for c in cars[:n_active]:
                c.lap_distance = max(0.0, c.lap_distance - 55.0)
                c.total_distance = max(0.0, c.total_distance - 55.0)
                c.current_lap_ms = max(0, c.current_lap_ms - 1000)
            _emit_event(
                "FLBK",
                FlashbackDetails(
                    flashback_frame_identifier=frame_id,
                    flashback_session_time=_f32(session_time),
                ),
                tick,
            )

        motion_rows: list[CarMotionData] = []
        telem_rows: list[CarTelemetryData] = []
        status_rows: list[CarStatusData] = []
        damage_rows: list[CarDamageData] = []

        for idx, c in enumerate(cars):
            if idx >= n_active:
                motion_rows.append(
                    CarMotionData(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0, 0, 0, 0, 0, 0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
                )
                telem_rows.append(
                    CarTelemetryData(0, 0.0, 0.0, 0.0, 0, 0, 0, 0, 0, 0, (0, 0, 0, 0), (0, 0, 0, 0), (0, 0, 0, 0), 0, (0.0, 0.0, 0.0, 0.0), (0, 0, 0, 0))
                )
                status_rows.append(
                    CarStatusData(0, 0, 1, 55, 0, 0.0, 110.0, 0.0, 13000, 4000, 8, 0, 0, 18, 17, 0, 0, 0.0, 0.0, 0.0, 0, 0.0, 0.0, 0.0, 0)
                )
                damage_rows.append(
                    CarDamageData((0.0, 0.0, 0.0, 0.0), (0, 0, 0, 0), (0, 0, 0, 0), (0, 0, 0, 0), 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0)
                )
                continue

            mistakes_for_car = player_mistakes_tuple if idx == player_car_index else ()
            target_spd, throttle, brake, steer = evaluate_driving_controls(
                c.lap_distance,
                c.lap_num,
                corners=corners,
                mistakes=mistakes_for_car,
                top_speed_kph=325.0 * c.pace_factor,
            )

            # Simulasi pit lane pada akhir pit_lap untuk pemain & rekan setim (mobil 1)
            in_pit_zone = (
                enable_pit_stop
                and idx in (player_car_index, 1)
                and c.lap_num == pit_lap
                and (track_length_m - 260.0) <= c.lap_distance < (track_length_m - 20.0)
            )
            if in_pit_zone:
                if c.pit_status == 0 and idx == 1 and not teammate_pit_announced:
                    teammate_pit_announced = True
                    _emit_event("TMPT", TeamMateInPitsDetails(vehicle_idx=1), tick)
                c.pit_status = 2 if (track_length_m - 150.0) <= c.lap_distance < (track_length_m - 90.0) else 1
                c.pit_lane_ms += dt_ms
                if c.pit_status == 2:
                    c.pit_stop_ms += dt_ms
                target_spd = 80.0
                throttle = 0.4
                brake = 0.0
            elif c.pit_status != 0:
                # Keluar pit: ban segar!
                c.pit_status = 0
                c.num_pit_stops += 1
                c.tyres_age_laps = 0
                c.tyre_wear_pct = 0.5

            if sc_active:
                target_spd = min(target_spd, 195.0)
                throttle = min(throttle, 0.65)

            # Haluskan perubahan kecepatan aktual
            max_accel_kph = 95.0 * dt
            max_decel_kph = 220.0 * dt
            if target_spd >= c.speed_kph:
                c.speed_kph = min(target_spd, c.speed_kph + max_accel_kph)
            else:
                c.speed_kph = max(target_spd, c.speed_kph - max_decel_kph)

            c.speed_kph = max(60.0, min(360.0, c.speed_kph))
            speed_mps = c.speed_kph / 3.6
            prev_dist = c.lap_distance
            step_m = speed_mps * dt

            c.lap_distance += step_m
            c.total_distance += step_m
            c.current_lap_ms += dt_ms

            if prev_dist < sec2_start <= c.lap_distance:
                c.sector1_ms = c.current_lap_ms
            if prev_dist < sec3_start <= c.lap_distance:
                c.sector2_ms = max(1, c.current_lap_ms - c.sector1_ms)

            # Transisi garis start/finish -> lap baru!
            if c.lap_distance >= track_length_m:
                c.lap_distance -= track_length_m
                c.last_lap_ms = c.current_lap_ms
                c.completed_laps_ms.append(c.last_lap_ms)
                c.current_lap_ms = 0
                c.lap_num += 1
                c.tyres_age_laps += 1

                if best_lap_ms is None or c.last_lap_ms < best_lap_ms:
                    best_lap_ms = c.last_lap_ms
                    _emit_event(
                        "FTLP",
                        FastestLapDetails(vehicle_idx=idx, lap_time=_f32(c.last_lap_ms / 1000.0)),
                        tick,
                    )

            c.tyre_wear_pct = min(95.0, c.tyre_wear_pct + 0.0025 * step_m)
            c.fuel_kg = max(1.0, c.fuel_kg - 0.00055 * step_m)
            c.ers_joules = max(200_000.0, min(4_000_000.0, c.ers_joules + (brake - 0.35 * throttle) * 25_000.0))

            wx, wz, yaw = track_pose(c.lap_distance, track_length_m)
            vx = speed_mps * math.sin(yaw)
            vz = speed_mps * math.cos(yaw)
            fwd_x = max(-32767, min(32767, round(math.sin(yaw) * 32767)))
            fwd_z = max(-32767, min(32767, round(math.cos(yaw) * 32767)))
            right_x = max(-32767, min(32767, round(math.cos(yaw) * 32767)))
            right_z = max(-32767, min(32767, round(-math.sin(yaw) * 32767)))

            g_lat = round(steer * (c.speed_kph / 110.0) * 2.2, 3)
            g_lon = round((throttle * 1.4) - (brake * 4.2), 3)

            motion_rows.append(
                CarMotionData(
                    world_position_x=_f32(wx),
                    world_position_y=0.0,
                    world_position_z=_f32(wz),
                    world_velocity_x=_f32(vx),
                    world_velocity_y=0.0,
                    world_velocity_z=_f32(vz),
                    world_forward_dir_x=fwd_x,
                    world_forward_dir_y=0,
                    world_forward_dir_z=fwd_z,
                    world_right_dir_x=right_x,
                    world_right_dir_y=0,
                    world_right_dir_z=right_z,
                    g_force_lateral=_f32(g_lat),
                    g_force_longitudinal=_f32(g_lon),
                    g_force_vertical=_f32(1.0),
                    yaw=_f32(yaw),
                    pitch=0.0,
                    roll=0.0,
                )
            )

            gear = min(8, max(1, int(c.speed_kph // 40) + 1))
            rpm = min(13_000, max(5_500, int(6_500 + (c.speed_kph % 40) * 155)))
            drs_on = 1 if (not sc_active and c.pit_status == 0 and c.lap_distance < 280.0 and brake == 0.0 and c.speed_kph > 260.0) else 0
            brake_temp = int(420 + brake * 480)
            surf_temp = int(92 + abs(steer) * 14 + brake * 6)

            telem_rows.append(
                CarTelemetryData(
                    speed=round(c.speed_kph),
                    throttle=_f32(throttle),
                    steer=_f32(steer),
                    brake=_f32(brake),
                    clutch=0,
                    gear=gear,
                    engine_rpm=rpm,
                    drs=drs_on,
                    rev_lights_percent=min(100, max(0, (rpm - 10_000) * 100 // 2800)),
                    rev_lights_bit_value=0x3FFF if rpm > 12_200 else 0x00FF,
                    brakes_temperature=(brake_temp, brake_temp, brake_temp + 30, brake_temp + 30),
                    tyres_surface_temperature=(surf_temp, surf_temp, surf_temp + 2, surf_temp + 2),
                    tyres_inner_temperature=(96, 96, 98, 98),
                    engine_temperature=114,
                    tyres_pressure=(_f32(21.5), _f32(21.5), _f32(23.0), _f32(23.0)),
                    surface_type=(0, 0, 0, 0),
                )
            )

            status_rows.append(
                CarStatusData(
                    traction_control=0,
                    anti_lock_brakes=0,
                    fuel_mix=1,
                    front_brake_bias=56,
                    pit_limiter_status=1 if c.pit_status != 0 else 0,
                    fuel_in_tank=_f32(c.fuel_kg),
                    fuel_capacity=_f32(110.0),
                    fuel_remaining_laps=_f32(
                        (c.fuel_kg / 1.65)
                        - max(
                            0.0,
                            float(base_session_pkt.total_laps - max(1, c.lap_num))
                            + max(0.0, 1.0 - (c.lap_distance / max(1.0, track_length_m))),
                        )
                    ),
                    max_rpm=13_000,
                    idle_rpm=4_000,
                    max_gears=8,
                    drs_allowed=0 if sc_active else 1,
                    drs_activation_distance=0 if sc_active else 50,
                    actual_tyre_compound=18,
                    visual_tyre_compound=17 if c.num_pit_stops == 0 else 16,
                    tyres_age_laps=c.tyres_age_laps,
                    vehicle_fia_flags=3 if sc_active else 0,
                    engine_power_ice=_f32(550_000.0),
                    engine_power_mguk=_f32(120_000.0),
                    ers_store_energy=_f32(c.ers_joules),
                    ers_deploy_mode=1,
                    ers_harvested_this_lap_mguk=_f32(250_000.0),
                    ers_harvested_this_lap_mguh=_f32(300_000.0),
                    ers_deployed_this_lap=_f32(400_000.0),
                    network_paused=0,
                    ers_harvest_limit_per_lap=_f32(8_500_000.0) if packet_format == 2026 else 0.0,
                )
            )

            wear = _f32(c.tyre_wear_pct)
            damage_rows.append(
                CarDamageData(
                    tyres_wear=(wear, wear, _f32(min(99.0, wear * 1.08)), _f32(min(99.0, wear * 1.08))),
                    tyres_damage=(0, 0, 0, 0),
                    brakes_damage=(0, 0, 0, 0),
                    tyre_blisters=(0, 0, 0, 0),
                    front_left_wing_damage=0,
                    front_right_wing_damage=0,
                    rear_wing_damage=0,
                    floor_damage=0,
                    diffuser_damage=0,
                    sidepod_damage=0,
                    drs_fault=0,
                    ers_fault=0,
                    gear_box_damage=2,
                    engine_damage=1,
                    engine_mguh_wear=10,
                    engine_es_wear=8,
                    engine_ce_wear=8,
                    engine_ice_wear=12,
                    engine_mguk_wear=10,
                    engine_tc_wear=10,
                    engine_blown=0,
                    engine_seized=0,
                )
            )

        # Urutkan posisi balapan 1..n_active berdasarkan total_distance tertinggi
        ranked_active = sorted(cars[:n_active], key=lambda item: item.total_distance, reverse=True)
        pos_by_car: dict[int, int] = {}
        front_gap_ms_by_car: dict[int, int] = {}
        leader_gap_ms_by_car: dict[int, int] = {}
        leader_dist = ranked_active[0].total_distance

        for rank_zero, car_obj in enumerate(ranked_active):
            pos = rank_zero + 1
            pos_by_car[car_obj.car_idx] = pos
            ref_mps = max(25.0, car_obj.speed_kph / 3.6)
            if rank_zero == 0:
                front_gap_ms_by_car[car_obj.car_idx] = 0
                leader_gap_ms_by_car[car_obj.car_idx] = 0
            else:
                ahead = ranked_active[rank_zero - 1]
                front_gap_ms_by_car[car_obj.car_idx] = max(
                    0, round(((ahead.total_distance - car_obj.total_distance) / ref_mps) * 1000.0)
                )
                leader_gap_ms_by_car[car_obj.car_idx] = max(
                    0, round(((leader_dist - car_obj.total_distance) / ref_mps) * 1000.0)
                )

        cur_player_pos = pos_by_car[player_car_index]
        if prev_player_pos is not None and cur_player_pos < prev_player_pos:
            overtaken_car = ranked_active[cur_player_pos].car_idx
            _emit_event(
                "OVTK",
                OvertakeDetails(
                    overtaking_vehicle_idx=player_car_index,
                    being_overtaken_vehicle_idx=overtaken_car,
                ),
                tick,
            )
        prev_player_pos = cur_player_pos

        lap_rows: list[LapData] = []
        for idx, c in enumerate(cars):
            if idx >= n_active:
                lap_rows.append(
                    LapData(0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.0, 0.0, 0.0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0.0, 255)
                )
                continue
            fg = front_gap_ms_by_car[idx]
            lg = leader_gap_ms_by_car[idx]
            sector_idx = 0 if c.lap_distance < sec2_start else (1 if c.lap_distance < sec3_start else 2)
            lap_rows.append(
                LapData(
                    last_lap_time_in_ms=c.last_lap_ms,
                    current_lap_time_in_ms=c.current_lap_ms,
                    sector1_time_ms_part=c.sector1_ms % 60_000,
                    sector1_time_minutes_part=c.sector1_ms // 60_000,
                    sector2_time_ms_part=c.sector2_ms % 60_000,
                    sector2_time_minutes_part=c.sector2_ms // 60_000,
                    delta_to_car_in_front_ms_part=fg % 60_000,
                    delta_to_car_in_front_minutes_part=min(255, fg // 60_000),
                    delta_to_race_leader_ms_part=lg % 60_000,
                    delta_to_race_leader_minutes_part=min(255, lg // 60_000),
                    lap_distance=_f32(c.lap_distance),
                    total_distance=_f32(c.total_distance),
                    safety_car_delta=_f32(1.2 if sc_active else 0.0),
                    car_position=pos_by_car[idx],
                    current_lap_num=c.lap_num,
                    pit_status=c.pit_status,
                    num_pit_stops=c.num_pit_stops,
                    sector=sector_idx,
                    current_lap_invalid=0,
                    penalties=0,
                    total_warnings=0,
                    corner_cutting_warnings=0,
                    num_unserved_drive_through_pens=0,
                    num_unserved_stop_go_pens=0,
                    grid_position=c.grid_pos,
                    driver_status=2 if c.pit_status != 0 else 4,
                    result_status=2,
                    pit_lane_timer_active=1 if c.pit_status != 0 else 0,
                    pit_lane_time_in_lane_in_ms=min(65535, c.pit_lane_ms),
                    pit_stop_timer_in_ms=min(65535, c.pit_stop_ms),
                    pit_stop_should_serve_pen=0,
                    speed_trap_fastest_speed=_f32(325.0 * c.pace_factor),
                    speed_trap_fastest_lap=1,
                )
            )

        # Kemas paket per tick: Motion, LapData, CarTelemetry
        _emit(
            pack_motion_packet(
                PacketMotionData(
                    header=make_header(
                        PacketId.MOTION,
                        packet_format=packet_format,
                        session_uid=session_uid,
                        session_time=session_time,
                        frame_identifier=frame_id,
                        overall_frame_identifier=overall_frame_id,
                        player_car_index=player_car_index,
                    ),
                    car_motion_data=tuple(motion_rows),
                )
            ),
            tick,
        )
        _emit(
            pack_lap_data_packet(
                PacketLapData(
                    header=make_header(
                        PacketId.LAP_DATA,
                        packet_format=packet_format,
                        session_uid=session_uid,
                        session_time=session_time,
                        frame_identifier=frame_id,
                        overall_frame_identifier=overall_frame_id,
                        player_car_index=player_car_index,
                    ),
                    lap_data=tuple(lap_rows),
                    time_trial_pb_car_idx=255,
                    time_trial_rival_car_idx=255,
                ),
                swapped_wire_order=swapped_lapdata_wire,
            ),
            tick,
        )
        _emit(
            pack_car_telemetry_packet(
                PacketCarTelemetryData(
                    header=make_header(
                        PacketId.CAR_TELEMETRY,
                        packet_format=packet_format,
                        session_uid=session_uid,
                        session_time=session_time,
                        frame_identifier=frame_id,
                        overall_frame_identifier=overall_frame_id,
                        player_car_index=player_car_index,
                    ),
                    car_telemetry_data=tuple(telem_rows),
                    mfd_panel_index=255,
                    mfd_panel_index_secondary_player=255,
                    suggested_gear=0,
                )
            ),
            tick,
        )

        if tick % 2 == 0:
            _emit(
                pack_car_status_packet(
                    PacketCarStatusData(
                        header=make_header(
                            PacketId.CAR_STATUS,
                            packet_format=packet_format,
                            session_uid=session_uid,
                            session_time=session_time,
                            frame_identifier=frame_id,
                            overall_frame_identifier=overall_frame_id,
                            player_car_index=player_car_index,
                        ),
                        car_status_data=tuple(status_rows),
                    )
                ),
                tick,
            )

        if tick % 10 == 0 or tick == 1:
            _emit(
                pack_car_damage_packet(
                    PacketCarDamageData(
                        header=make_header(
                            PacketId.CAR_DAMAGE,
                            packet_format=packet_format,
                            session_uid=session_uid,
                            session_time=session_time,
                            frame_identifier=frame_id,
                            overall_frame_identifier=overall_frame_id,
                            player_car_index=player_car_index,
                        ),
                        car_damage_data=tuple(damage_rows),
                    )
                ),
                tick,
            )
            sess_hdr = make_header(
                PacketId.SESSION,
                packet_format=packet_format,
                session_uid=session_uid,
                session_time=session_time,
                frame_identifier=frame_id,
                overall_frame_identifier=overall_frame_id,
                player_car_index=player_car_index,
            )
            sess_pkt = type(base_session_pkt)(
                **{
                    **{f: getattr(base_session_pkt, f) for f in base_session_pkt.__dataclass_fields__},
                    "header": sess_hdr,
                    "total_laps": target_player_laps + 2,
                    "track_length": round(track_length_m),
                    "safety_car_status": 1 if sc_active else 0,
                    "num_safety_car_periods": 1 if sc_deployed_once else 0,
                    "sector2_lap_distance_start": _f32(sec2_start),
                    "sector3_lap_distance_start": _f32(sec3_start),
                }
            )
            _emit(pack_session_packet(sess_pkt), tick)

    _emit_event("SEND", None, tick + 1)

    return SynthSessionResult(
        packets=packets,
        player_completed_laps_ms=tuple(cars[player_car_index].completed_laps_ms),
        events_emitted=tuple(events_emitted),
        track_length_m=track_length_m,
        corners=corners,
    )


def write_synth_session(file_path: Path | str, **sim_kwargs: object) -> SynthSessionResult:
    """Simulasikan sesi dan tulis langsung ke file .bin."""
    result = simulate_session(**sim_kwargs)  # type: ignore[arg-type]
    write_recorded_packets(file_path, result.packets)
    return result


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Buat file .bin sesi balapan sintetis F1 25.")
    parser.add_argument("--out", type=Path, required=True, help="Path file output .bin")
    parser.add_argument("--laps", type=int, default=3, help="Jumlah lap pemain (default: 3)")
    parser.add_argument("--hz", type=float, default=20.0, help="Frekuensi simulasi Hz (default: 20)")
    parser.add_argument("--format", type=int, choices=[2025, 2026], default=2025)
    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    args = build_arg_parser().parse_args(argv)
    res = write_synth_session(
        args.out,
        target_player_laps=args.laps,
        tick_hz=args.hz,
        packet_format=args.format,
    )
    logger.info(
        "Sesi sintetis ditulis ke %s: %d paket, lap selesai=%s, events=%s",
        args.out,
        len(res.packets),
        res.player_completed_laps_ms,
        res.events_emitted,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
