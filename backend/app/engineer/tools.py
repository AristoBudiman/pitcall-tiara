"""11 fungsi telemetri Race Engineer untuk function calling Gemini Flash & mode mock."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from app.config import AlertsConfig
from app.parser.header import WHEEL_ORDER
from app.state.live_state import (
    ERS_DEPLOY_MODE_NAMES,
    FUEL_MIX_NAMES,
    LiveState,
    f1_laps_remaining,
    safety_car_name,
    session_type_name,
    track_name,
    visual_tyre_name,
    weather_name,
)

if TYPE_CHECKING:
    from app.coach.cues import CoachEngine
    from app.store.db import TelemetryStore


TOOL_SPECS: tuple[dict[str, Any], ...] = (
    {
        "name": "get_tyres",
        "description": "Ambil kondisi 4 ban (RL, RR, FL, FR): kompon, umur lap, keausan %, suhu permukaan/dalam, tekanan, dan suhu rem.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_fuel",
        "description": "Ambil sisa bahan bakar (kg), sisa lap fuel, fuel mix, serta sisa lap balapan.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_ers",
        "description": "Ambil level baterai ERS (%), energi tersimpan, mode deploy ERS, serta status DRS.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_damage",
        "description": "Ambil kerusakan sayap depan/belakang, floor, diffuser, sidepod, gearbox, mesin, dan fault DRS/ERS.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_gaps",
        "description": "Ambil posisi pemain, gap ke mobil depan, gap ke mobil belakang, gap ke leader, dan status range DRS.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_rival",
        "description": "Ambil data rival tertentu berdasarkan query ('ahead', 'behind', 'leader', nomor posisi seperti 'P2', atau nama pembalap).",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Target rival: 'ahead', 'behind', 'leader', posisi ('P3'), atau nama.",
                }
            },
            "required": [],
        },
    },
    {
        "name": "get_car",
        "description": "Ambil detail satu mobil (nama, posisi, kompon ban visual, umur ban lap, gap, status pit) berdasarkan nomor posisi (1..22) atau nama pembalap.",
        "parameters": {
            "type": "object",
            "properties": {
                "position": {
                    "type": "integer",
                    "description": "Nomor posisi balapan (mis. 1 untuk P1, 2 untuk P2).",
                },
                "name": {
                    "type": "string",
                    "description": "Nama/sebagian nama pembalap (mis. 'Piastri', 'Verstappen') atau 'ahead'/'behind'/'leader'.",
                },
            },
            "required": [],
        },
    },
    {
        "name": "get_standings",
        "description": "Ambil klasemen top N mobil aktif lengkap dengan posisi, nama pembalap, kompon ban visual, umur ban (lap), gap ke depan/leader, dan status pit.",
        "parameters": {
            "type": "object",
            "properties": {
                "top_n": {
                    "type": "integer",
                    "description": "Jumlah mobil teratas yang diambil (default 10, maksimal semua mobil aktif).",
                }
            },
            "required": [],
        },
    },
    {
        "name": "get_weather_forecast",
        "description": "Ambil cuaca saat ini, suhu trek/udara, dan prakiraan hujan mendatang beserta menit ke depan.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_pit_window",
        "description": "Ambil informasi jendela pit stop (ideal lap, latest lap, apakah ada pit wajib, apakah pit disarankan berdasarkan data wear/damage/cuaca/penalti).",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_penalties",
        "description": "Ambil total penalti detik, warning track limit, drive-through/stop-go yang belum dijalani, dan event penalti terakhir.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_lap_compare",
        "description": "Ambil perbandingan waktu lap saat ini/terakhir vs lap terbaik/acuan, live delta, dan tikungan terburuk.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_session_info",
        "description": "Ambil info sesi: sirkuit, jenis sesi, lap sekarang/total, status Safety Car/VSC, dan waktu tersisa.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_team",
        "description": "Ambil posisi, pembalap, ban, umur ban, dan gap semua mobil milik satu tim/konstruktor (mis. 'McLaren', 'Ferrari', 'Red Bull', 'Mercedes').",
        "parameters": {
            "type": "object",
            "properties": {
                "team_name": {
                    "type": "string",
                    "description": "Nama tim/konstruktor yang dicari (mis. 'McLaren', 'Ferrari', 'Red Bull'). Kosongkan untuk daftar semua tim.",
                }
            },
            "required": [],
        },
    },
    {
        "name": "compare_with_car",
        "description": "Bandingkan performa pemain vs mobil lain ('ahead', 'behind', 'leader', 'teammate', atau nama pembalap): selisih waktu lap, sektor S1/S2/S3, mini-sektor S1a..S3b, dan top speed.",
        "parameters": {
            "type": "object",
            "properties": {
                "target": {
                    "type": "string",
                    "description": "Mobil pembanding: 'ahead', 'leader', 'behind', 'teammate', posisi ('P2'), atau nama pembalap (mis. 'Norris').",
                }
            },
            "required": [],
        },
    },
    {
        "name": "get_tyre_sets",
        "description": "Ambil daftar set ban yang masih tersisa (kompon, jumlah set tersedia, keausan) jika dikirim game.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_setup",
        "description": "Ambil setup mobil pemain (sayap depan/belakang, tekanan ban, brake bias, differential) jika dikirim game.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_time_trial",
        "description": "Ambil data khusus Time Trial (delta ke personal best, rival ghost, validitas lap, dan lap ideal).",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
)


class EngineerToolbox:
    """Kumpulan 11 tool telemetri live & historis untuk Race Engineer."""

    def __init__(
        self,
        state: LiveState,
        *,
        store: TelemetryStore | None = None,
        coach: CoachEngine | None = None,
        alerts_config: AlertsConfig | None = None,
    ) -> None:
        self.state = state
        self.store = store
        self.coach = coach
        self.alerts_config = alerts_config or AlertsConfig()

    def _has_packets(self) -> bool:
        return self.state.packets_processed > 0

    def get_tyres(self) -> dict[str, Any]:
        p = self.state.player_car
        if not self._has_packets() or (p.telemetry is None and p.status is None and p.damage is None):
            return {"available": False, "reason": "Data ban belum diterima."}

        telem = p.telemetry
        status = p.status
        dmg = p.damage
        wear = [round(float(x), 1) for x in dmg.tyres_wear] if dmg else []
        surf = list(telem.tyres_surface_temperature) if telem else []
        inner = list(telem.tyres_inner_temperature) if telem else []
        press = [round(float(x), 1) for x in telem.tyres_pressure] if telem else []
        brakes = list(telem.brakes_temperature) if telem else []

        return {
            "available": True,
            "wheel_order": list(WHEEL_ORDER),
            "compound": visual_tyre_name(status.visual_tyre_compound) if status else "Unknown",
            "age_laps": status.tyres_age_laps if status else 0,
            "wear_pct": dict(zip(WHEEL_ORDER, wear)) if wear else {},
            "max_wear_pct": max(wear) if wear else 0.0,
            "surface_temp_c": dict(zip(WHEEL_ORDER, surf)) if surf else {},
            "max_surface_temp_c": max(surf) if surf else 0,
            "inner_temp_c": dict(zip(WHEEL_ORDER, inner)) if inner else {},
            "max_inner_temp_c": max(inner) if inner else 0,
            "pressure_psi": dict(zip(WHEEL_ORDER, press)) if press else {},
            "brake_temp_c": dict(zip(WHEEL_ORDER, brakes)) if brakes else {},
            "max_brake_temp_c": max(brakes) if brakes else 0,
        }

    def get_fuel(self) -> dict[str, Any]:
        p = self.state.player_car
        if not self._has_packets() or p.status is None:
            return {"available": False, "reason": "Data fuel belum diterima."}
        s = self.state.session
        fuel_sum = self.state.player_fuel_summary()
        return {
            "available": True,
            "fuel_in_tank_kg": fuel_sum["fuel_in_tank_kg"],
            "fuel_capacity_kg": fuel_sum["fuel_capacity_kg"],
            "fuel_remaining_laps": round(float(p.status.fuel_remaining_laps), 2),
            "estimated_tank_laps": fuel_sum["estimated_tank_laps"],
            "is_mfd_delta": fuel_sum["is_mfd_delta"],
            "fuel_mix": FUEL_MIX_NAMES.get(p.status.fuel_mix, "Standard"),
            "current_lap": p.lap_num,
            "total_laps": s.total_laps,
            "laps_remaining": fuel_sum["laps_remaining"],
            "margin_laps": fuel_sum["margin_laps"],
        }

    def get_ers(self) -> dict[str, Any]:
        p = self.state.player_car
        if not self._has_packets() or p.status is None:
            return {"available": False, "reason": "Data ERS belum diterima."}
        energy = float(p.status.ers_store_energy)
        pct = round(max(0.0, min(100.0, (energy / 4_000_000.0) * 100.0)), 1)
        return {
            "available": True,
            "ers_pct": pct,
            "ers_store_mj": round(energy / 1_000_000.0, 2),
            "deploy_mode": ERS_DEPLOY_MODE_NAMES.get(p.status.ers_deploy_mode, "Unknown"),
            "harvested_mguk_kj": round(float(p.status.ers_harvested_this_lap_mguk) / 1000.0, 1),
            "harvested_mguh_kj": round(float(p.status.ers_harvested_this_lap_mguh) / 1000.0, 1),
            "deployed_this_lap_kj": round(float(p.status.ers_deployed_this_lap) / 1000.0, 1),
            "drs_allowed": bool(p.status.drs_allowed),
            "drs_active": bool(p.telemetry.drs) if p.telemetry else False,
        }

    def get_damage(self) -> dict[str, Any]:
        p = self.state.player_car
        if not self._has_packets() or p.damage is None:
            return {"available": False, "reason": "Data kerusakan belum diterima."}
        d = p.damage
        aero_vals = (
            d.front_left_wing_damage,
            d.front_right_wing_damage,
            d.rear_wing_damage,
            d.floor_damage,
            d.diffuser_damage,
            d.sidepod_damage,
        )
        return {
            "available": True,
            "front_left_wing": d.front_left_wing_damage,
            "front_right_wing": d.front_right_wing_damage,
            "rear_wing": d.rear_wing_damage,
            "floor": d.floor_damage,
            "diffuser": d.diffuser_damage,
            "sidepod": d.sidepod_damage,
            "max_aero_damage_pct": max(aero_vals),
            "drs_fault": bool(d.drs_fault),
            "ers_fault": bool(d.ers_fault),
            "gearbox": d.gear_box_damage,
            "engine": d.engine_damage,
            "engine_blown": bool(d.engine_blown),
            "engine_seized": bool(d.engine_seized),
        }

    def get_gaps(self) -> dict[str, Any]:
        p = self.state.player_car
        if not self._has_packets() or p.lap is None:
            return {"available": False, "reason": "Data posisi dan gap belum diterima."}

        rg = self.state.player_race_gaps()
        ahead_car = rg["ahead_car"]
        behind_car = rg["behind_car"]
        gap_ahead_s = rg["gap_ahead_s"]
        gap_behind_s = rg["gap_behind_s"]
        drs_thr = self.alerts_config.drs_gap_s
        trends = self.state.player_gap_trends()
        return {
            "available": True,
            "player_name": p.driver_name,
            "player_team": p.team_name,
            "position": p.position,
            "lap_num": p.lap_num,
            "gap_ahead_s": gap_ahead_s,
            "car_ahead": ahead_car.driver_name if ahead_car else None,
            "gap_behind_s": gap_behind_s,
            "car_behind": behind_car.driver_name if behind_car else None,
            "gap_leader_s": rg["gap_leader_s"],
            "in_drs_range_ahead": bool(
                rg["drs_eligible_ahead"] and gap_ahead_s is not None and 0.0 < gap_ahead_s <= drs_thr
            ),
            "rival_in_drs_behind": bool(
                rg["drs_eligible_behind"] and gap_behind_s is not None and 0.0 < gap_behind_s <= drs_thr
            ),
            "prev_lap": trends["prev_lap"],
            "prev_lap_gap_ahead_s": trends["prev_lap_gap_ahead_s"],
            "prev_lap_gap_behind_s": trends["prev_lap_gap_behind_s"],
            "gap_ahead_delta_s_per_lap": trends["gap_ahead_delta_s_per_lap"],
            "gap_ahead_trend": trends["gap_ahead_trend"],
            "gap_behind_delta_s_per_lap": trends["gap_behind_delta_s_per_lap"],
            "gap_behind_trend": trends["gap_behind_trend"],
        }

    def get_rival(self, query: str = "ahead") -> dict[str, Any]:
        if not self._has_packets() or not self.state.standings:
            return {"available": False, "reason": "Data rival belum tersedia."}

        standings = self.state.standings
        p = self.state.player_car
        q = (query or "ahead").strip().lower()
        target = None

        player_idx_in_standings = next(
            (i for i, c in enumerate(standings) if c.car_index == p.car_index),
            None,
        )

        if q in ("ahead", "depan", "front"):
            if player_idx_in_standings == 0 or p.position == 1:
                return {
                    "available": False,
                    "player_is_leader": True,
                    "reason": "Kamu sedang P1 memimpin balapan, tidak ada mobil di depan.",
                }
            if player_idx_in_standings is not None and player_idx_in_standings > 0:
                target = standings[player_idx_in_standings - 1]
        elif q in ("behind", "belakang", "back"):
            if player_idx_in_standings is not None and player_idx_in_standings + 1 < len(standings):
                target = standings[player_idx_in_standings + 1]
        elif q in ("leader", "p1", "pemimpin"):
            target = standings[0]
        elif q in ("teammate", "rekan", "rekan setim", "partner"):
            target = self.state.player_teammate()
            if target is None:
                return {"available": False, "reason": "Data teammate tidak ditemukan di sesi ini."}
        else:
            pos_str = q.lstrip("p")
            if pos_str.isdigit():
                pos_num = int(pos_str)
                target = next((c for c in standings if c.position == pos_num), None)
            if target is None:
                target = next((c for c in standings if q in c.driver_name.lower()), None)

        if target is None:
            return {"available": False, "reason": f"Rival '{query}' tidak ditemukan."}

        leader = standings[0] if standings else None
        target_rank = next(
            (i for i, c in enumerate(standings) if c.car_index == target.car_index),
            None,
        )
        front_of_target = (
            standings[target_rank - 1]
            if (target_rank is not None and target_rank > 0)
            else None
        )
        signed_ms = self.state.signed_gap_ms(p, target)
        gap_to_player_s = round(signed_ms / 1000.0, 2) if signed_ms is not None else 0.0
        gap_front_ms = self.state.gap_between_ms(front_of_target, target) if front_of_target else 0
        gap_leader_ms = (
            self.state.gap_between_ms(leader, target)
            if (leader is not None and target.position > 1)
            else 0
        )
        return {
            "available": True,
            "driver_name": target.driver_name,
            "is_player": target.is_player,
            "team_id": target.team_id,
            "team_name": target.team_name,
            "position": target.position,
            "lap_num": target.lap_num,
            "gap_to_player_s": gap_to_player_s,
            "gap_to_front_s": round((gap_front_ms or 0) / 1000.0, 2),
            "gap_to_leader_s": round((gap_leader_ms or 0) / 1000.0, 2),
            "tyre_compound": visual_tyre_name(target.status.visual_tyre_compound) if target.status else "Unknown",
            "tyre_age_laps": target.status.tyres_age_laps if target.status else 0,
            "last_lap_ms": target.lap.last_lap_time_in_ms if target.lap else 0,
            "pit_status": target.lap.pit_status if target.lap else 0,
            "in_pit": bool(target.lap.pit_status != 0) if target.lap else False,
            "num_pit_stops": target.lap.num_pit_stops if target.lap else 0,
            "penalties_s": target.lap.penalties if target.lap else 0,
        }

    def get_car(
        self,
        *,
        position: int | None = None,
        name: str | None = None,
    ) -> dict[str, Any]:
        """Ambil detail satu mobil berdasarkan nomor posisi atau nama pembalap."""
        if not self._has_packets() or not self.state.standings:
            return {"available": False, "reason": "Data klasemen mobil belum tersedia."}

        if position is not None and int(position) > 0:
            return self.get_rival(f"P{int(position)}")
        if name and str(name).strip():
            return self.get_rival(str(name).strip())
        return self.get_rival("ahead")

    def get_standings(self, top_n: int = 24) -> dict[str, Any]:
        """Ambil daftar klasemen top N mobil aktif (nama, tim, posisi, ban visual, umur, gap ke leader & pemain, pit/DNF)."""
        if not self._has_packets() or not self.state.standings:
            return {"available": False, "reason": "Data klasemen belum tersedia."}

        standings = self.state.standings
        p = self.state.player_car
        teammate_car = self.state.player_teammate()
        limit = max(1, min(len(standings), int(top_n or len(standings))))
        cars_out: list[dict[str, Any]] = []
        leader = standings[0] if standings else None
        teammate_summary: dict[str, Any] | None = None
        for idx, c in enumerate(standings[:limit]):
            front = standings[idx - 1] if idx > 0 else None
            gap_front_ms = self.state.gap_between_ms(front, c) if front is not None else 0
            gap_ldr_ms = self.state.gap_between_ms(leader, c) if (leader is not None and idx > 0) else 0
            signed_player_ms = self.state.signed_gap_ms(p, c)
            gap_player_s = round(signed_player_ms / 1000.0, 2) if signed_player_ms is not None else 0.0
            pit_status = c.lap.pit_status if c.lap else 0
            res_status = c.lap.result_status if c.lap else 0
            grid_pos = int(c.lap.grid_position) if c.lap else 0
            pos_gained = (grid_pos - c.position) if (grid_pos > 0 and c.position > 0) else 0
            last_lap_ms = int(c.lap.last_lap_time_in_ms) if c.lap else 0
            pen_s = int(c.lap.penalties) if c.lap else 0
            warns = int(c.lap.total_warnings) if c.lap else 0
            is_tm = bool(teammate_car is not None and c.car_index == teammate_car.car_index)
            row = {
                "position": c.position,
                "grid_position": grid_pos,
                "positions_gained": pos_gained,
                "driver_name": c.driver_name,
                "is_player": c.is_player,
                "is_teammate": is_tm,
                "team_id": c.team_id,
                "team_name": c.team_name,
                "tyre_compound": visual_tyre_name(c.status.visual_tyre_compound) if c.status else "Unknown",
                "tyre_age_laps": c.status.tyres_age_laps if c.status else 0,
                "gap_to_front_s": round((gap_front_ms or 0) / 1000.0, 2) if idx > 0 else 0.0,
                "gap_to_leader_s": round((gap_ldr_ms or 0) / 1000.0, 2) if idx > 0 else 0.0,
                "gap_to_player_s": gap_player_s,
                "pit_status": pit_status,
                "in_pit": pit_status != 0,
                "num_pit_stops": c.lap.num_pit_stops if c.lap else 0,
                "result_status": res_status,
                "is_dnf": c.is_dnf,
                "last_lap_ms": last_lap_ms,
                "best_lap_ms": c.best_lap_ms,
                "top_speed_kph": c.top_speed_kph,
                "penalties_s": pen_s,
                "warnings": warns,
                "s1_ms": c.last_s1_ms or c.sector1_ms,
                "s2_ms": c.last_s2_ms or c.sector2_ms,
                "s3_ms": c.last_s3_ms,
            }
            cars_out.append(row)
            if is_tm:
                teammate_summary = dict(row)

        # Pengelompokan per tim/konstruktor & ringkasan lintas mobil (Item 36)
        teams_map: dict[str, list[dict[str, Any]]] = {}
        already_pitted: list[str] = []
        dnf_drivers: list[str] = []
        penalized_drivers: list[dict[str, Any]] = []
        biggest_mover: dict[str, Any] | None = None
        fastest_lap: dict[str, Any] | None = None

        for row in cars_out:
            tname = str(row["team_name"])
            if tname and tname != "Unknown Team":
                teams_map.setdefault(tname, []).append(row)
            if int(row["num_pit_stops"]) > 0 or bool(row["in_pit"]):
                already_pitted.append(f"{row['driver_name']}({row['num_pit_stops']}x)")
            if bool(row["is_dnf"]):
                dnf_drivers.append(str(row["driver_name"]))
            if int(row["penalties_s"]) > 0:
                penalized_drivers.append(
                    {"driver_name": row["driver_name"], "position": row["position"], "penalties_s": row["penalties_s"]}
                )
            if int(row["grid_position"]) > 0 and (
                biggest_mover is None or int(row["positions_gained"]) > int(biggest_mover["positions_gained"])
            ):
                biggest_mover = {
                    "driver_name": row["driver_name"],
                    "position": row["position"],
                    "grid_position": row["grid_position"],
                    "positions_gained": row["positions_gained"],
                }
            bl = int(row["best_lap_ms"] or row["last_lap_ms"] or 0)
            if bl > 0 and (fastest_lap is None or bl < int(fastest_lap["lap_time_ms"])):
                fastest_lap = {
                    "driver_name": row["driver_name"],
                    "position": row["position"],
                    "lap_time_ms": bl,
                }

        both_in_top10_teams = [
            tname
            for tname, members in teams_map.items()
            if len(members) >= 2 and all(int(m["position"]) <= 10 for m in members)
        ]

        return {
            "available": True,
            "total_active_cars": len(standings),
            "player_name": p.driver_name,
            "player_team": p.team_name,
            "player_position": p.position,
            "teammate": teammate_summary,
            "cars": cars_out,
            "teams": teams_map,
            "both_in_top10_teams": both_in_top10_teams,
            "already_pitted": already_pitted,
            "dnf_drivers": dnf_drivers,
            "penalized_drivers": penalized_drivers,
            "biggest_mover": biggest_mover,
            "fastest_lap": fastest_lap,
        }

    def get_weather_forecast(self) -> dict[str, Any]:
        if not self._has_packets():
            return {"available": False, "reason": "Data cuaca belum diterima."}
        s = self.state.session
        samples = [
            {
                "time_offset_min": wf.time_offset,
                "weather": weather_name(wf.weather),
                "weather_code": wf.weather,
                "rain_pct": wf.rain_percentage,
                "track_temp_c": wf.track_temperature,
                "air_temp_c": wf.air_temperature,
            }
            for wf in s.weather_forecast[:8]
        ]
        next_rain_min = next(
            (
                wf.time_offset
                for wf in s.weather_forecast
                if wf.time_offset > 0 and (wf.weather >= 3 or wf.rain_percentage >= 50)
            ),
            None,
        )
        return {
            "available": True,
            "current_weather": weather_name(s.weather),
            "current_weather_code": s.weather,
            "track_temp_c": s.track_temperature,
            "air_temp_c": s.air_temperature,
            "forecast_accuracy": s.forecast_accuracy,
            "next_rain_in_min": next_rain_min,
            "samples": samples,
        }

    def get_pit_window(self) -> dict[str, Any]:
        if not self._has_packets():
            return {"available": False, "reason": "Data pit window belum diterima."}
        s = self.state.session
        p = self.state.player_car
        cur_lap = p.lap_num
        ideal = int(s.pit_stop_window_ideal_lap or 0)
        latest = int(s.pit_stop_window_latest_lap or 0)
        num_pit_stops = p.lap.num_pit_stops if p.lap else 0
        mandatory_pit = bool(ideal > 0 and latest >= ideal)
        in_window = bool(mandatory_pit and ideal <= cur_lap <= latest)

        pit_reasons: list[str] = []
        if in_window and num_pit_stops == 0:
            pit_reasons.append("pit_window_open")
        if p.damage is not None:
            max_wear = max((float(x) for x in p.damage.tyres_wear), default=0.0)
            if max_wear >= float(self.alerts_config.tyre_wear_pct):
                pit_reasons.append("high_tyre_wear")
            max_wing_dmg = max(
                int(p.damage.front_left_wing_damage),
                int(p.damage.front_right_wing_damage),
                int(p.damage.rear_wing_damage),
            )
            if max_wing_dmg >= 30:
                pit_reasons.append("heavy_wing_damage")
        if p.lap is not None and (
            int(p.lap.num_unserved_drive_through_pens) > 0
            or int(p.lap.num_unserved_stop_go_pens) > 0
        ):
            pit_reasons.append("unserved_pit_penalty")
        if p.status is not None:
            vis = int(p.status.visual_tyre_compound)
            is_wet_tyre = vis in (7, 8)
            if s.weather >= 3 and not is_wet_tyre:
                pit_reasons.append("rain_on_slicks")
            elif s.weather <= 2 and is_wet_tyre and vis != 0:
                pit_reasons.append("dry_on_wets")

        return {
            "available": True,
            "ideal_lap": ideal,
            "latest_lap": latest,
            "mandatory_pit": mandatory_pit,
            "rejoin_position": s.pit_stop_rejoin_position,
            "pit_speed_limit_kph": s.pit_speed_limit,
            "current_lap": cur_lap,
            "total_laps": s.total_laps,
            "num_pit_stops": num_pit_stops,
            "in_window": in_window,
            "pit_recommended": bool(pit_reasons),
            "pit_reasons": pit_reasons,
        }

    def get_penalties(self) -> dict[str, Any]:
        p = self.state.player_car
        if not self._has_packets() or p.lap is None:
            return {"available": False, "reason": "Data penalti belum diterima."}
        recent_pen = [
            {"session_time": round(ev.session_time, 1), "summary": ev.summary}
            for ev in reversed(self.state.events)
            if ev.code == "PENA"
        ][:5]
        return {
            "available": True,
            "penalties_s": p.lap.penalties,
            "total_warnings": p.lap.total_warnings,
            "corner_cutting_warnings": p.lap.corner_cutting_warnings,
            "unserved_drive_through": p.lap.num_unserved_drive_through_pens,
            "unserved_stop_go": p.lap.num_unserved_stop_go_pens,
            "recent_penalty_events": recent_pen,
        }

    def get_lap_compare(self) -> dict[str, Any]:
        p = self.state.player_car
        if not self._has_packets() or p.lap is None:
            return {"available": False, "reason": "Data lap belum diterima."}

        best_ms = self.state.best_lap_ms
        ref_mode = None
        worst_corners: list[dict[str, Any]] = []
        if self.coach is not None:
            if self.coach.reference is not None:
                ref_mode = self.coach.reference.mode
                ref_ms = self.coach.reference.lap_time_ms
                best_ms = min(ref_ms, best_ms or ref_ms) if ref_mode == "best" else ref_ms
            worst_corners = [
                {
                    "corner": m.name,
                    "time_loss_s": round(m.time_loss_s, 3),
                    "brake_delta_m": m.brake_delta_m,
                    "throttle_delta_m": m.throttle_delta_m,
                }
                for m in self.coach.last_lap_summary[:3]
            ]
        elif self.store is not None and self.state.session.track_id >= 0:
            db_best = self.store.get_best_lap(
                track_id=self.state.session.track_id,
                team_id=p.team_id if p.team_id != 255 else None,
                formula=self.state.session.formula,
            )
            if db_best is not None:
                best_ms = int(db_best["lap_time_ms"])
                ref_mode = "best"

        return {
            "available": True,
            "current_lap_num": p.lap_num,
            "current_lap_ms": p.lap.current_lap_time_in_ms,
            "last_lap_ms": p.lap.last_lap_time_in_ms,
            "best_lap_ms": best_ms,
            "reference_mode": ref_mode,
            "live_delta_s": self.state.live_delta_s,
            "worst_corners": worst_corners,
        }

    def get_session_info(self) -> dict[str, Any]:
        if not self._has_packets():
            return {"available": False, "reason": "Belum ada paket sesi masuk."}
        s = self.state.session
        p = self.state.player_car
        laps_rem = f1_laps_remaining(p.lap_num, s.total_laps)
        return {
            "available": True,
            "session_uid": str(s.session_uid),
            "track_id": s.track_id,
            "track_name": track_name(s.track_id),
            "session_type": session_type_name(s.session_type),
            "current_lap": p.lap_num,
            "total_laps": s.total_laps,
            "laps_remaining": laps_rem,
            "is_last_lap": bool(s.total_laps > 0 and p.lap_num == s.total_laps),
            "safety_car_status": s.safety_car_status,
            "safety_car_name": safety_car_name(s.safety_car_status),
            "session_time_left_s": s.session_time_left,
            "num_active_cars": s.num_active_cars,
            "packets_processed": self.state.packets_processed,
        }

    def get_team(self, team_name: str = "") -> dict[str, Any]:
        """Ambil daftar mobil untuk satu tim/konstruktor atau ringkasan semua tim."""
        st = self.get_standings(top_n=24)
        if not st.get("available"):
            return {"available": False, "reason": "Data tim belum tersedia."}
        teams_map: dict[str, list[dict[str, Any]]] = st.get("teams") or {}
        q = (team_name or "").strip().lower()
        if not q:
            return {
                "available": True,
                "teams": {
                    t: [
                        {
                            "position": m["position"],
                            "driver_name": m["driver_name"],
                            "tyre_compound": m["tyre_compound"],
                            "tyre_age_laps": m["tyre_age_laps"],
                        }
                        for m in members
                    ]
                    for t, members in teams_map.items()
                },
                "both_in_top10_teams": st.get("both_in_top10_teams", []),
            }
        # Cocokkan nama tim (termasuk alias singkat: 'red bull', 'rb', 'aston', 'sauber')
        matched_key = next((t for t in teams_map if q == t.lower()), None)
        if matched_key is None:
            matched_key = next((t for t in teams_map if q in t.lower()), None)
        if matched_key is None:
            return {"available": False, "reason": f"Tim '{team_name}' tidak ditemukan di sesi ini."}
        members = teams_map[matched_key]
        return {
            "available": True,
            "team_name": matched_key,
            "cars": members,
            "both_in_top10": len(members) >= 2 and all(int(m["position"]) <= 10 for m in members),
        }

    def compare_with_car(self, target: str = "ahead") -> dict[str, Any]:
        """Bandingkan waktu lap, sektor S1/S2/S3, mini-sektor, dan top speed pemain vs mobil lain."""
        if not self._has_packets() or not self.state.standings:
            return {"available": False, "reason": "Data perbandingan mobil belum tersedia."}
        p = self.state.player_car
        riv = self.get_rival(target or "ahead")
        if not riv.get("available"):
            return riv
        target_name = str(riv.get("driver_name") or "")
        target_car = next(
            (c for c in self.state.standings if c.driver_name == target_name),
            None,
        )
        if target_car is None:
            return {"available": False, "reason": f"Mobil '{target}' tidak ditemukan."}

        p_last = int(p.lap.last_lap_time_in_ms) if p.lap else 0
        t_last = int(target_car.lap.last_lap_time_in_ms) if target_car.lap else 0
        p_s1 = p.last_s1_ms or p.sector1_ms
        p_s2 = p.last_s2_ms or p.sector2_ms
        p_s3 = p.last_s3_ms
        t_s1 = target_car.last_s1_ms or target_car.sector1_ms
        t_s2 = target_car.last_s2_ms or target_car.sector2_ms
        t_s3 = target_car.last_s3_ms

        sector_deltas_s: dict[str, float] = {}
        if p_s1 > 0 and t_s1 > 0:
            sector_deltas_s["S1"] = round((p_s1 - t_s1) / 1000.0, 3)
        if p_s2 > 0 and t_s2 > 0:
            sector_deltas_s["S2"] = round((p_s2 - t_s2) / 1000.0, 3)
        if p_s3 > 0 and t_s3 > 0:
            sector_deltas_s["S3"] = round((p_s3 - t_s3) / 1000.0, 3)

        # Mini-sektor terakhir (jika keduanya ada) atau mini-sektor berjalan
        p_ms = p.last_mini_sector_times_s if any(x > 0 for x in p.last_mini_sector_times_s) else p.mini_sector_times_s
        t_ms = (
            target_car.last_mini_sector_times_s
            if any(x > 0 for x in target_car.last_mini_sector_times_s)
            else target_car.mini_sector_times_s
        )
        from app.state.live_state import MINI_SECTOR_NAMES

        mini_deltas_s: dict[str, float] = {}
        for idx, name in enumerate(MINI_SECTOR_NAMES):
            if idx < len(p_ms) and idx < len(t_ms) and p_ms[idx] > 0 and t_ms[idx] > 0:
                mini_deltas_s[name] = round(p_ms[idx] - t_ms[idx], 3)

        worst_sector = (
            max(sector_deltas_s.items(), key=lambda kv: kv[1])[0]
            if sector_deltas_s
            else None
        )
        worst_mini = (
            max(mini_deltas_s.items(), key=lambda kv: kv[1])[0]
            if mini_deltas_s
            else None
        )

        return {
            "available": True,
            "player_name": p.driver_name,
            "target_name": target_car.driver_name,
            "target_position": target_car.position,
            "player_last_lap_ms": p_last,
            "target_last_lap_ms": t_last,
            "lap_delta_s": round((p_last - t_last) / 1000.0, 3) if (p_last > 0 and t_last > 0) else None,
            "sector_deltas_s": sector_deltas_s,
            "mini_sector_deltas_s": mini_deltas_s,
            "worst_sector": worst_sector,
            "worst_mini_sector": worst_mini,
            "player_top_speed_kph": p.top_speed_kph,
            "target_top_speed_kph": target_car.top_speed_kph,
            "top_speed_delta_kph": (
                p.top_speed_kph - target_car.top_speed_kph
                if (p.top_speed_kph > 0 and target_car.top_speed_kph > 0)
                else None
            ),
        }

    def get_tyre_sets(self) -> dict[str, Any]:
        """Ambil daftar set ban tersisa dari paket Tyre Sets (ID 12)."""
        p = self.state.player_car
        if not self._has_packets() or p.tyre_sets is None:
            return {"available": False, "reason": "Data set ban tersisa tidak dikirim game pada sesi ini."}
        avail_counts: dict[str, int] = {}
        sets_detail: list[dict[str, Any]] = []
        for idx, ts in enumerate(p.tyre_sets.tyre_set_data):
            if ts.available:
                comp = visual_tyre_name(ts.visual_tyre_compound)
                avail_counts[comp] = avail_counts.get(comp, 0) + 1
                sets_detail.append(
                    {
                        "index": idx,
                        "compound": comp,
                        "wear_pct": int(ts.wear),
                        "fitted": bool(ts.fitted),
                    }
                )
        return {
            "available": True,
            "fitted_idx": p.tyre_sets.fitted_idx,
            "available_by_compound": avail_counts,
            "sets": sets_detail,
        }

    def get_setup(self) -> dict[str, Any]:
        """Ambil setup mobil pemain dari paket Car Setups (ID 5)."""
        p = self.state.player_car
        if not self._has_packets() or p.setup is None:
            return {"available": False, "reason": "Data setup mobil tidak dikirim game pada sesi ini."}
        su = p.setup
        return {
            "available": True,
            "front_wing": int(su.front_wing),
            "rear_wing": int(su.rear_wing),
            "brake_pressure_pct": int(su.brake_pressure),
            "brake_bias_pct": int(su.brake_bias),
            "on_throttle_diff_pct": int(su.on_throttle),
            "off_throttle_diff_pct": int(su.off_throttle),
            "tyre_pressure_psi": {
                "FL": round(float(su.front_left_tyre_pressure), 1),
                "FR": round(float(su.front_right_tyre_pressure), 1),
                "RL": round(float(su.rear_left_tyre_pressure), 1),
                "RR": round(float(su.rear_right_tyre_pressure), 1),
            },
        }

    def get_time_trial(self) -> dict[str, Any]:
        """Ambil data Time Trial (ID 14) + validitas lap + lap ideal."""
        s = self.state.session
        p = self.state.player_car
        is_tt = s.session_type == 18 or self.state.time_trial is not None
        if not self._has_packets() or not is_tt:
            return {
                "available": False,
                "reason": "Sesi ini bukan Time Trial, data ghost dan personal best Time Trial tidak tersedia.",
            }
        tt = self.state.time_trial
        pb = tt.player_session_best_data_set if tt is not None else None
        rival = tt.rival_data_set if tt is not None else None
        ideal_ms = (
            self.coach.reference.lap_time_ms
            if (self.coach is not None and self.coach.reference is not None and self.coach.reference.mode == "ideal")
            else None
        )
        return {
            "available": True,
            "current_lap_valid": bool(p.lap is not None and p.lap.current_lap_invalid == 0),
            "live_delta_s": self.state.live_delta_s,
            "pb_lap_ms": pb.lap_time_in_ms if pb is not None else self.state.best_lap_ms,
            "rival_lap_ms": rival.lap_time_in_ms if rival is not None else None,
            "ideal_lap_ms": ideal_ms,
        }

    def call_tool(self, name: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
        """Eksekusi tool telemetri berdasarkan nama dan argumen."""
        handlers: dict[str, Any] = {
            "get_tyres": lambda _a: self.get_tyres(),
            "get_fuel": lambda _a: self.get_fuel(),
            "get_ers": lambda _a: self.get_ers(),
            "get_damage": lambda _a: self.get_damage(),
            "get_gaps": lambda _a: self.get_gaps(),
            "get_rival": lambda a: self.get_rival(str(a.get("query", "ahead"))),
            "get_car": lambda a: self.get_car(
                position=int(a["position"]) if a.get("position") is not None else None,
                name=str(a["name"]) if a.get("name") is not None else None,
            ),
            "get_standings": lambda a: self.get_standings(
                top_n=int(a.get("top_n", 10)) if a.get("top_n") is not None else 10
            ),
            "get_weather_forecast": lambda _a: self.get_weather_forecast(),
            "get_pit_window": lambda _a: self.get_pit_window(),
            "get_penalties": lambda _a: self.get_penalties(),
            "get_lap_compare": lambda _a: self.get_lap_compare(),
            "get_session_info": lambda _a: self.get_session_info(),
            "get_team": lambda a: self.get_team(str(a.get("team_name", ""))),
            "compare_with_car": lambda a: self.compare_with_car(str(a.get("target", "ahead"))),
            "get_tyre_sets": lambda _a: self.get_tyre_sets(),
            "get_setup": lambda _a: self.get_setup(),
            "get_time_trial": lambda _a: self.get_time_trial(),
        }
        fn = handlers.get(name)
        if fn is None:
            return {"available": False, "reason": f"Tool tidak dikenal: {name}"}
        return fn(args or {})


__all__ = ["EngineerToolbox", "TOOL_SPECS"]
