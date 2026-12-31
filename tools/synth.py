"""Generator paket UDP sintetis F1 25 / 2026 untuk 8 paket inti dan header."""

from __future__ import annotations

import math
import random
import struct
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.parser.header import (  # noqa: E402
    HEADER_SIZE,
    PacketHeader,
    PacketId,
    expected_packet_size,
    max_cars_for_format,
    pack_header,
)
from app.parser.packets import (  # noqa: E402
    ALL_EVENT_CODES,
    MAX_LAPS_IN_HISTORY,
    MAX_LAPS_IN_LAP_POSITIONS,
    MAX_TYRE_SETS,
    MAX_TYRE_STINTS,
    MAX_TYRE_STINTS_HISTORY,
    ActiveAeroZone,
    ButtonsDetails,
    CarDamageData,
    CarMotionData,
    CarSetupData,
    CarStatusData,
    CarTelemetryData,
    CollisionDetails,
    DriveThroughServedDetails,
    DRSDisabledDetails,
    DRSZone,
    EventDetails,
    FastestLapDetails,
    FinalClassificationData,
    FlashbackDetails,
    LapData,
    LapHistoryData,
    LiveryColour,
    LobbyInfoData,
    MarshalZone,
    OvertakeDetails,
    PacketCarDamageData,
    PacketCarSetupData,
    PacketCarStatusData,
    PacketCarTelemetryData,
    PacketEventData,
    PacketFinalClassificationData,
    PacketLapData,
    PacketLapPositionsData,
    PacketLobbyInfoData,
    PacketMotionData,
    PacketMotionExData,
    PacketParticipantsData,
    PacketSessionData,
    PacketSessionHistoryData,
    PacketTimeTrialData,
    PacketTyreSetsData,
    ParticipantData,
    PenaltyDetails,
    RaceWinnerDetails,
    RetirementDetails,
    SafetyCarDetails,
    SpeedTrapDetails,
    StartLightsDetails,
    StopGoServedDetails,
    TeamMateInPitsDetails,
    TimeTrialDataSet,
    TyreSetData,
    TyreStintHistoryData,
    WeatherForecastSample,
    pack_car_damage_packet,
    pack_car_setup_packet,
    pack_car_status_packet,
    pack_car_telemetry_packet,
    pack_event_packet,
    pack_final_classification_packet,
    pack_lap_data_packet,
    pack_lap_positions_packet,
    pack_lobby_info_packet,
    pack_motion_ex_packet,
    pack_motion_packet,
    pack_participants_packet,
    pack_session_history_packet,
    pack_session_packet,
    pack_time_trial_packet,
    pack_tyre_sets_packet,
)
from app.udp.recorder import RecordedPacket  # noqa: E402

_F32 = struct.Struct("<f")


def _f32(val: float) -> float:
    """Bulatkan float ke presisi IEEE-754 float32 agar round-trip identik."""
    return float(_F32.unpack(_F32.pack(val))[0])


def make_header(
    packet_id: int,
    *,
    packet_format: int = 2025,
    packet_version: int = 1,
    game_major_version: int = 1,
    game_minor_version: int = 5,
    session_uid: int = 0x5174CAFE20250001,
    session_time: float = 0.0,
    frame_identifier: int = 0,
    overall_frame_identifier: int | None = None,
    player_car_index: int = 0,
    secondary_player_car_index: int = 255,
) -> PacketHeader:
    """Bangun PacketHeader valid untuk format 2025 atau 2026."""
    game_year = packet_format % 100
    overall_frame = (
        overall_frame_identifier if overall_frame_identifier is not None else frame_identifier
    )
    return PacketHeader(
        packet_format=packet_format,
        game_year=game_year,
        game_major_version=game_major_version,
        game_minor_version=game_minor_version,
        packet_version=packet_version,
        packet_id=int(packet_id),
        session_uid=session_uid,
        session_time=_f32(session_time),
        frame_identifier=frame_identifier,
        overall_frame_identifier=overall_frame,
        player_car_index=player_car_index,
        secondary_player_car_index=secondary_player_car_index,
    )


def make_header_valid_packet(
    packet_id: int,
    *,
    packet_format: int = 2025,
    pad_to_spec_size: bool = True,
    rng: random.Random | None = None,
    **header_kwargs: int | float,
) -> bytes:
    """Bangun paket dengan header valid dan body berukuran sesuai spesifikasi."""
    hdr = make_header(packet_id, packet_format=packet_format, **header_kwargs)  # type: ignore[arg-type]
    hdr_bytes = pack_header(hdr)
    if not pad_to_spec_size:
        return hdr_bytes

    total_size = expected_packet_size(packet_format, int(packet_id))
    if total_size is None or total_size <= HEADER_SIZE:
        return hdr_bytes

    body_len = total_size - HEADER_SIZE
    body = rng.randbytes(body_len) if rng is not None else bytes(body_len)
    return hdr_bytes + body


def build_motion_packet(
    rng: random.Random | None = None,
    *,
    packet_format: int = 2025,
    header: PacketHeader | None = None,
) -> tuple[PacketMotionData, bytes]:
    r = rng or random.Random(100)
    hdr = header or make_header(PacketId.MOTION, packet_format=packet_format)
    max_cars = max_cars_for_format(hdr.packet_format)
    cars: list[CarMotionData] = []
    for i in range(max_cars):
        angle = (2.0 * math.pi * i) / max_cars
        gx = round(r.uniform(-4.5, 4.5), 3) if hdr.packet_format == 2026 else _f32(r.uniform(-4.5, 4.5))
        gy = round(r.uniform(-5.0, 2.5), 3) if hdr.packet_format == 2026 else _f32(r.uniform(-5.0, 2.5))
        gz = round(r.uniform(-1.5, 2.5), 3) if hdr.packet_format == 2026 else _f32(r.uniform(-1.5, 2.5))
        cars.append(
            CarMotionData(
                world_position_x=_f32(400.0 * math.cos(angle)),
                world_position_y=_f32(r.uniform(-2.0, 5.0)),
                world_position_z=_f32(250.0 * math.sin(angle)),
                world_velocity_x=_f32(r.uniform(-80.0, 80.0)),
                world_velocity_y=_f32(r.uniform(-1.0, 1.0)),
                world_velocity_z=_f32(r.uniform(-80.0, 80.0)),
                world_forward_dir_x=r.randint(-32767, 32767),
                world_forward_dir_y=r.randint(-1000, 1000),
                world_forward_dir_z=r.randint(-32767, 32767),
                world_right_dir_x=r.randint(-32767, 32767),
                world_right_dir_y=r.randint(-1000, 1000),
                world_right_dir_z=r.randint(-32767, 32767),
                g_force_lateral=gx,
                g_force_longitudinal=gy,
                g_force_vertical=gz,
                yaw=_f32(r.uniform(-math.pi, math.pi)),
                pitch=_f32(r.uniform(-0.1, 0.1)),
                roll=_f32(r.uniform(-0.1, 0.1)),
            )
        )
    pkt = PacketMotionData(header=hdr, car_motion_data=tuple(cars))
    return pkt, pack_motion_packet(pkt)


def build_session_packet(
    rng: random.Random | None = None,
    *,
    packet_format: int = 2025,
    header: PacketHeader | None = None,
) -> tuple[PacketSessionData, bytes]:
    r = rng or random.Random(101)
    hdr = header or make_header(PacketId.SESSION, packet_format=packet_format)
    num_mz = 5
    marshal_zones = tuple(
        MarshalZone(zone_start=_f32(i / num_mz) if i < num_mz else 0.0, zone_flag=1 if i < num_mz else 0)
        for i in range(21)
    )
    num_wf = 4
    forecasts = tuple(
        WeatherForecastSample(
            session_type=10 if i < num_wf else 0,
            time_offset=i * 5 if i < num_wf else 0,
            weather=r.randint(0, 2) if i < num_wf else 0,
            track_temperature=r.randint(25, 42) if i < num_wf else 0,
            track_temperature_change=r.randint(0, 2) if i < num_wf else 0,
            air_temperature=r.randint(18, 32) if i < num_wf else 0,
            air_temperature_change=r.randint(0, 2) if i < num_wf else 0,
            rain_percentage=r.randint(0, 40) if i < num_wf else 0,
        )
        for i in range(64)
    )
    weekend_structure = (1, 2, 3, 6, 10, 0, 0, 0, 0, 0, 0, 0)

    extra_2026: dict[str, object] = {}
    if hdr.packet_format == 2026:
        aero_zones = tuple(
            ActiveAeroZone(_f32(0.1 * i), _f32(0.1 * i + 0.05)) if i < 2 else ActiveAeroZone(0.0, 0.0)
            for i in range(8)
        )
        drs_zones = tuple(
            DRSZone(_f32(0.2 * i + 0.1), _f32(0.2 * i + 0.25)) if i < 2 else DRSZone(0.0, 0.0)
            for i in range(4)
        )
        extra_2026 = {
            "active_aero_track_status": 0,
            "num_active_aero_zones_full": 2,
            "active_aero_zones_full": aero_zones,
            "num_active_aero_zones_partial": 2,
            "active_aero_zones_partial": aero_zones,
            "num_drs_zones": 2,
            "drs_zones": drs_zones,
            "start_reaction_time": _f32(0.215),
            "anti_lock_brakes_assist": 0,
            "traction_control_assist": 0,
            "dynamic_racing_line_hi_vis": 0,
            "dynamic_racing_line_colour_blind": 0,
            "recurring_rewind_prompt": 0,
        }

    pkt = PacketSessionData(
        header=hdr,
        weather=r.randint(0, 2),
        track_temperature=r.randint(28, 45),
        air_temperature=r.randint(20, 33),
        total_laps=15,
        track_length=5412,
        session_type=10,
        track_id=3,
        formula=0 if hdr.packet_format == 2025 else 13,
        session_time_left=1800,
        session_duration=2400,
        pit_speed_limit=80,
        game_paused=0,
        is_spectating=0,
        spectator_car_index=255,
        sli_pro_native_support=0,
        num_marshal_zones=num_mz,
        marshal_zones=marshal_zones,
        safety_car_status=0,
        network_game=0,
        num_weather_forecast_samples=num_wf,
        weather_forecast_samples=forecasts,
        forecast_accuracy=0,
        ai_difficulty=95,
        season_link_identifier=1001,
        weekend_link_identifier=2002,
        session_link_identifier=3003,
        pit_stop_window_ideal_lap=6,
        pit_stop_window_latest_lap=9,
        pit_stop_rejoin_position=8,
        steering_assist=0,
        braking_assist=0,
        gearbox_assist=1,
        pit_assist=0,
        pit_release_assist=0,
        ers_assist=0,
        drs_assist=0,
        dynamic_racing_line=1,
        dynamic_racing_line_type=1,
        game_mode=3,
        rule_set=0,
        time_of_day=900,
        session_length=4,
        speed_units_lead_player=1,
        temperature_units_lead_player=0,
        speed_units_secondary_player=1,
        temperature_units_secondary_player=0,
        num_safety_car_periods=0,
        num_virtual_safety_car_periods=0,
        num_red_flag_periods=0,
        equal_car_performance=0,
        recovery_mode=1,
        flashback_limit=3,
        surface_type=1,
        low_fuel_mode=1,
        race_starts=0,
        tyre_temperature=1,
        pit_lane_tyre_sim=0,
        car_damage=2,
        car_damage_rate=1,
        collisions=2,
        collisions_off_for_first_lap_only=0,
        mp_unsafe_pit_release=0,
        mp_off_for_griefing=0,
        corner_cutting_stringency=0,
        parc_ferme_rules=1,
        pit_stop_experience=2,
        safety_car=2,
        safety_car_experience=1,
        formation_lap=1,
        formation_lap_experience=1,
        red_flags=2,
        affects_licence_level_solo=1,
        affects_licence_level_mp=0,
        num_sessions_in_weekend=5,
        weekend_structure=weekend_structure,
        sector2_lap_distance_start=_f32(1800.0),
        sector3_lap_distance_start=_f32(3650.0),
        **extra_2026,  # type: ignore[arg-type]
    )
    return pkt, pack_session_packet(pkt)


def build_lap_data_packet(
    rng: random.Random | None = None,
    *,
    packet_format: int = 2025,
    header: PacketHeader | None = None,
    swapped_wire_order: bool = False,
    active_cars: int | None = None,
) -> tuple[PacketLapData, bytes]:
    r = rng or random.Random(102)
    hdr = header or make_header(PacketId.LAP_DATA, packet_format=packet_format)
    max_cars = max_cars_for_format(hdr.packet_format)
    n_active = active_cars if active_cars is not None else (22 if hdr.packet_format == 2025 else 22)

    grid_order = list(range(1, n_active + 1))
    r.shuffle(grid_order)

    cars: list[LapData] = []
    for idx in range(max_cars):
        if idx < n_active:
            pos = idx + 1
            grid_pos = grid_order[idx]
            driver_status = 4  # on track
            result_status = 2  # active
            lap_dist = _f32(r.uniform(0.0, 5400.0))
            cur_lap = r.randint(1, 15)
            last_ms = r.randint(88_000, 95_000)
            cur_ms = r.randint(1_000, 85_000)
            trap_speed = _f32(r.uniform(305.0, 345.0))
        else:
            pos = 0
            grid_pos = 0
            driver_status = 0
            result_status = 1  # inactive
            lap_dist = _f32(0.0)
            cur_lap = 0
            last_ms = 0
            cur_ms = 0
            trap_speed = _f32(0.0)

        cars.append(
            LapData(
                last_lap_time_in_ms=last_ms,
                current_lap_time_in_ms=cur_ms,
                sector1_time_ms_part=28_500 if idx < n_active else 0,
                sector1_time_minutes_part=0,
                sector2_time_ms_part=31_200 if idx < n_active else 0,
                sector2_time_minutes_part=0,
                delta_to_car_in_front_ms_part=0 if pos <= 1 else r.randint(200, 1800),
                delta_to_car_in_front_minutes_part=0,
                delta_to_race_leader_ms_part=0 if pos <= 1 else (pos - 1) * 850,
                delta_to_race_leader_minutes_part=0,
                lap_distance=lap_dist,
                total_distance=_f32(max(0, cur_lap - 1) * 5412.0 + lap_dist),
                safety_car_delta=_f32(0.0),
                car_position=pos,
                current_lap_num=cur_lap,
                pit_status=0,
                num_pit_stops=r.randint(0, 1) if idx < n_active else 0,
                sector=min(2, int(lap_dist // 1805)),
                current_lap_invalid=0,
                penalties=0,
                total_warnings=r.randint(0, 2) if idx < n_active else 0,
                corner_cutting_warnings=r.randint(0, 1) if idx < n_active else 0,
                num_unserved_drive_through_pens=0,
                num_unserved_stop_go_pens=0,
                grid_position=grid_pos,
                driver_status=driver_status,
                result_status=result_status,
                pit_lane_timer_active=0,
                pit_lane_time_in_lane_in_ms=0,
                pit_stop_timer_in_ms=0,
                pit_stop_should_serve_pen=0,
                speed_trap_fastest_speed=trap_speed,
                speed_trap_fastest_lap=1 if idx < n_active else 255,
            )
        )

    pkt = PacketLapData(
        header=hdr,
        lap_data=tuple(cars),
        time_trial_pb_car_idx=255,
        time_trial_rival_car_idx=255,
        swapped_status_grid=swapped_wire_order,
    )
    return pkt, pack_lap_data_packet(pkt, swapped_wire_order=swapped_wire_order)


def build_event_packet(
    event_code: str = "FTLP",
    rng: random.Random | None = None,
    *,
    packet_format: int = 2025,
    header: PacketHeader | None = None,
    details: EventDetails | None = None,
) -> tuple[PacketEventData, bytes]:
    r = rng or random.Random(103)
    hdr = header or make_header(PacketId.EVENT, packet_format=packet_format)
    code = event_code.upper()
    if code not in ALL_EVENT_CODES:
        raise ValueError(f"Kode event tidak dikenal: {code!r}")

    if details is None:
        if code in ("SSTA", "SEND", "DRSE", "CHQF", "LGOT", "RDFL"):
            det: EventDetails = None
        elif code == "FTLP":
            det = FastestLapDetails(vehicle_idx=r.randint(0, 19), lap_time=_f32(89.432))
        elif code == "RTMT":
            det = RetirementDetails(vehicle_idx=r.randint(0, 19), reason=8)
        elif code == "DRSD":
            det = DRSDisabledDetails(reason=1)
        elif code == "TMPT":
            det = TeamMateInPitsDetails(vehicle_idx=1)
        elif code == "RCWN":
            det = RaceWinnerDetails(vehicle_idx=0)
        elif code == "PENA":
            det = PenaltyDetails(
                penalty_type=4,
                infringement_type=7,
                vehicle_idx=3,
                other_vehicle_idx=255,
                time=5,
                lap_num=4,
                places_gained=0,
            )
        elif code == "SPTP":
            det = SpeedTrapDetails(
                vehicle_idx=0,
                speed=_f32(338.4),
                is_overall_fastest_in_session=1,
                is_driver_fastest_in_session=1,
                fastest_vehicle_idx_in_session=0,
                fastest_speed_in_session=_f32(338.4),
            )
        elif code == "STLG":
            det = StartLightsDetails(num_lights=r.randint(1, 5))
        elif code == "DTSV":
            det = DriveThroughServedDetails(vehicle_idx=5)
        elif code == "SGSV":
            det = StopGoServedDetails(vehicle_idx=6, stop_time=_f32(10.0))
        elif code == "FLBK":
            det = FlashbackDetails(
                flashback_frame_identifier=1200,
                flashback_session_time=_f32(20.0),
            )
        elif code == "BUTN":
            det = ButtonsDetails(button_status=0x00000005)
        elif code == "OVTK":
            det = OvertakeDetails(overtaking_vehicle_idx=0, being_overtaken_vehicle_idx=2)
        elif code == "SCAR":
            det = SafetyCarDetails(safety_car_type=1, event_type=0)
        elif code == "COLL":
            det = CollisionDetails(
                vehicle1_idx=2,
                vehicle2_idx=7,
                severity=1 if hdr.packet_format == 2026 else None,
            )
        else:
            det = None
    else:
        det = details

    pkt = PacketEventData(header=hdr, event_string_code=code, details=det)
    return pkt, pack_event_packet(pkt)


def build_participants_packet(
    rng: random.Random | None = None,
    *,
    packet_format: int = 2025,
    header: PacketHeader | None = None,
    num_active_cars: int = 22,
) -> tuple[PacketParticipantsData, bytes]:
    r = rng or random.Random(104)
    hdr = header or make_header(PacketId.PARTICIPANTS, packet_format=packet_format)
    max_cars = max_cars_for_format(hdr.packet_format)
    human_driver_id = 255 if hdr.packet_format == 2025 else 65535
    participants: list[ParticipantData] = []
    for i in range(max_cars):
        active = i < num_active_cars
        colours = (
            LiveryColour(r.randint(0, 255), r.randint(0, 255), r.randint(0, 255)),
            LiveryColour(r.randint(0, 255), r.randint(0, 255), r.randint(0, 255)),
            LiveryColour(0, 0, 0),
            LiveryColour(255, 255, 255),
        )
        participants.append(
            ParticipantData(
                ai_controlled=0 if i == hdr.player_car_index else 1,
                driver_id=human_driver_id if i == hdr.player_car_index else (10 + i),
                network_id=i,
                team_id=i // 2,
                my_team=0,
                race_number=(i + 1) if active else 0,
                nationality=r.randint(1, 60) if active else 0,
                name=("Player" if i == hdr.player_car_index else f"Driver_{i:02d}") if active else "",
                your_telemetry=1,
                show_online_names=1,
                tech_level=850 if active else 0,
                platform=1 if i == hdr.player_car_index else 255,
                num_colours=2 if active else 0,
                livery_colours=colours,
            )
        )
    pkt = PacketParticipantsData(
        header=hdr,
        num_active_cars=num_active_cars,
        participants=tuple(participants),
    )
    return pkt, pack_participants_packet(pkt)


def build_car_telemetry_packet(
    rng: random.Random | None = None,
    *,
    packet_format: int = 2025,
    header: PacketHeader | None = None,
) -> tuple[PacketCarTelemetryData, bytes]:
    r = rng or random.Random(106)
    hdr = header or make_header(PacketId.CAR_TELEMETRY, packet_format=packet_format)
    max_cars = max_cars_for_format(hdr.packet_format)
    cars: list[CarTelemetryData] = []
    for _ in range(max_cars):
        speed = r.randint(60, 355)
        gear = min(8, max(1, speed // 42))
        throttle = _f32(r.uniform(0.0, 1.0))
        brake = _f32(0.0 if throttle > 0.2 else r.uniform(0.0, 1.0))
        cars.append(
            CarTelemetryData(
                speed=speed,
                throttle=throttle,
                steer=_f32(r.uniform(-0.6, 0.6)),
                brake=brake,
                clutch=0,
                gear=gear,
                engine_rpm=r.randint(8_500, 12_800),
                drs=1 if speed > 290 and brake == 0.0 else 0,
                rev_lights_percent=r.randint(0, 100),
                rev_lights_bit_value=r.randint(0, 0x7FFF),
                brakes_temperature=(
                    r.randint(350, 850),
                    r.randint(350, 850),
                    r.randint(400, 920),
                    r.randint(400, 920),
                ),
                tyres_surface_temperature=(
                    r.randint(85, 105),
                    r.randint(85, 105),
                    r.randint(88, 108),
                    r.randint(88, 108),
                ),
                tyres_inner_temperature=(
                    r.randint(90, 104),
                    r.randint(90, 104),
                    r.randint(92, 106),
                    r.randint(92, 106),
                ),
                engine_temperature=r.randint(105, 128),
                tyres_pressure=(
                    _f32(r.uniform(20.5, 22.5)),
                    _f32(r.uniform(20.5, 22.5)),
                    _f32(r.uniform(22.0, 24.5)),
                    _f32(r.uniform(22.0, 24.5)),
                ),
                surface_type=(0, 0, 0, 0),
            )
        )
    pkt = PacketCarTelemetryData(
        header=hdr,
        car_telemetry_data=tuple(cars),
        mfd_panel_index=255,
        mfd_panel_index_secondary_player=255,
        suggested_gear=0,
    )
    return pkt, pack_car_telemetry_packet(pkt)


def build_car_status_packet(
    rng: random.Random | None = None,
    *,
    packet_format: int = 2025,
    header: PacketHeader | None = None,
) -> tuple[PacketCarStatusData, bytes]:
    r = rng or random.Random(107)
    hdr = header or make_header(PacketId.CAR_STATUS, packet_format=packet_format)
    max_cars = max_cars_for_format(hdr.packet_format)
    cars: list[CarStatusData] = []
    for _ in range(max_cars):
        cars.append(
            CarStatusData(
                traction_control=0,
                anti_lock_brakes=0,
                fuel_mix=1,
                front_brake_bias=r.randint(52, 58),
                pit_limiter_status=0,
                fuel_in_tank=_f32(r.uniform(12.0, 45.0)),
                fuel_capacity=_f32(110.0),
                fuel_remaining_laps=_f32(r.uniform(0.8, 8.5)),
                max_rpm=13_000,
                idle_rpm=4_000,
                max_gears=8,
                drs_allowed=r.randint(0, 1),
                drs_activation_distance=r.choice((0, 120, 350)),
                actual_tyre_compound=18,
                visual_tyre_compound=17,
                tyres_age_laps=r.randint(0, 18),
                vehicle_fia_flags=0,
                engine_power_ice=_f32(550_000.0),
                engine_power_mguk=_f32(120_000.0),
                ers_store_energy=_f32(r.uniform(500_000.0, 4_000_000.0)),
                ers_deploy_mode=1,
                ers_harvested_this_lap_mguk=_f32(r.uniform(0.0, 800_000.0)),
                ers_harvested_this_lap_mguh=_f32(r.uniform(0.0, 900_000.0)),
                ers_deployed_this_lap=_f32(r.uniform(0.0, 1_200_000.0)),
                network_paused=0,
                ers_harvest_limit_per_lap=_f32(8_500_000.0) if hdr.packet_format == 2026 else 0.0,
            )
        )
    pkt = PacketCarStatusData(header=hdr, car_status_data=tuple(cars))
    return pkt, pack_car_status_packet(pkt)


def build_car_damage_packet(
    rng: random.Random | None = None,
    *,
    packet_format: int = 2025,
    header: PacketHeader | None = None,
) -> tuple[PacketCarDamageData, bytes]:
    r = rng or random.Random(110)
    hdr = header or make_header(PacketId.CAR_DAMAGE, packet_format=packet_format)
    max_cars = max_cars_for_format(hdr.packet_format)
    cars: list[CarDamageData] = []
    for _ in range(max_cars):
        cars.append(
            CarDamageData(
                tyres_wear=(
                    _f32(r.uniform(0.0, 45.0)),
                    _f32(r.uniform(0.0, 45.0)),
                    _f32(r.uniform(0.0, 50.0)),
                    _f32(r.uniform(0.0, 50.0)),
                ),
                tyres_damage=(0, 0, r.randint(0, 5), r.randint(0, 5)),
                brakes_damage=(0, 0, 0, 0),
                tyre_blisters=(0, 0, r.randint(0, 3), r.randint(0, 3)),
                front_left_wing_damage=r.randint(0, 10),
                front_right_wing_damage=r.randint(0, 10),
                rear_wing_damage=0,
                floor_damage=r.randint(0, 5),
                diffuser_damage=0,
                sidepod_damage=0,
                drs_fault=0,
                ers_fault=0,
                gear_box_damage=r.randint(0, 12),
                engine_damage=r.randint(0, 8),
                engine_mguh_wear=r.randint(5, 25),
                engine_es_wear=r.randint(5, 20),
                engine_ce_wear=r.randint(5, 20),
                engine_ice_wear=r.randint(5, 30),
                engine_mguk_wear=r.randint(5, 25),
                engine_tc_wear=r.randint(5, 25),
                engine_blown=0,
                engine_seized=0,
            )
        )
    pkt = PacketCarDamageData(header=hdr, car_damage_data=tuple(cars))
    return pkt, pack_car_damage_packet(pkt)


def build_car_setup_packet(
    rng: random.Random | None = None,
    *,
    packet_format: int = 2025,
    header: PacketHeader | None = None,
) -> tuple[PacketCarSetupData, bytes]:
    r = rng or random.Random(105)
    hdr = header or make_header(PacketId.CAR_SETUPS, packet_format=packet_format)
    max_cars = max_cars_for_format(hdr.packet_format)
    setups: list[CarSetupData] = []
    for _ in range(max_cars):
        setups.append(
            CarSetupData(
                front_wing=r.randint(15, 38),
                rear_wing=r.randint(14, 36),
                on_throttle=r.randint(50, 75),
                off_throttle=r.randint(50, 65),
                front_camber=_f32(r.uniform(-3.5, -2.5)),
                rear_camber=_f32(r.uniform(-2.0, -1.0)),
                front_toe=_f32(r.uniform(0.0, 0.15)),
                rear_toe=_f32(r.uniform(0.1, 0.3)),
                front_suspension=r.randint(20, 41),
                rear_suspension=r.randint(5, 25),
                front_anti_roll_bar=r.randint(5, 21),
                rear_anti_roll_bar=r.randint(1, 15),
                front_suspension_height=r.randint(20, 38),
                rear_suspension_height=r.randint(40, 65),
                brake_pressure=100,
                brake_bias=r.randint(52, 58),
                engine_braking=r.randint(50, 100),
                rear_left_tyre_pressure=_f32(r.uniform(20.0, 22.5)),
                rear_right_tyre_pressure=_f32(r.uniform(20.0, 22.5)),
                front_left_tyre_pressure=_f32(r.uniform(22.0, 24.5)),
                front_right_tyre_pressure=_f32(r.uniform(22.0, 24.5)),
                ballast=0,
                fuel_load=_f32(r.uniform(15.0, 55.0)),
            )
        )
    pkt = PacketCarSetupData(
        header=hdr,
        car_setups=tuple(setups),
        next_front_wing_value=_f32(25.0),
    )
    return pkt, pack_car_setup_packet(pkt)


def build_final_classification_packet(
    rng: random.Random | None = None,
    *,
    packet_format: int = 2025,
    header: PacketHeader | None = None,
    num_cars: int = 20,
) -> tuple[PacketFinalClassificationData, bytes]:
    r = rng or random.Random(108)
    hdr = header or make_header(PacketId.FINAL_CLASSIFICATION, packet_format=packet_format)
    max_cars = max_cars_for_format(hdr.packet_format)
    items: list[FinalClassificationData] = []
    points_table = [25, 18, 15, 12, 10, 8, 6, 4, 2, 1]
    for i in range(max_cars):
        active = i < num_cars
        pos = i + 1 if active else 0
        pts = points_table[i] if active and i < len(points_table) else 0
        items.append(
            FinalClassificationData(
                position=pos,
                num_laps=15 if active else 0,
                grid_position=pos,
                points=pts,
                num_pit_stops=1 if active else 0,
                result_status=3 if active else 1,
                result_reason=2 if active else 4,
                best_lap_time_ms=r.randint(87_500, 92_000) if active else 0,
                total_race_time=1350.0 + i * 2.4 if active else 0.0,
                penalties_time=0,
                num_penalties=0,
                num_tyre_stints=2 if active else 0,
                tyre_stints_actual=(18, 16, 0, 0, 0, 0, 0, 0) if active else (0,) * MAX_TYRE_STINTS,
                tyre_stints_visual=(17, 18, 0, 0, 0, 0, 0, 0) if active else (0,) * MAX_TYRE_STINTS,
                tyre_stints_end_laps=(7, 15, 0, 0, 0, 0, 0, 0) if active else (0,) * MAX_TYRE_STINTS,
            )
        )
    pkt = PacketFinalClassificationData(
        header=hdr,
        num_cars=num_cars,
        classification_data=tuple(items),
    )
    return pkt, pack_final_classification_packet(pkt)


def build_lobby_info_packet(
    rng: random.Random | None = None,
    *,
    packet_format: int = 2025,
    header: PacketHeader | None = None,
    num_players: int = 12,
) -> tuple[PacketLobbyInfoData, bytes]:
    r = rng or random.Random(109)
    hdr = header or make_header(PacketId.LOBBY_INFO, packet_format=packet_format)
    max_cars = max_cars_for_format(hdr.packet_format)
    players: list[LobbyInfoData] = []
    for i in range(max_cars):
        active = i < num_players
        players.append(
            LobbyInfoData(
                ai_controlled=0 if i == 0 else 1,
                team_id=(i // 2) if active else (255 if hdr.packet_format == 2025 else 65535),
                nationality=r.randint(1, 50) if active else 0,
                platform=1 if i == 0 else 255,
                name=("Player" if i == 0 else f"Lobby_{i:02d}") if active else "",
                car_number=(i + 1) if active else 0,
                your_telemetry=1,
                show_online_names=1,
                tech_level=800 if active else 0,
                ready_status=1 if active else 0,
            )
        )
    pkt = PacketLobbyInfoData(
        header=hdr,
        num_players=num_players,
        lobby_players=tuple(players),
    )
    return pkt, pack_lobby_info_packet(pkt)


def build_session_history_packet(
    rng: random.Random | None = None,
    *,
    packet_format: int = 2025,
    header: PacketHeader | None = None,
    car_idx: int = 0,
    num_laps: int = 5,
) -> tuple[PacketSessionHistoryData, bytes]:
    r = rng or random.Random(111)
    hdr = header or make_header(PacketId.SESSION_HISTORY, packet_format=packet_format)
    laps: list[LapHistoryData] = []
    best_lap_idx = 1
    best_ms = 999_999
    for i in range(MAX_LAPS_IN_HISTORY):
        if i < num_laps:
            s1 = r.randint(27_500, 29_500)
            s2 = r.randint(30_000, 32_500)
            s3 = r.randint(28_000, 30_500)
            total = s1 + s2 + s3
            if total < best_ms:
                best_ms = total
                best_lap_idx = i + 1
            laps.append(
                LapHistoryData(
                    lap_time_ms=total,
                    sector1_time_ms_part=s1,
                    sector1_time_minutes_part=0,
                    sector2_time_ms_part=s2,
                    sector2_time_minutes_part=0,
                    sector3_time_ms_part=s3,
                    sector3_time_minutes_part=0,
                    lap_valid_bit_flags=0x0F,
                )
            )
        else:
            laps.append(LapHistoryData(0, 0, 0, 0, 0, 0, 0, 0))
    stints = [
        TyreStintHistoryData(end_lap=3, tyre_actual_compound=18, tyre_visual_compound=17),
        TyreStintHistoryData(end_lap=255, tyre_actual_compound=16, tyre_visual_compound=18),
    ]
    while len(stints) < MAX_TYRE_STINTS_HISTORY:
        stints.append(TyreStintHistoryData(0, 0, 0))
    pkt = PacketSessionHistoryData(
        header=hdr,
        car_idx=car_idx,
        num_laps=num_laps,
        num_tyre_stints=2,
        best_lap_time_lap_num=best_lap_idx,
        best_sector1_lap_num=best_lap_idx,
        best_sector2_lap_num=best_lap_idx,
        best_sector3_lap_num=best_lap_idx,
        lap_history_data=tuple(laps),
        tyre_stints_history_data=tuple(stints),
    )
    return pkt, pack_session_history_packet(pkt)


def build_tyre_sets_packet(
    rng: random.Random | None = None,
    *,
    packet_format: int = 2025,
    header: PacketHeader | None = None,
    car_idx: int = 0,
    fitted_idx: int = 0,
) -> tuple[PacketTyreSetsData, bytes]:
    r = rng or random.Random(112)
    hdr = header or make_header(PacketId.TYRE_SETS, packet_format=packet_format)
    sets: list[TyreSetData] = []
    # 13 dry (soft/medium/hard) + 7 wet (inter/wet)
    for i in range(MAX_TYRE_SETS):
        if i < 6:
            actual, visual, usable = 20, 16, 12  # Soft
        elif i < 10:
            actual, visual, usable = 18, 17, 22  # Medium
        elif i < 13:
            actual, visual, usable = 16, 18, 32  # Hard
        elif i < 17:
            actual, visual, usable = 7, 7, 20  # Inter
        else:
            actual, visual, usable = 8, 8, 25  # Wet
        wear = r.randint(0, 25) if i == fitted_idx else 0
        sets.append(
            TyreSetData(
                actual_tyre_compound=actual,
                visual_tyre_compound=visual,
                wear=wear,
                available=1,
                recommended_session=10,
                life_span=max(1, usable - (wear // 5)),
                usable_life=usable,
                lap_delta_time=0 if i == fitted_idx else r.randint(-600, 900),
                fitted=1 if i == fitted_idx else 0,
            )
        )
    pkt = PacketTyreSetsData(
        header=hdr,
        car_idx=car_idx,
        tyre_set_data=tuple(sets),
        fitted_idx=fitted_idx,
    )
    return pkt, pack_tyre_sets_packet(pkt)


def build_motion_ex_packet(
    rng: random.Random | None = None,
    *,
    packet_format: int = 2025,
    header: PacketHeader | None = None,
    wheel_slip_ratio: tuple[float, float, float, float] | None = None,
) -> tuple[PacketMotionExData, bytes]:
    r = rng or random.Random(113)
    hdr = header or make_header(PacketId.MOTION_EX, packet_format=packet_format)
    slip = (
        tuple(_f32(x) for x in wheel_slip_ratio)
        if wheel_slip_ratio is not None
        else tuple(_f32(r.uniform(-0.08, 0.08)) for _ in range(4))
    )
    pkt = PacketMotionExData(
        header=hdr,
        suspension_position=tuple(_f32(r.uniform(-12.0, 12.0)) for _ in range(4)),  # type: ignore[arg-type]
        suspension_velocity=tuple(_f32(r.uniform(-50.0, 50.0)) for _ in range(4)),  # type: ignore[arg-type]
        suspension_acceleration=tuple(_f32(r.uniform(-200.0, 200.0)) for _ in range(4)),  # type: ignore[arg-type]
        wheel_speed=tuple(_f32(r.uniform(35.0, 85.0)) for _ in range(4)),  # type: ignore[arg-type]
        wheel_slip_ratio=slip,  # type: ignore[arg-type]
        wheel_slip_angle=tuple(_f32(r.uniform(-0.15, 0.15)) for _ in range(4)),  # type: ignore[arg-type]
        wheel_lat_force=tuple(_f32(r.uniform(-4000.0, 4000.0)) for _ in range(4)),  # type: ignore[arg-type]
        wheel_long_force=tuple(_f32(r.uniform(-6000.0, 5000.0)) for _ in range(4)),  # type: ignore[arg-type]
        height_of_cog_above_ground=_f32(0.28),
        local_velocity_x=_f32(0.5),
        local_velocity_y=_f32(0.0),
        local_velocity_z=_f32(65.0),
        angular_velocity_x=_f32(0.01),
        angular_velocity_y=_f32(0.15),
        angular_velocity_z=_f32(-0.01),
        angular_acceleration_x=_f32(0.0),
        angular_acceleration_y=_f32(0.05),
        angular_acceleration_z=_f32(0.0),
        front_wheels_angle=_f32(0.08),
        wheel_vert_force=tuple(_f32(r.uniform(2500.0, 5500.0)) for _ in range(4)),  # type: ignore[arg-type]
        front_aero_height=_f32(0.025),
        rear_aero_height=_f32(0.055),
        front_roll_angle=_f32(0.012),
        rear_roll_angle=_f32(0.015),
        chassis_yaw=_f32(0.02),
        chassis_pitch=_f32(-0.01),
        wheel_camber=(_f32(-0.03), _f32(-0.03), _f32(-0.055), _f32(-0.055)),
        wheel_camber_gain=(_f32(0.002), _f32(0.002), _f32(0.004), _f32(0.004)),
    )
    return pkt, pack_motion_ex_packet(pkt)


def build_time_trial_packet(
    rng: random.Random | None = None,
    *,
    packet_format: int = 2025,
    header: PacketHeader | None = None,
) -> tuple[PacketTimeTrialData, bytes]:
    r = rng or random.Random(114)
    hdr = header or make_header(PacketId.TIME_TRIAL, packet_format=packet_format)

    def _ds(car_idx: int, base_ms: int) -> TimeTrialDataSet:
        s1 = base_ms // 3
        s2 = base_ms // 3 + 1200
        s3 = base_ms - s1 - s2
        return TimeTrialDataSet(
            car_idx=car_idx,
            team_id=r.randint(0, 9),
            lap_time_ms=base_ms,
            sector1_time_ms=s1,
            sector2_time_ms=s2,
            sector3_time_ms=s3,
            traction_control=0,
            gearbox_assist=0,
            anti_lock_brakes=0,
            equal_car_performance=1,
            custom_setup=1,
            valid=1,
        )

    pkt = PacketTimeTrialData(
        header=hdr,
        player_session_best_data_set=_ds(0, 88_450),
        personal_best_data_set=_ds(0, 87_920),
        rival_data_set=_ds(1, 87_610),
    )
    return pkt, pack_time_trial_packet(pkt)


def build_lap_positions_packet(
    rng: random.Random | None = None,
    *,
    packet_format: int = 2025,
    header: PacketHeader | None = None,
    num_laps: int = 5,
    lap_start: int = 0,
) -> tuple[PacketLapPositionsData, bytes]:
    _ = rng
    hdr = header or make_header(PacketId.LAP_POSITIONS, packet_format=packet_format)
    max_cars = max_cars_for_format(hdr.packet_format)
    rows: list[tuple[int, ...]] = []
    for lap in range(MAX_LAPS_IN_LAP_POSITIONS):
        if lap < num_laps:
            # Simulasi sedikit pertukaran posisi antar lap
            order = list(range(1, max_cars + 1))
            if lap >= 2 and max_cars >= 4:
                order[0], order[1] = order[1], order[0]
            if lap >= 3 and max_cars >= 4:
                order[2], order[3] = order[3], order[2]
            rows.append(tuple(order))
        else:
            rows.append(tuple(0 for _ in range(max_cars)))
    pkt = PacketLapPositionsData(
        header=hdr,
        num_laps=num_laps,
        lap_start=lap_start,
        position_for_vehicle_idx=tuple(rows),
    )
    return pkt, pack_lap_positions_packet(pkt)


def generate_header_stream(
    count: int = 60,
    *,
    packet_format: int = 2025,
    session_uid: int = 0x5174CAFE20250001,
    seed: int = 42,
    hz: float = 60.0,
    start_ts_ns: int = 1_700_000_000_000_000_000,
) -> list[RecordedPacket]:
    """Hasilkan daftar paket sintetis valid untuk ke-8 paket inti berurutan waktu."""
    rng = random.Random(seed)
    cycle_ids = (
        PacketId.MOTION,
        PacketId.CAR_TELEMETRY,
        PacketId.LAP_DATA,
        PacketId.CAR_STATUS,
        PacketId.SESSION,
        PacketId.CAR_DAMAGE,
        PacketId.PARTICIPANTS,
        PacketId.EVENT,
    )
    step_ns = int(1_000_000_000 / hz)
    out: list[RecordedPacket] = []

    for i in range(count):
        pid = cycle_ids[i % len(cycle_ids)]
        ts_ns = start_ts_ns + i * step_ns
        hdr = make_header(
            pid,
            packet_format=packet_format,
            session_uid=session_uid,
            session_time=i / hz,
            frame_identifier=i,
            overall_frame_identifier=i,
            player_car_index=0,
        )
        if pid == PacketId.MOTION:
            _, raw = build_motion_packet(rng, header=hdr)
        elif pid == PacketId.SESSION:
            _, raw = build_session_packet(rng, header=hdr)
        elif pid == PacketId.LAP_DATA:
            _, raw = build_lap_data_packet(rng, header=hdr)
        elif pid == PacketId.EVENT:
            code = ALL_EVENT_CODES[i % len(ALL_EVENT_CODES)]
            _, raw = build_event_packet(code, rng, header=hdr)
        elif pid == PacketId.PARTICIPANTS:
            _, raw = build_participants_packet(rng, header=hdr)
        elif pid == PacketId.CAR_TELEMETRY:
            _, raw = build_car_telemetry_packet(rng, header=hdr)
        elif pid == PacketId.CAR_STATUS:
            _, raw = build_car_status_packet(rng, header=hdr)
        elif pid == PacketId.CAR_DAMAGE:
            _, raw = build_car_damage_packet(rng, header=hdr)
        else:
            raw = make_header_valid_packet(pid, packet_format=packet_format, rng=rng)
        out.append(RecordedPacket(timestamp_ns=ts_ns, data=raw))
    return out
