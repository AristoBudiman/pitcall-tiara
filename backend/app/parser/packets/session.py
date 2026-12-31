"""Parser dan packer Packet 1 — Session Data (format 2025: 753 byte, 2026: 926 byte)."""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

from app.parser.header import HEADER_SIZE, PacketHeader, PacketId, pack_header, parse_header

MAX_MARSHAL_ZONES: int = 21
MAX_WEATHER_FORECAST_SAMPLES: int = 64
MAX_SESSIONS_IN_WEEKEND: int = 12
MAX_ACTIVE_AERO_ZONES_2026: int = 8
MAX_DRS_ZONES_2026: int = 4

MARSHAL_ZONE_STRUCT = struct.Struct("<fb")
MARSHAL_ZONE_SIZE: int = 5

WEATHER_FORECAST_STRUCT = struct.Struct("<BBBbbbbB")
WEATHER_FORECAST_SIZE: int = 8

ACTIVE_AERO_ZONE_STRUCT = struct.Struct("<ff")
ACTIVE_AERO_ZONE_SIZE: int = 8

DRS_ZONE_STRUCT = struct.Struct("<ff")
DRS_ZONE_SIZE: int = 8

SESSION_PREFIX_STRUCT = struct.Struct("<BbbBHBBbHHBBBBBB")
SESSION_MID_STRUCT = struct.Struct("<BBB")
SESSION_SUFFIX_2025_STRUCT = struct.Struct("<BBIII14BIB32B12Bff")
SESSION_EXTRA_2026_TAIL_STRUCT = struct.Struct("<fBBBBB")

PACKET_SESSION_SIZE_2025: int = 753
PACKET_SESSION_SIZE_2026: int = 926


@dataclass(slots=True, frozen=True)
class MarshalZone:
    zone_start: float
    zone_flag: int


@dataclass(slots=True, frozen=True)
class WeatherForecastSample:
    session_type: int
    time_offset: int
    weather: int
    track_temperature: int
    track_temperature_change: int
    air_temperature: int
    air_temperature_change: int
    rain_percentage: int


@dataclass(slots=True, frozen=True)
class ActiveAeroZone:
    zone_start: float
    zone_end: float


@dataclass(slots=True, frozen=True)
class DRSZone:
    zone_start: float
    zone_end: float


@dataclass(slots=True, frozen=True)
class PacketSessionData:
    header: PacketHeader
    weather: int
    track_temperature: int
    air_temperature: int
    total_laps: int
    track_length: int
    session_type: int
    track_id: int
    formula: int
    session_time_left: int
    session_duration: int
    pit_speed_limit: int
    game_paused: int
    is_spectating: int
    spectator_car_index: int
    sli_pro_native_support: int
    num_marshal_zones: int
    marshal_zones: tuple[MarshalZone, ...]
    safety_car_status: int
    network_game: int
    num_weather_forecast_samples: int
    weather_forecast_samples: tuple[WeatherForecastSample, ...]
    forecast_accuracy: int
    ai_difficulty: int
    season_link_identifier: int
    weekend_link_identifier: int
    session_link_identifier: int
    pit_stop_window_ideal_lap: int
    pit_stop_window_latest_lap: int
    pit_stop_rejoin_position: int
    steering_assist: int
    braking_assist: int
    gearbox_assist: int
    pit_assist: int
    pit_release_assist: int
    ers_assist: int
    drs_assist: int
    dynamic_racing_line: int
    dynamic_racing_line_type: int
    game_mode: int
    rule_set: int
    time_of_day: int
    session_length: int
    speed_units_lead_player: int
    temperature_units_lead_player: int
    speed_units_secondary_player: int
    temperature_units_secondary_player: int
    num_safety_car_periods: int
    num_virtual_safety_car_periods: int
    num_red_flag_periods: int
    equal_car_performance: int
    recovery_mode: int
    flashback_limit: int
    surface_type: int
    low_fuel_mode: int
    race_starts: int
    tyre_temperature: int
    pit_lane_tyre_sim: int
    car_damage: int
    car_damage_rate: int
    collisions: int
    collisions_off_for_first_lap_only: int
    mp_unsafe_pit_release: int
    mp_off_for_griefing: int
    corner_cutting_stringency: int
    parc_ferme_rules: int
    pit_stop_experience: int
    safety_car: int
    safety_car_experience: int
    formation_lap: int
    formation_lap_experience: int
    red_flags: int
    affects_licence_level_solo: int
    affects_licence_level_mp: int
    num_sessions_in_weekend: int
    weekend_structure: tuple[int, ...]
    sector2_lap_distance_start: float
    sector3_lap_distance_start: float
    # Field tambahan khusus format 2026 Season Pack
    active_aero_track_status: int = 0
    num_active_aero_zones_full: int = 0
    active_aero_zones_full: tuple[ActiveAeroZone, ...] = field(default_factory=tuple)
    num_active_aero_zones_partial: int = 0
    active_aero_zones_partial: tuple[ActiveAeroZone, ...] = field(default_factory=tuple)
    num_drs_zones: int = 0
    drs_zones: tuple[DRSZone, ...] = field(default_factory=tuple)
    start_reaction_time: float = 0.0
    anti_lock_brakes_assist: int = 0
    traction_control_assist: int = 0
    dynamic_racing_line_hi_vis: int = 0
    dynamic_racing_line_colour_blind: int = 0
    recurring_rewind_prompt: int = 0


def calc_session_packet_size(packet_format: int) -> int:
    base = (
        HEADER_SIZE
        + SESSION_PREFIX_STRUCT.size
        + MAX_MARSHAL_ZONES * MARSHAL_ZONE_STRUCT.size
        + SESSION_MID_STRUCT.size
        + MAX_WEATHER_FORECAST_SAMPLES * WEATHER_FORECAST_STRUCT.size
        + SESSION_SUFFIX_2025_STRUCT.size
    )
    if packet_format == 2025:
        return base
    if packet_format == 2026:
        extra = (
            1
            + 1
            + MAX_ACTIVE_AERO_ZONES_2026 * ACTIVE_AERO_ZONE_STRUCT.size
            + 1
            + MAX_ACTIVE_AERO_ZONES_2026 * ACTIVE_AERO_ZONE_STRUCT.size
            + 1
            + MAX_DRS_ZONES_2026 * DRS_ZONE_STRUCT.size
            + SESSION_EXTRA_2026_TAIL_STRUCT.size
        )
        return base + extra
    raise ValueError(f"Format tidak didukung: {packet_format}")


def parse_session_packet(data: bytes | memoryview) -> PacketSessionData:
    """Urai PacketSessionData (ID 1) untuk format 2025 atau 2026."""
    header = parse_header(data)
    if header.packet_id != PacketId.SESSION:
        raise ValueError(f"Bukan paket Session: packet_id={header.packet_id}")

    expected = (
        PACKET_SESSION_SIZE_2025 if header.packet_format == 2025 else PACKET_SESSION_SIZE_2026
    )
    if header.packet_format not in (2025, 2026):
        raise ValueError(f"Format tidak didukung untuk Session: {header.packet_format}")
    if len(data) < expected:
        raise ValueError(f"Ukuran PacketSessionData tidak valid: {len(data)} < {expected}")

    offset = HEADER_SIZE
    prefix = SESSION_PREFIX_STRUCT.unpack_from(data, offset)
    offset += SESSION_PREFIX_STRUCT.size

    marshal_zones = tuple(
        MarshalZone(*MARSHAL_ZONE_STRUCT.unpack_from(data, offset + i * MARSHAL_ZONE_SIZE))
        for i in range(MAX_MARSHAL_ZONES)
    )
    offset += MAX_MARSHAL_ZONES * MARSHAL_ZONE_SIZE

    mid = SESSION_MID_STRUCT.unpack_from(data, offset)
    offset += SESSION_MID_STRUCT.size

    forecasts = tuple(
        WeatherForecastSample(
            *WEATHER_FORECAST_STRUCT.unpack_from(data, offset + i * WEATHER_FORECAST_SIZE)
        )
        for i in range(MAX_WEATHER_FORECAST_SAMPLES)
    )
    offset += MAX_WEATHER_FORECAST_SAMPLES * WEATHER_FORECAST_SIZE

    suf = SESSION_SUFFIX_2025_STRUCT.unpack_from(data, offset)
    offset += SESSION_SUFFIX_2025_STRUCT.size

    # suf memiliki:
    # [0..1] forecast_accuracy, ai_difficulty
    # [2..4] season_link, weekend_link, session_link
    # [5..18] 14 byte (pitStopWindowIdeal..ruleSet)
    # [19] time_of_day
    # [20] session_length
    # [21..52] 32 byte (speedUnitsLeadPlayer..numSessionsInWeekend)
    # [53..64] weekend_structure (12 byte)
    # [65..66] sector2_start, sector3_start
    weekend_structure = tuple(int(x) for x in suf[53:65])
    sec2_start = float(suf[65])
    sec3_start = float(suf[66])

    extra_kwargs: dict[str, object] = {}
    if header.packet_format == 2026:
        active_aero_track_status = data[offset]
        num_aero_full = data[offset + 1]
        offset += 2
        aero_full = tuple(
            ActiveAeroZone(
                *ACTIVE_AERO_ZONE_STRUCT.unpack_from(data, offset + i * ACTIVE_AERO_ZONE_SIZE)
            )
            for i in range(MAX_ACTIVE_AERO_ZONES_2026)
        )
        offset += MAX_ACTIVE_AERO_ZONES_2026 * ACTIVE_AERO_ZONE_SIZE

        num_aero_partial = data[offset]
        offset += 1
        aero_partial = tuple(
            ActiveAeroZone(
                *ACTIVE_AERO_ZONE_STRUCT.unpack_from(data, offset + i * ACTIVE_AERO_ZONE_SIZE)
            )
            for i in range(MAX_ACTIVE_AERO_ZONES_2026)
        )
        offset += MAX_ACTIVE_AERO_ZONES_2026 * ACTIVE_AERO_ZONE_SIZE

        num_drs = data[offset]
        offset += 1
        drs_zones = tuple(
            DRSZone(*DRS_ZONE_STRUCT.unpack_from(data, offset + i * DRS_ZONE_SIZE))
            for i in range(MAX_DRS_ZONES_2026)
        )
        offset += MAX_DRS_ZONES_2026 * DRS_ZONE_SIZE

        tail = SESSION_EXTRA_2026_TAIL_STRUCT.unpack_from(data, offset)
        extra_kwargs = {
            "active_aero_track_status": int(active_aero_track_status),
            "num_active_aero_zones_full": int(num_aero_full),
            "active_aero_zones_full": aero_full,
            "num_active_aero_zones_partial": int(num_aero_partial),
            "active_aero_zones_partial": aero_partial,
            "num_drs_zones": int(num_drs),
            "drs_zones": drs_zones,
            "start_reaction_time": float(tail[0]),
            "anti_lock_brakes_assist": int(tail[1]),
            "traction_control_assist": int(tail[2]),
            "dynamic_racing_line_hi_vis": int(tail[3]),
            "dynamic_racing_line_colour_blind": int(tail[4]),
            "recurring_rewind_prompt": int(tail[5]),
        }

    return PacketSessionData(
        header=header,
        weather=prefix[0],
        track_temperature=prefix[1],
        air_temperature=prefix[2],
        total_laps=prefix[3],
        track_length=prefix[4],
        session_type=prefix[5],
        track_id=prefix[6],
        formula=prefix[7],
        session_time_left=prefix[8],
        session_duration=prefix[9],
        pit_speed_limit=prefix[10],
        game_paused=prefix[11],
        is_spectating=prefix[12],
        spectator_car_index=prefix[13],
        sli_pro_native_support=prefix[14],
        num_marshal_zones=prefix[15],
        marshal_zones=marshal_zones,
        safety_car_status=mid[0],
        network_game=mid[1],
        num_weather_forecast_samples=mid[2],
        weather_forecast_samples=forecasts,
        forecast_accuracy=suf[0],
        ai_difficulty=suf[1],
        season_link_identifier=suf[2],
        weekend_link_identifier=suf[3],
        session_link_identifier=suf[4],
        pit_stop_window_ideal_lap=suf[5],
        pit_stop_window_latest_lap=suf[6],
        pit_stop_rejoin_position=suf[7],
        steering_assist=suf[8],
        braking_assist=suf[9],
        gearbox_assist=suf[10],
        pit_assist=suf[11],
        pit_release_assist=suf[12],
        ers_assist=suf[13],
        drs_assist=suf[14],
        dynamic_racing_line=suf[15],
        dynamic_racing_line_type=suf[16],
        game_mode=suf[17],
        rule_set=suf[18],
        time_of_day=suf[19],
        session_length=suf[20],
        speed_units_lead_player=suf[21],
        temperature_units_lead_player=suf[22],
        speed_units_secondary_player=suf[23],
        temperature_units_secondary_player=suf[24],
        num_safety_car_periods=suf[25],
        num_virtual_safety_car_periods=suf[26],
        num_red_flag_periods=suf[27],
        equal_car_performance=suf[28],
        recovery_mode=suf[29],
        flashback_limit=suf[30],
        surface_type=suf[31],
        low_fuel_mode=suf[32],
        race_starts=suf[33],
        tyre_temperature=suf[34],
        pit_lane_tyre_sim=suf[35],
        car_damage=suf[36],
        car_damage_rate=suf[37],
        collisions=suf[38],
        collisions_off_for_first_lap_only=suf[39],
        mp_unsafe_pit_release=suf[40],
        mp_off_for_griefing=suf[41],
        corner_cutting_stringency=suf[42],
        parc_ferme_rules=suf[43],
        pit_stop_experience=suf[44],
        safety_car=suf[45],
        safety_car_experience=suf[46],
        formation_lap=suf[47],
        formation_lap_experience=suf[48],
        red_flags=suf[49],
        affects_licence_level_solo=suf[50],
        affects_licence_level_mp=suf[51],
        num_sessions_in_weekend=suf[52],
        weekend_structure=weekend_structure,
        sector2_lap_distance_start=sec2_start,
        sector3_lap_distance_start=sec3_start,
        **extra_kwargs,  # type: ignore[arg-type]
    )


def pack_session_packet(p: PacketSessionData) -> bytes:
    """Kemas PacketSessionData menjadi bytes little-endian sesuai packet_format."""
    fmt = p.header.packet_format
    if fmt not in (2025, 2026):
        raise ValueError(f"Format tidak didukung: {fmt}")
    if len(p.marshal_zones) != MAX_MARSHAL_ZONES:
        raise ValueError(f"marshal_zones harus {MAX_MARSHAL_ZONES} elemen")
    if len(p.weather_forecast_samples) != MAX_WEATHER_FORECAST_SAMPLES:
        raise ValueError(f"weather_forecast_samples harus {MAX_WEATHER_FORECAST_SAMPLES} elemen")
    if len(p.weekend_structure) != MAX_SESSIONS_IN_WEEKEND:
        raise ValueError(f"weekend_structure harus {MAX_SESSIONS_IN_WEEKEND} elemen")

    parts: list[bytes] = [
        pack_header(p.header),
        SESSION_PREFIX_STRUCT.pack(
            p.weather,
            p.track_temperature,
            p.air_temperature,
            p.total_laps,
            p.track_length,
            p.session_type,
            p.track_id,
            p.formula,
            p.session_time_left,
            p.session_duration,
            p.pit_speed_limit,
            p.game_paused,
            p.is_spectating,
            p.spectator_car_index,
            p.sli_pro_native_support,
            p.num_marshal_zones,
        ),
    ]
    for mz in p.marshal_zones:
        parts.append(MARSHAL_ZONE_STRUCT.pack(mz.zone_start, mz.zone_flag))

    parts.append(
        SESSION_MID_STRUCT.pack(
            p.safety_car_status,
            p.network_game,
            p.num_weather_forecast_samples,
        )
    )
    for wf in p.weather_forecast_samples:
        parts.append(
            WEATHER_FORECAST_STRUCT.pack(
                wf.session_type,
                wf.time_offset,
                wf.weather,
                wf.track_temperature,
                wf.track_temperature_change,
                wf.air_temperature,
                wf.air_temperature_change,
                wf.rain_percentage,
            )
        )

    parts.append(
        SESSION_SUFFIX_2025_STRUCT.pack(
            p.forecast_accuracy,
            p.ai_difficulty,
            p.season_link_identifier,
            p.weekend_link_identifier,
            p.session_link_identifier,
            p.pit_stop_window_ideal_lap,
            p.pit_stop_window_latest_lap,
            p.pit_stop_rejoin_position,
            p.steering_assist,
            p.braking_assist,
            p.gearbox_assist,
            p.pit_assist,
            p.pit_release_assist,
            p.ers_assist,
            p.drs_assist,
            p.dynamic_racing_line,
            p.dynamic_racing_line_type,
            p.game_mode,
            p.rule_set,
            p.time_of_day,
            p.session_length,
            p.speed_units_lead_player,
            p.temperature_units_lead_player,
            p.speed_units_secondary_player,
            p.temperature_units_secondary_player,
            p.num_safety_car_periods,
            p.num_virtual_safety_car_periods,
            p.num_red_flag_periods,
            p.equal_car_performance,
            p.recovery_mode,
            p.flashback_limit,
            p.surface_type,
            p.low_fuel_mode,
            p.race_starts,
            p.tyre_temperature,
            p.pit_lane_tyre_sim,
            p.car_damage,
            p.car_damage_rate,
            p.collisions,
            p.collisions_off_for_first_lap_only,
            p.mp_unsafe_pit_release,
            p.mp_off_for_griefing,
            p.corner_cutting_stringency,
            p.parc_ferme_rules,
            p.pit_stop_experience,
            p.safety_car,
            p.safety_car_experience,
            p.formation_lap,
            p.formation_lap_experience,
            p.red_flags,
            p.affects_licence_level_solo,
            p.affects_licence_level_mp,
            p.num_sessions_in_weekend,
            *p.weekend_structure,
            p.sector2_lap_distance_start,
            p.sector3_lap_distance_start,
        )
    )

    if fmt == 2026:
        aero_full = list(p.active_aero_zones_full) + [ActiveAeroZone(0.0, 0.0)] * (
            MAX_ACTIVE_AERO_ZONES_2026 - len(p.active_aero_zones_full)
        )
        aero_partial = list(p.active_aero_zones_partial) + [ActiveAeroZone(0.0, 0.0)] * (
            MAX_ACTIVE_AERO_ZONES_2026 - len(p.active_aero_zones_partial)
        )
        drs = list(p.drs_zones) + [DRSZone(0.0, 0.0)] * (MAX_DRS_ZONES_2026 - len(p.drs_zones))

        parts.append(bytes([p.active_aero_track_status, p.num_active_aero_zones_full]))
        for az in aero_full[:MAX_ACTIVE_AERO_ZONES_2026]:
            parts.append(ACTIVE_AERO_ZONE_STRUCT.pack(az.zone_start, az.zone_end))
        parts.append(bytes([p.num_active_aero_zones_partial]))
        for az in aero_partial[:MAX_ACTIVE_AERO_ZONES_2026]:
            parts.append(ACTIVE_AERO_ZONE_STRUCT.pack(az.zone_start, az.zone_end))
        parts.append(bytes([p.num_drs_zones]))
        for dz in drs[:MAX_DRS_ZONES_2026]:
            parts.append(DRS_ZONE_STRUCT.pack(dz.zone_start, dz.zone_end))
        parts.append(
            SESSION_EXTRA_2026_TAIL_STRUCT.pack(
                p.start_reaction_time,
                p.anti_lock_brakes_assist,
                p.traction_control_assist,
                p.dynamic_racing_line_hi_vis,
                p.dynamic_racing_line_colour_blind,
                p.recurring_rewind_prompt,
            )
        )

    return b"".join(parts)
