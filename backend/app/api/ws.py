"""WebSocket /ws/live dan pembentuk payload snapshot ringkas (~20 Hz)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.parser.header import WHEEL_ORDER
from app.state.live_state import (
    ERS_DEPLOY_MODE_NAMES,
    FUEL_MIX_NAMES,
    LiveState,
    driver_tla,
    safety_car_name,
    session_type_name,
    team_color,
    track_name,
    visual_tyre_name,
    weather_name,
)

logger = logging.getLogger(__name__)
router = APIRouter()


def build_live_snapshot(
    state: LiveState,
    coach: Any | None = None,
    alerts: Any | None = None,
    voice_service: Any | None = None,
) -> dict[str, Any]:
    """Bangun payload JSON ringkas dari LiveState dan CoachEngine untuk WebSocket dan /api/live."""
    s = state.session
    p = state.player_car
    telem = p.telemetry
    status = p.status
    lap = p.lap
    dmg = p.damage

    wheels = {
        "order": list(WHEEL_ORDER),
        "surface_temp": list(telem.tyres_surface_temperature) if telem else [0, 0, 0, 0],
        "inner_temp": list(telem.tyres_inner_temperature) if telem else [0, 0, 0, 0],
        "pressure": [round(float(x), 2) for x in telem.tyres_pressure] if telem else [0.0, 0.0, 0.0, 0.0],
        "brake_temp": list(telem.brakes_temperature) if telem else [0, 0, 0, 0],
        "wear": [round(float(x), 1) for x in dmg.tyres_wear] if dmg else [0.0, 0.0, 0.0, 0.0],
        "tyre_damage": list(dmg.tyres_damage) if dmg else [0, 0, 0, 0],
        "brake_damage": list(dmg.brakes_damage) if dmg else [0, 0, 0, 0],
        "tyre_blisters": list(dmg.tyre_blisters) if dmg else [0, 0, 0, 0],
    }

    damage_payload = {
        "front_left_wing": dmg.front_left_wing_damage if dmg else 0,
        "front_right_wing": dmg.front_right_wing_damage if dmg else 0,
        "rear_wing": dmg.rear_wing_damage if dmg else 0,
        "floor": dmg.floor_damage if dmg else 0,
        "diffuser": dmg.diffuser_damage if dmg else 0,
        "sidepod": dmg.sidepod_damage if dmg else 0,
        "drs_fault": bool(dmg.drs_fault) if dmg else False,
        "ers_fault": bool(dmg.ers_fault) if dmg else False,
        "gearbox": dmg.gear_box_damage if dmg else 0,
        "engine": dmg.engine_damage if dmg else 0,
        "engine_mguh_wear": dmg.engine_mguh_wear if dmg else 0,
        "engine_es_wear": dmg.engine_es_wear if dmg else 0,
        "engine_ce_wear": dmg.engine_ce_wear if dmg else 0,
        "engine_ice_wear": dmg.engine_ice_wear if dmg else 0,
        "engine_mguk_wear": dmg.engine_mguk_wear if dmg else 0,
        "engine_tc_wear": dmg.engine_tc_wear if dmg else 0,
        "engine_blown": bool(dmg.engine_blown) if dmg else False,
        "engine_seized": bool(dmg.engine_seized) if dmg else False,
    }

    ers_energy = float(status.ers_store_energy) if status else 0.0
    ers_max = 4_000_000.0
    ers_pct = round(max(0.0, min(100.0, (ers_energy / ers_max) * 100.0)), 1) if status else 0.0

    setup = p.setup
    setup_payload = (
        {
            "front_wing": setup.front_wing,
            "rear_wing": setup.rear_wing,
            "next_front_wing": round(float(state.next_front_wing_value), 1),
            "on_throttle": setup.on_throttle,
            "off_throttle": setup.off_throttle,
            "front_camber": round(float(setup.front_camber), 2),
            "rear_camber": round(float(setup.rear_camber), 2),
            "front_toe": round(float(setup.front_toe), 2),
            "rear_toe": round(float(setup.rear_toe), 2),
            "front_suspension": setup.front_suspension,
            "rear_suspension": setup.rear_suspension,
            "front_anti_roll_bar": setup.front_anti_roll_bar,
            "rear_anti_roll_bar": setup.rear_anti_roll_bar,
            "front_suspension_height": setup.front_suspension_height,
            "rear_suspension_height": setup.rear_suspension_height,
            "brake_pressure": setup.brake_pressure,
            "brake_bias": setup.brake_bias,
            "engine_braking": setup.engine_braking,
            "tyre_pressure": [
                round(float(setup.rear_left_tyre_pressure), 2),
                round(float(setup.rear_right_tyre_pressure), 2),
                round(float(setup.front_left_tyre_pressure), 2),
                round(float(setup.front_right_tyre_pressure), 2),
            ],
            "ballast": setup.ballast,
            "fuel_load": round(float(setup.fuel_load), 2),
        }
        if setup is not None
        else None
    )

    mex = state.motion_ex
    motion_ex_payload = (
        {
            "suspension_position": [round(float(x), 2) for x in mex.suspension_position],
            "suspension_velocity": [round(float(x), 2) for x in mex.suspension_velocity],
            "wheel_speed": [round(float(x), 1) for x in mex.wheel_speed],
            "wheel_slip_ratio": [round(float(x), 3) for x in mex.wheel_slip_ratio],
            "wheel_slip_angle": [round(float(x), 3) for x in mex.wheel_slip_angle],
            "wheel_vert_force": [round(float(x), 0) for x in mex.wheel_vert_force],
            "front_aero_height": round(float(mex.front_aero_height), 4),
            "rear_aero_height": round(float(mex.rear_aero_height), 4),
            "front_roll_angle": round(float(mex.front_roll_angle), 4),
            "rear_roll_angle": round(float(mex.rear_roll_angle), 4),
            "front_wheels_angle": round(float(mex.front_wheels_angle), 3),
        }
        if mex is not None
        else None
    )

    tsets = p.tyre_sets
    tyre_sets_payload = (
        {
            "fitted_idx": tsets.fitted_idx,
            "sets": [
                {
                    "index": idx,
                    "actual_compound": ts.actual_tyre_compound,
                    "visual_compound": ts.visual_tyre_compound,
                    "compound_name": visual_tyre_name(ts.visual_tyre_compound),
                    "wear": ts.wear,
                    "available": bool(ts.available),
                    "life_span": ts.life_span,
                    "usable_life": ts.usable_life,
                    "lap_delta_ms": ts.lap_delta_time,
                    "fitted": bool(ts.fitted),
                }
                for idx, ts in enumerate(tsets.tyre_set_data)
                if ts.available or ts.fitted or ts.wear > 0
            ],
        }
        if tsets is not None
        else None
    )

    sh = p.session_history
    stints_payload = (
        [
            {
                "stint": idx + 1,
                "end_lap": st.end_lap,
                "actual_compound": st.tyre_actual_compound,
                "visual_compound": st.tyre_visual_compound,
                "compound_name": visual_tyre_name(st.tyre_visual_compound),
            }
            for idx, st in enumerate(sh.tyre_stints_history_data[: sh.num_tyre_stints])
        ]
        if sh is not None
        else []
    )

    player_payload = {
        "car_index": p.car_index,
        "driver_name": p.driver_name,
        "position": p.position,
        "lap_num": p.lap_num,
        "lap_distance": round(p.lap_distance, 1),
        "speed": telem.speed if telem else 0,
        "gear": telem.gear if telem else 0,
        "suggested_gear": state.suggested_gear,
        "rpm": telem.engine_rpm if telem else 0,
        "max_rpm": status.max_rpm if status else 13_000,
        "rev_lights_percent": telem.rev_lights_percent if telem else 0,
        "rev_lights_bit_value": telem.rev_lights_bit_value if telem else 0,
        "throttle": round(float(telem.throttle), 3) if telem else 0.0,
        "brake": round(float(telem.brake), 3) if telem else 0.0,
        "steer": round(float(telem.steer), 3) if telem else 0.0,
        "drs": bool(telem.drs) if telem else False,
        "drs_allowed": bool(status.drs_allowed) if status else False,
        "drs_activation_distance": status.drs_activation_distance if status else 0,
        "engine_temp": telem.engine_temperature if telem else 0,
        "current_lap_time_ms": lap.current_lap_time_in_ms if lap else 0,
        "last_lap_time_ms": lap.last_lap_time_in_ms if lap else 0,
        "best_lap_ms": state.best_lap_ms,
        "sector1_ms": p.sector1_ms,
        "sector2_ms": p.sector2_ms,
        "sector": lap.sector if lap else 0,
        "current_lap_invalid": bool(lap.current_lap_invalid) if lap else False,
        "live_delta_s": state.live_delta_s,
        "pit_status": lap.pit_status if lap else 0,
        "num_pit_stops": lap.num_pit_stops if lap else 0,
        "penalties_s": lap.penalties if lap else 0,
        "warnings": lap.total_warnings if lap else 0,
        "ers_store_energy": round(ers_energy, 0),
        "ers_max_energy": ers_max,
        "ers_pct": ers_pct,
        "ers_deploy_mode": status.ers_deploy_mode if status else 0,
        "ers_deploy_mode_name": ERS_DEPLOY_MODE_NAMES.get(
            status.ers_deploy_mode, "Unknown"
        )
        if status
        else "None",
        "ers_harvested_mguk": round(float(status.ers_harvested_this_lap_mguk), 0) if status else 0.0,
        "ers_harvested_mguh": round(float(status.ers_harvested_this_lap_mguh), 0) if status else 0.0,
        "ers_deployed": round(float(status.ers_deployed_this_lap), 0) if status else 0.0,
        "fuel_in_tank": round(float(status.fuel_in_tank), 2) if status else 0.0,
        "fuel_capacity": round(float(status.fuel_capacity), 1) if status else 110.0,
        "fuel_remaining_laps": round(float(status.fuel_remaining_laps), 2) if status else 0.0,
        "fuel_mix": status.fuel_mix if status else 1,
        "fuel_mix_name": FUEL_MIX_NAMES.get(status.fuel_mix, "Standard") if status else "Standard",
        "front_brake_bias": status.front_brake_bias if status else 56,
        "tyre_compound": status.visual_tyre_compound if status else 0,
        "tyre_compound_name": visual_tyre_name(status.visual_tyre_compound) if status else "-",
        "tyre_age_laps": status.tyres_age_laps if status else 0,
        "wheels": wheels,
        "damage": damage_payload,
        "setup": setup_payload,
        "motion_ex": motion_ex_payload,
        "tyre_sets": tyre_sets_payload,
        "stints": stints_payload,
    }

    cars_source = state.standings or state.active_cars
    leader_car = cars_source[0] if cars_source else None
    teammate_car = state.player_teammate()
    teammate_idx = teammate_car.car_index if teammate_car is not None else -1
    cars_payload = [
        {
            "car_index": c.car_index,
            "is_player": c.is_player,
            "is_teammate": c.car_index == teammate_idx,
            "driver_name": c.driver_name,
            "driver_short": driver_tla(c.driver_name, c.car_index),
            "team_id": c.team_id,
            "team_name": c.team_name,
            "team_color": team_color(c.team_id),
            "race_number": c.race_number,
            "position": c.position,
            "lap_num": c.lap_num,
            "lap_distance": round(c.lap_distance, 1),
            "gap_front_ms": (
                state.gap_between_ms(cars_source[idx - 1], c) or 0
                if idx > 0
                else 0
            ),
            "gap_leader_ms": (
                (state.gap_between_ms(leader_car, c) or c.gap_to_leader_ms)
                if (idx > 0 and leader_car is not None)
                else 0
            ),
            "last_lap_ms": c.lap.last_lap_time_in_ms if c.lap else 0,
            "current_lap_ms": c.lap.current_lap_time_in_ms if c.lap else 0,
            "tyre_compound": c.status.visual_tyre_compound if c.status else 0,
            "tyre_compound_name": visual_tyre_name(c.status.visual_tyre_compound) if c.status else "-",
            "tyre_age_laps": c.status.tyres_age_laps if c.status else 0,
            "pit_status": c.lap.pit_status if c.lap else 0,
            "num_pit_stops": c.lap.num_pit_stops if c.lap else 0,
            "penalties_s": c.lap.penalties if c.lap else 0,
            "warnings": c.lap.total_warnings if c.lap else 0,
            "drs": bool(c.telemetry.drs) if c.telemetry else False,
            "x": round(float(c.motion.world_position_x), 1) if c.motion else 0.0,
            "z": round(float(c.motion.world_position_z), 1) if c.motion else 0.0,
            "y": round(float(c.motion.world_position_y), 1) if c.motion else 0.0,
            "fia_flag": c.status.vehicle_fia_flags if c.status else -1,
            "driver_status": c.lap.driver_status if c.lap else 0,
            "result_status": c.lap.result_status if c.lap else 0,
            "pit_stop_ms": c.lap.pit_stop_timer_in_ms if c.lap else 0,
        }
        for idx, c in enumerate(cars_source)
    ]

    session_payload = {
        "session_uid": str(s.session_uid),
        "packet_format": s.packet_format,
        "session_time": round(float(s.session_time), 3),
        "track_id": s.track_id,
        "track_name": track_name(s.track_id),
        "session_type": s.session_type,
        "session_type_name": session_type_name(s.session_type),
        "formula": s.formula,
        "total_laps": s.total_laps,
        "track_length": s.track_length,
        "weather": s.weather,
        "weather_name": weather_name(s.weather),
        "track_temperature": s.track_temperature,
        "air_temperature": s.air_temperature,
        "session_time_left": s.session_time_left,
        "session_duration": s.session_duration,
        "pit_speed_limit": s.pit_speed_limit,
        "game_paused": bool(s.game_paused),
        "safety_car_status": s.safety_car_status,
        "safety_car_name": safety_car_name(s.safety_car_status),
        "num_safety_car_periods": s.num_safety_car_periods,
        "num_virtual_safety_car_periods": s.num_virtual_safety_car_periods,
        "num_red_flag_periods": s.num_red_flag_periods,
        "pit_stop_window_ideal_lap": s.pit_stop_window_ideal_lap,
        "pit_stop_window_latest_lap": s.pit_stop_window_latest_lap,
        "pit_stop_rejoin_position": s.pit_stop_rejoin_position,
        "sector2_lap_distance_start": round(float(s.sector2_lap_distance_start), 1),
        "sector3_lap_distance_start": round(float(s.sector3_lap_distance_start), 1),
        "forecast_accuracy": s.forecast_accuracy,
        "weather_forecast": [
            {
                "session_type": wf.session_type,
                "time_offset": wf.time_offset,
                "weather": wf.weather,
                "weather_name": weather_name(wf.weather),
                "track_temperature": wf.track_temperature,
                "track_temperature_change": wf.track_temperature_change,
                "air_temperature": wf.air_temperature,
                "air_temperature_change": wf.air_temperature_change,
                "rain_percentage": wf.rain_percentage,
            }
            for wf in s.weather_forecast
        ],
    }

    events_payload = [
        {
            "session_time": round(float(ev.session_time), 2),
            "frame_identifier": ev.frame_identifier,
            "code": ev.code,
            "summary": ev.summary,
            "details": ev.details,
        }
        for ev in list(state.events)[-40:][::-1]
    ]

    final_classification_payload = [
        {
            "car_index": c.car_index,
            "is_player": c.is_player,
            "driver_name": c.driver_name,
            "position": c.final_classification.position,
            "grid_position": c.final_classification.grid_position,
            "num_laps": c.final_classification.num_laps,
            "points": c.final_classification.points,
            "num_pit_stops": c.final_classification.num_pit_stops,
            "result_status": c.final_classification.result_status,
            "best_lap_time_ms": c.final_classification.best_lap_time_ms,
            "total_race_time": round(float(c.final_classification.total_race_time), 3),
            "penalties_time": c.final_classification.penalties_time,
            "stints": [
                {
                    "visual_compound": c.final_classification.tyre_stints_visual[i],
                    "compound_name": visual_tyre_name(c.final_classification.tyre_stints_visual[i]),
                    "end_lap": c.final_classification.tyre_stints_end_laps[i],
                }
                for i in range(min(c.final_classification.num_tyre_stints, 8))
            ],
        }
        for c in state.cars
        if c.final_classification is not None and c.final_classification.position > 0
    ]
    final_classification_payload.sort(key=lambda item: int(item["position"]))

    lp = state.lap_positions
    lap_positions_payload: dict[str, Any] | None = None
    if lp is not None and lp.num_laps > 0:
        n_laps = min(lp.num_laps, len(lp.position_for_vehicle_idx))
        series = []
        for c in state.cars:
            pos_list = [
                lp.position_for_vehicle_idx[row_i][c.car_index]
                for row_i in range(n_laps)
                if c.car_index < len(lp.position_for_vehicle_idx[row_i])
            ]
            if any(x > 0 for x in pos_list):
                series.append(
                    {
                        "car_index": c.car_index,
                        "driver_name": c.driver_name,
                        "is_player": c.is_player,
                        "positions": pos_list,
                    }
                )
        lap_positions_payload = {
            "num_laps": n_laps,
            "lap_start": lp.lap_start,
            "series": series,
        }

    tt = state.time_trial
    time_trial_payload = (
        {
            "player_session_best": {
                "lap_time_ms": tt.player_session_best_data_set.lap_time_ms,
                "s1_ms": tt.player_session_best_data_set.sector1_time_ms,
                "s2_ms": tt.player_session_best_data_set.sector2_time_ms,
                "s3_ms": tt.player_session_best_data_set.sector3_time_ms,
                "valid": bool(tt.player_session_best_data_set.valid),
            },
            "personal_best": {
                "lap_time_ms": tt.personal_best_data_set.lap_time_ms,
                "s1_ms": tt.personal_best_data_set.sector1_time_ms,
                "s2_ms": tt.personal_best_data_set.sector2_time_ms,
                "s3_ms": tt.personal_best_data_set.sector3_time_ms,
                "valid": bool(tt.personal_best_data_set.valid),
            },
            "rival": {
                "lap_time_ms": tt.rival_data_set.lap_time_ms,
                "s1_ms": tt.rival_data_set.sector1_time_ms,
                "s2_ms": tt.rival_data_set.sector2_time_ms,
                "s3_ms": tt.rival_data_set.sector3_time_ms,
                "valid": bool(tt.rival_data_set.valid),
            },
        }
        if tt is not None
        else None
    )

    lobby_payload = [
        {
            "name": lp_row.name,
            "ai_controlled": bool(lp_row.ai_controlled),
            "team_id": lp_row.team_id,
            "car_number": lp_row.car_number,
            "ready_status": lp_row.ready_status,
        }
        for lp_row in state.lobby_players
    ]

    return {
        "connected": state.packets_processed > 0,
        "packets_processed": state.packets_processed,
        "session": session_payload,
        "player": player_payload,
        "cars": cars_payload,
        "track_outline": [[round(x, 1), round(z, 1)] for x, z in state.track_outline[:200]],
        "events": events_payload,
        "final_classification": final_classification_payload,
        "lap_positions": lap_positions_payload,
        "time_trial": time_trial_payload,
        "lobby": lobby_payload,
        "coach": coach.snapshot() if coach is not None else None,
        "alerts": alerts.snapshot() if alerts is not None else None,
        "voice": voice_service.status_snapshot() if voice_service is not None else None,
    }


@router.websocket("/ws/live")
async def websocket_live(websocket: WebSocket) -> None:
    await websocket.accept()
    state: LiveState = websocket.app.state.live_state
    coach = getattr(websocket.app.state, "coach", None)
    alerts = getattr(websocket.app.state, "alerts", None)
    voice_service = getattr(websocket.app.state, "voice_service", None)
    ws_hz: float = float(getattr(websocket.app.state, "ws_hz", 20.0))
    interval = 1.0 / max(1.0, ws_hz)
    try:
        while True:
            await websocket.send_json(
                build_live_snapshot(
                    state,
                    coach=coach,
                    alerts=alerts,
                    voice_service=voice_service,
                )
            )
            await asyncio.sleep(interval)
    except (WebSocketDisconnect, asyncio.CancelledError):
        pass
    except Exception:
        logger.debug("WebSocket /ws/live ditutup dengan exception", exc_info=True)
    finally:
        with contextlib.suppress(Exception):
            await websocket.close()


__all__ = ["build_live_snapshot", "router"]
