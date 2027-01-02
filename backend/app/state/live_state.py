"""Live state engine untuk menyatukan 8 paket UDP inti menjadi satu snapshot sesi & 22/24 mobil."""

from __future__ import annotations

import time
from collections import deque
from dataclasses import asdict, dataclass, field, is_dataclass
from typing import Any

from app.parser.dispatcher import ParsedPacket, UnparsedPacket
from app.parser.header import (
    MAX_CARS_2025,
    WHEEL_FL,
    WHEEL_FR,
    WHEEL_ORDER,
    WHEEL_RL,
    WHEEL_RR,
    max_cars_for_format,
)
from app.parser.packets import (
    CarDamageData,
    CarMotionData,
    CarSetupData,
    CarStatusData,
    CarTelemetryData,
    CollisionDetails,
    DRSDisabledDetails,
    FastestLapDetails,
    FinalClassificationData,
    FlashbackDetails,
    LapData,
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
    TeamMateInPitsDetails,
    WeatherForecastSample,
)

WEATHER_NAMES: dict[int, str] = {
    0: "Clear",
    1: "Light Cloud",
    2: "Overcast",
    3: "Light Rain",
    4: "Heavy Rain",
    5: "Storm",
}

SAFETY_CAR_NAMES: dict[int, str] = {
    0: "None",
    1: "Full SC",
    2: "VSC",
    3: "Formation Lap",
}

VISUAL_TYRE_NAMES: dict[int, str] = {
    7: "Inters",
    8: "Wet",
    9: "Dry",
    10: "Wet",
    11: "Super Soft",
    12: "Soft",
    13: "Medium",
    14: "Hard",
    15: "Wet",
    16: "Soft",
    17: "Medium",
    18: "Hard",
    19: "Super Soft",
    20: "Soft",
    21: "Medium",
    22: "Hard",
}

SESSION_TYPE_NAMES: dict[int, str] = {
    0: "Unknown",
    1: "Practice 1",
    2: "Practice 2",
    3: "Practice 3",
    4: "Short Practice",
    5: "Q1",
    6: "Q2",
    7: "Q3",
    8: "Short Quali",
    9: "One-Shot Quali",
    10: "Sprint Shootout 1",
    11: "Sprint Shootout 2",
    12: "Sprint Shootout 3",
    13: "Short Sprint Shootout",
    14: "One-Shot Sprint Shootout",
    15: "Race",
    16: "Race 2",
    17: "Race 3",
    18: "Time Trial",
}

# Lampiran spesifikasi "Penalty types"
PENALTY_TYPE_NAMES: dict[int, str] = {
    0: "Drive through",
    1: "Stop Go",
    2: "Grid penalty",
    3: "Penalty reminder",
    4: "Time penalty",
    5: "Warning",
    6: "Disqualified",
    7: "Removed from formation lap",
    8: "Parked too long",
    9: "Tyre regulations",
    10: "This lap invalidated",
    11: "This and next lap invalidated",
    12: "This lap invalidated",
    13: "This and next lap invalidated",
    14: "This and previous lap invalidated",
    15: "This and previous lap invalidated",
    16: "Retired",
    17: "Black flag",
}

FUEL_MIX_NAMES: dict[int, str] = {
    0: "Lean",
    1: "Standard",
    2: "Rich",
    3: "Max",
}

ERS_DEPLOY_MODE_NAMES: dict[int, str] = {
    0: "None",
    1: "Medium",
    2: "Hotlap",
    3: "Overtake",
}

TRACK_NAMES: dict[int, str] = {
    0: "Melbourne",
    1: "Paul Ricard",
    2: "Shanghai",
    3: "Bahrain",
    4: "Catalunya",
    5: "Monaco",
    6: "Montreal",
    7: "Silverstone",
    8: "Hockenheim",
    9: "Hungaroring",
    10: "Spa",
    11: "Monza",
    12: "Singapore",
    13: "Suzuka",
    14: "Abu Dhabi",
    15: "Texas",
    16: "Brazil",
    17: "Austria",
    18: "Sochi",
    19: "Mexico",
    20: "Baku",
    21: "Sakhir Short",
    22: "Silverstone Short",
    23: "Texas Short",
    24: "Suzuka Short",
    25: "Hanoi",
    26: "Zandvoort",
    27: "Imola",
    28: "Portimao",
    29: "Jeddah",
    30: "Miami",
    31: "Las Vegas",
    32: "Losail",
    39: "Silverstone (Reverse)",
    40: "Austria (Reverse)",
    41: "Zandvoort (Reverse)",
    42: "Madrid",
}

# Daftar resmi Team IDs dari Lampiran Spesifikasi UDP F1 25 (v3, hal. 23) & 2026 Season Pack (v1.2, hal. 25)
TEAM_NAMES: dict[int, str] = {
    0: "Mercedes",
    1: "Ferrari",
    2: "Red Bull Racing",
    3: "Williams",
    4: "Aston Martin",
    5: "Alpine",
    6: "RB",
    7: "Haas",
    8: "McLaren",
    9: "Sauber",
    41: "F1 Generic",
    104: "F1 Custom Team",
    129: "Konnersport",
    142: "APXGP '24",
    154: "APXGP '25",
    155: "Konnersport '24",
    158: "Art GP '24",
    159: "Campos '24",
    160: "Rodin Motorsport '24",
    161: "AIX Racing '24",
    162: "DAMS '24",
    163: "Hitech '24",
    164: "MP Motorsport '24",
    165: "Prema '24",
    166: "Trident '24",
    167: "Van Amersfoort Racing '24",
    168: "Invicta '24",
    185: "Mercedes '24",
    186: "Ferrari '24",
    187: "Red Bull Racing '24",
    188: "Williams '24",
    189: "Aston Martin '24",
    190: "Alpine '24",
    191: "RB '24",
    192: "Haas '24",
    193: "McLaren '24",
    194: "Sauber '24",
    # 2026 Season Pack (Season 8)
    465: "Art GP '25",
    466: "Campos '25",
    467: "Rodin Motorsport '25",
    468: "AIX Racing '25",
    469: "DAMS '25",
    470: "Hitech '25",
    471: "MP Motorsport '25",
    472: "Prema '25",
    473: "Trident '25",
    474: "Van Amersfoort Racing '25",
    475: "Invicta '25",
    476: "Mercedes '26",
    477: "Ferrari '26",
    478: "Red Bull Racing '26",
    479: "Williams '26",
    480: "Aston Martin '26",
    481: "Alpine '26",
    482: "RB '26",
    483: "Haas '26",
    484: "McLaren '26",
    485: "Audi '26",
    486: "Cadillac '26",
    489: "Art GP '26",
    490: "Campos '26",
    491: "Rodin Motorsport '26",
    492: "AIX Racing '26",
    493: "DAMS '26",
    494: "Hitech '26",
    495: "MP Motorsport '26",
    496: "Prema '26",
    497: "Trident '26",
    498: "Van Amersfoort Racing '26",
    499: "Invicta '26",
}


def team_name(team_id: int) -> str:
    if team_id in (255, 65535) or team_id < 0:
        return "Unknown Team"
    return TEAM_NAMES.get(team_id, f"Team {team_id}")


# Warna tim (hex) berdasarkan daftar resmi Team IDs F1 25 (2025) & 2026 Season Pack (Season 8)
TEAM_COLORS: dict[int, str] = {
    # F1 2025
    0: "#27F4D2",  # Mercedes
    1: "#E80020",  # Ferrari
    2: "#3671C6",  # Red Bull Racing
    3: "#64C4FF",  # Williams
    4: "#229971",  # Aston Martin
    5: "#0093CC",  # Alpine
    6: "#6692FF",  # RB
    7: "#B6BABD",  # Haas
    8: "#FF8000",  # McLaren
    9: "#52E252",  # Sauber
    # Generic / Custom / Story
    41: "#94A3B8",  # F1 Generic
    104: "#A855F7",  # F1 Custom Team
    129: "#F59E0B",  # Konnersport
    142: "#D4AF37",  # APXGP '24
    154: "#D4AF37",  # APXGP '25
    155: "#F59E0B",  # Konnersport '24
    # F2 '24
    158: "#CBD5E1",  # Art GP '24
    159: "#F97316",  # Campos '24
    160: "#EC4899",  # Rodin Motorsport '24
    161: "#22C55E",  # AIX Racing '24
    162: "#38BDF8",  # DAMS '24
    163: "#E2E8F0",  # Hitech '24
    164: "#FB923C",  # MP Motorsport '24
    165: "#EF4444",  # Prema '24
    166: "#3B82F6",  # Trident '24
    167: "#EA580C",  # Van Amersfoort Racing '24
    168: "#EAB308",  # Invicta '24
    # F1 '24
    185: "#27F4D2",  # Mercedes '24
    186: "#E80020",  # Ferrari '24
    187: "#3671C6",  # Red Bull Racing '24
    188: "#64C4FF",  # Williams '24
    189: "#229971",  # Aston Martin '24
    190: "#0093CC",  # Alpine '24
    191: "#6692FF",  # RB '24
    192: "#B6BABD",  # Haas '24
    193: "#FF8000",  # McLaren '24
    194: "#52E252",  # Sauber '24
    # F2 '25 (2026 Season Pack)
    465: "#CBD5E1",  # Art GP '25
    466: "#F97316",  # Campos '25
    467: "#EC4899",  # Rodin Motorsport '25
    468: "#22C55E",  # AIX Racing '25
    469: "#38BDF8",  # DAMS '25
    470: "#E2E8F0",  # Hitech '25
    471: "#FB923C",  # MP Motorsport '25
    472: "#EF4444",  # Prema '25
    473: "#3B82F6",  # Trident '25
    474: "#EA580C",  # Van Amersfoort Racing '25
    475: "#EAB308",  # Invicta '25
    # F1 '26 (2026 Season Pack)
    476: "#27F4D2",  # Mercedes '26
    477: "#E80020",  # Ferrari '26
    478: "#3671C6",  # Red Bull Racing '26
    479: "#64C4FF",  # Williams '26
    480: "#229971",  # Aston Martin '26
    481: "#0093CC",  # Alpine '26
    482: "#6692FF",  # RB '26
    483: "#B6BABD",  # Haas '26
    484: "#FF8000",  # McLaren '26
    485: "#F50537",  # Audi '26
    486: "#E5C158",  # Cadillac '26
    # F2 '26 (2026 Season Pack)
    489: "#CBD5E1",  # Art GP '26
    490: "#F97316",  # Campos '26
    491: "#EC4899",  # Rodin Motorsport '26
    492: "#22C55E",  # AIX Racing '26
    493: "#38BDF8",  # DAMS '26
    494: "#E2E8F0",  # Hitech '26
    495: "#FB923C",  # MP Motorsport '26
    496: "#EF4444",  # Prema '26
    497: "#3B82F6",  # Trident '26
    498: "#EA580C",  # Van Amersfoort Racing '26
    499: "#EAB308",  # Invicta '26
}


def team_color(team_id: int) -> str:
    return TEAM_COLORS.get(team_id, "#94A3B8")


def driver_tla(name: str, car_index: int = 0) -> str:
    """Bangun singkatan 3 huruf pembalap (mis. ANTONELLI -> ANT, Max Verstappen -> VER)."""
    raw = (name or "").strip()
    if not raw:
        return f"C{car_index + 1:02d}"
    parts = [p for p in raw.split() if p]
    if len(parts) == 2 and parts[0].lower() == "car" and parts[1].isdigit():
        return f"C{int(parts[1]):02d}"
    target = parts[-1] if len(parts) > 1 else parts[0]
    letters = "".join(ch for ch in target if ch.isalpha())
    if len(letters) >= 3:
        return letters[:3].upper()
    alnum = "".join(ch for ch in raw if ch.isalnum())
    if alnum:
        return alnum[:3].upper()
    return f"C{car_index + 1:02d}"


def f1_laps_remaining(current_lap: int, total_laps: int) -> int | None:
    """Hitung sisa lap sesuai konvensi F1 (termasuk lap yang sedang berjalan).

    Contoh balapan 5 lap:
      - Lap 1/5 -> 5 lap lagi
      - Lap 4/5 -> 2 lap lagi (bukan last lap)
      - Lap 5/5 -> 1 lap lagi (last lap)
    """
    if total_laps <= 0:
        return None
    if current_lap <= 0:
        return total_laps
    if current_lap > total_laps:
        return 0
    return total_laps - current_lap + 1


def weather_name(code: int) -> str:
    return WEATHER_NAMES.get(code, f"Weather {code}")


def safety_car_name(code: int) -> str:
    return SAFETY_CAR_NAMES.get(code, f"SC {code}")


def visual_tyre_name(code: int) -> str:
    return VISUAL_TYRE_NAMES.get(code, f"Compound {code}")


def session_type_name(code: int) -> str:
    return SESSION_TYPE_NAMES.get(code, f"Session {code}")


def track_name(track_id: int) -> str:
    if track_id < 0:
        return "Unknown Track"
    return TRACK_NAMES.get(track_id, f"Track {track_id}")


@dataclass(slots=True)
class SessionState:
    session_uid: int = 0
    packet_format: int = 2025
    session_time: float = 0.0
    frame_identifier: int = 0
    overall_frame_identifier: int = 0
    player_car_index: int = 0
    secondary_player_car_index: int = 255
    track_id: int = -1
    session_type: int = 0
    formula: int = 0
    total_laps: int = 0
    track_length: int = 0
    weather: int = 0
    track_temperature: int = 0
    air_temperature: int = 0
    session_time_left: int = 0
    session_duration: int = 0
    pit_speed_limit: int = 80
    game_paused: int = 0
    safety_car_status: int = 0
    drs_disabled: bool = False
    num_safety_car_periods: int = 0
    num_virtual_safety_car_periods: int = 0
    num_red_flag_periods: int = 0
    pit_stop_window_ideal_lap: int = 0
    pit_stop_window_latest_lap: int = 0
    pit_stop_rejoin_position: int = 0
    sector2_lap_distance_start: float = 0.0
    sector3_lap_distance_start: float = 0.0
    forecast_accuracy: int = 0
    weather_forecast: list[WeatherForecastSample] = field(default_factory=list)
    marshal_zones: list[MarshalZone] = field(default_factory=list)
    num_active_cars: int = 0


MINI_SECTOR_COUNT: int = 6
MINI_SECTOR_NAMES: tuple[str, ...] = ("S1a", "S1b", "S2a", "S2b", "S3a", "S3b")


@dataclass(slots=True)
class CarState:
    car_index: int
    is_player: bool = False
    participant: ParticipantData | None = None
    motion: CarMotionData | None = None
    lap: LapData | None = None
    telemetry: CarTelemetryData | None = None
    status: CarStatusData | None = None
    damage: CarDamageData | None = None
    setup: CarSetupData | None = None
    final_classification: FinalClassificationData | None = None
    session_history: PacketSessionHistoryData | None = None
    tyre_sets: PacketTyreSetsData | None = None
    # Pelacakan performa lintas lap semua mobil (Item 36)
    best_lap_ms: int = 0
    last_s1_ms: int = 0
    last_s2_ms: int = 0
    last_s3_ms: int = 0
    top_speed_kph: int = 0
    mini_sector_times_s: list[float] = field(default_factory=lambda: [0.0] * MINI_SECTOR_COUNT)
    last_mini_sector_times_s: list[float] = field(default_factory=lambda: [0.0] * MINI_SECTOR_COUNT)
    _prev_lap_num: int = 0
    _prev_s1_ms: int = 0
    _prev_s2_ms: int = 0
    _ms_idx: int = -1
    _ms_start_t: float = 0.0

    def update_lap_metrics(self, track_length: int) -> None:
        """Perbarui best lap, sektor terakhir, dan waktu 6 mini-sektor mobil ini dari LapData."""
        lap = self.lap
        if lap is None:
            return
        cur_lap = int(lap.current_lap_num)
        cur_s1 = self.sector1_ms
        cur_s2 = self.sector2_ms
        last_ms = int(lap.last_lap_time_in_ms or 0)
        if last_ms > 0 and (self.best_lap_ms == 0 or last_ms < self.best_lap_ms):
            self.best_lap_ms = last_ms

        # Pergantian lap: simpan sektor & mini-sektor lap sebelumnya
        if cur_lap > self._prev_lap_num and self._prev_lap_num > 0:
            if self._prev_s1_ms > 0:
                self.last_s1_ms = self._prev_s1_ms
            if self._prev_s2_ms > 0:
                self.last_s2_ms = self._prev_s2_ms
            if last_ms > 0 and self.last_s1_ms > 0 and self.last_s2_ms > 0:
                s3 = last_ms - self.last_s1_ms - self.last_s2_ms
                if s3 > 0:
                    self.last_s3_ms = s3
            # Tutup mini-sektor terakhir bila belum terisi
            if 0 <= self._ms_idx < MINI_SECTOR_COUNT and last_ms > 0:
                dt_last = (last_ms / 1000.0) - self._ms_start_t
                if 0.2 < dt_last < 120.0:
                    self.mini_sector_times_s[self._ms_idx] = round(dt_last, 3)
            if any(x > 0.0 for x in self.mini_sector_times_s):
                self.last_mini_sector_times_s = list(self.mini_sector_times_s)
            self.mini_sector_times_s = [0.0] * MINI_SECTOR_COUNT
            self._ms_idx = -1
            self._ms_start_t = 0.0
            self._prev_s1_ms = 0
            self._prev_s2_ms = 0

        self._prev_lap_num = cur_lap
        if cur_s1 > 0:
            self._prev_s1_ms = cur_s1
        if cur_s2 > 0:
            self._prev_s2_ms = cur_s2

        # Pelacakan mini-sektor berbasis lap_distance & current_lap_time_in_ms
        if track_length > 100 and lap.lap_distance >= 0.0 and lap.current_lap_time_in_ms > 0:
            seg_len = float(track_length) / float(MINI_SECTOR_COUNT)
            idx = min(MINI_SECTOR_COUNT - 1, max(0, int(lap.lap_distance / seg_len)))
            cur_t = float(lap.current_lap_time_in_ms) / 1000.0
            if self._ms_idx < 0:
                self._ms_idx = idx
                self._ms_start_t = 0.0 if idx == 0 else cur_t
            elif idx > self._ms_idx:
                dt = cur_t - self._ms_start_t
                if 0.2 < dt < 120.0:
                    self.mini_sector_times_s[self._ms_idx] = round(dt, 3)
                self._ms_idx = idx
                self._ms_start_t = cur_t

    @property
    def driver_name(self) -> str:
        if self.participant is not None and self.participant.name:
            return self.participant.name
        return f"Car {self.car_index + 1}"

    @property
    def team_id(self) -> int:
        return self.participant.team_id if self.participant is not None else 255

    @property
    def team_name(self) -> str:
        return team_name(self.team_id)

    @property
    def race_number(self) -> int:
        return self.participant.race_number if self.participant is not None else 0

    @property
    def position(self) -> int:
        return self.lap.car_position if self.lap is not None else 0

    @property
    def lap_num(self) -> int:
        return self.lap.current_lap_num if self.lap is not None else 0

    @property
    def lap_distance(self) -> float:
        return self.lap.lap_distance if self.lap is not None else 0.0

    @property
    def total_distance(self) -> float:
        return self.lap.total_distance if self.lap is not None else 0.0

    @property
    def gap_to_front_ms(self) -> int:
        if self.lap is None:
            return 0
        return _decode_delta_ms(
            self.lap.delta_to_car_in_front_minutes_part,
            self.lap.delta_to_car_in_front_ms_part,
        )

    @property
    def gap_to_leader_ms(self) -> int:
        if self.lap is None:
            return 0
        return _decode_delta_ms(
            self.lap.delta_to_race_leader_minutes_part,
            self.lap.delta_to_race_leader_ms_part,
        )

    @property
    def sector1_ms(self) -> int:
        if self.lap is None:
            return 0
        return self.lap.sector1_time_minutes_part * 60_000 + self.lap.sector1_time_ms_part

    @property
    def sector2_ms(self) -> int:
        if self.lap is None:
            return 0
        return self.lap.sector2_time_minutes_part * 60_000 + self.lap.sector2_time_ms_part

    @property
    def is_active(self) -> bool:
        if self.lap is not None:
            return self.lap.result_status >= 2
        if self.participant is not None:
            return bool(self.participant.name)
        return False

    @property
    def is_dnf(self) -> bool:
        if self.lap is None:
            return False
        return self.lap.result_status in (4, 5, 6, 7)


def _decode_delta_ms(minutes_part: int, ms_part: int) -> int:
    """Gabungkan minutes + ms dari LapData dengan aman terhadap underflow uint8/uint16 (mis. 65509 -> -27 ms)."""
    mins = int(minutes_part)
    ms = int(ms_part)
    if mins >= 200:
        return 0
    if ms >= 60_000:
        # Pada F1 25, 1 menit = 60000 ms; nilai >= 60000 di uint16 adalah delta negatif yang wrap-around.
        signed_total = mins * 60_000 + (ms - 65_536)
        return max(0, signed_total)
    return max(0, mins * 60_000 + ms)


def are_cars_on_same_racing_lap(
    front: CarState | None,
    rear: CarState | None,
    track_length: int = 0,
) -> bool:
    """Periksa apakah dua mobil berurutan berada di lap balap yang sama (bukan di-lap / backmarker)."""
    if front is None or rear is None or front.lap is None or rear.lap is None:
        return False

    lap_diff = int(front.lap_num) - int(rear.lap_num)
    if lap_diff >= 2:
        return False

    if track_length > 0 and (front.total_distance > 0.0 or rear.total_distance > 0.0):
        dist_diff = float(front.total_distance - rear.total_distance)
        return dist_diff < float(track_length) * 0.85

    if lap_diff == 1 and rear.lap_distance > 0.0 and front.lap_distance >= rear.lap_distance:
        return False
    return True


def compute_car_gap_ms(
    front: CarState | None,
    rear: CarState | None,
    track_length: int = 0,
) -> int | None:
    """Satu-satunya fungsi perhitungan gap waktu (ms) antar mobil untuk seluruh komponen aplikasi.

    Menangani:
    - Underflow `uint16` pada `m_deltaToCarInFrontMSPart` (mis. `65509 ms` saat baru menyalip).
    - Glitch overtake F1 25 di mana `car_position` sudah naik sementara `delta_to_car_in_front`
      masih membawa nilai lama (`~22 ms`), padahal `delta_to_race_leader` dan `total_distance` ~9,9 s.
    """
    if front is None or rear is None or front.lap is None or rear.lap is None:
        return None
    if front.car_index == rear.car_index:
        return 0

    raw_front_ms = rear.gap_to_front_ms
    adjacent_pos = (
        front.position > 0
        and rear.position > 0
        and (rear.position - front.position) == 1
    )

    d_leader_ms: int | None = None
    if front.position == 1:
        if rear.gap_to_leader_ms > 0:
            d_leader_ms = rear.gap_to_leader_ms
    elif rear.gap_to_leader_ms > front.gap_to_leader_ms > 0:
        d_leader_ms = rear.gap_to_leader_ms - front.gap_to_leader_ms

    # Estimasi kasar berbasis jarak total & kecepatan rata-rata sebagai pembanding kewajaran
    est_dist_ms: int | None = None
    dist_diff = float(front.total_distance - rear.total_distance)
    if dist_diff > 0.0:
        speeds = [
            float(c.telemetry.speed)
            for c in (front, rear)
            if c.telemetry is not None and c.telemetry.speed >= 40
        ]
        avg_kph = (sum(speeds) / len(speeds)) if speeds else 200.0
        est_dist_ms = int((dist_diff / (avg_kph / 3.6)) * 1000.0)

    # Jika kedua mobil TIDAK bersebelahan posisi, jangan pernah memakai rear.gap_to_front_ms!
    if not adjacent_pos:
        if d_leader_ms is not None and 0 < d_leader_ms < 600_000:
            return d_leader_ms
        return est_dist_ms

    if raw_front_ms > 0 and d_leader_ms is not None and d_leader_ms < 300_000:
        if abs(raw_front_ms - d_leader_ms) <= 1_500:
            return raw_front_ms
        if est_dist_ms is not None:
            return (
                d_leader_ms
                if abs(d_leader_ms - est_dist_ms) < abs(raw_front_ms - est_dist_ms)
                else raw_front_ms
            )
        if front.position == 1:
            return d_leader_ms
        return raw_front_ms

    if raw_front_ms > 0:
        # Cegah nilai raw kecil (<1.2s) bila jarak fisik di lintasan jelas jauh (> 150 m ~ > 2.5s)
        if est_dist_ms is not None and raw_front_ms < 1_200 and est_dist_ms > 3_000:
            return est_dist_ms
        return raw_front_ms

    if d_leader_ms is not None and 0 < d_leader_ms < 300_000:
        if est_dist_ms is not None and d_leader_ms > 10_000 and est_dist_ms < 2_000:
            return est_dist_ms if est_dist_ms > 0 else None
        return d_leader_ms

    if est_dist_ms is not None and 0 < est_dist_ms < 300_000:
        return est_dist_ms

    return None


@dataclass(slots=True, frozen=True)
class RecordedEvent:
    session_uid: int
    session_time: float
    frame_identifier: int
    code: str
    summary: str
    details: dict[str, Any]


def _format_event_summary(code: str, details: Any, cars: list[CarState]) -> str:
    def _car_label(idx: int) -> str:
        if 0 <= idx < len(cars):
            return cars[idx].driver_name
        return f"Car {idx + 1}"

    if code == "SSTA":
        return "Session started"
    if code == "SEND":
        return "Session ended"
    if code == "DRSE":
        return "DRS enabled"
    if code == "DRSD":
        reason = getattr(details, "reason", None)
        return f"DRS disabled (reason {reason})" if reason is not None else "DRS disabled"
    if code == "CHQF":
        return "Chequered flag"
    if code == "LGOT":
        return "Lights out"
    if code == "RDFL":
        return "Red flag"
    if isinstance(details, FastestLapDetails):
        return f"Fastest lap: {_car_label(details.vehicle_idx)} ({details.lap_time:.3f}s)"
    if isinstance(details, RetirementDetails):
        return f"Retired: {_car_label(details.vehicle_idx)}"
    if isinstance(details, TeamMateInPitsDetails):
        return f"Teammate in pits: {_car_label(details.vehicle_idx)}"
    if isinstance(details, RaceWinnerDetails):
        return f"Race winner: {_car_label(details.vehicle_idx)}"
    if isinstance(details, PenaltyDetails):
        label = PENALTY_TYPE_NAMES.get(details.penalty_type, f"Penalty type {details.penalty_type}")
        if details.penalty_type == 4 and 0 < details.time < 255:  # 255 = tidak ada nilai waktu
            label = f"Penalty +{details.time}s"
        return f"{label}: {_car_label(details.vehicle_idx)}"
    if isinstance(details, SpeedTrapDetails):
        return f"Speed trap {details.speed:.1f} km/h: {_car_label(details.vehicle_idx)}"
    if isinstance(details, OvertakeDetails):
        return (
            f"Overtake: {_car_label(details.overtaking_vehicle_idx)} -> "
            f"{_car_label(details.being_overtaken_vehicle_idx)}"
        )
    if isinstance(details, SafetyCarDetails):
        sc_label = "VSC" if details.safety_car_type == 2 else "Safety Car"
        action_map = {0: "deployed", 1: "in this lap", 2: "ready", 3: "cleared"}
        action = action_map.get(details.event_type, f"event {details.event_type}")
        return f"{sc_label} {action}"
    if isinstance(details, FlashbackDetails):
        return f"Flashback to frame {details.flashback_frame_identifier}"
    if isinstance(details, CollisionDetails):
        return f"Collision: {_car_label(details.vehicle1_idx)} & {_car_label(details.vehicle2_idx)}"
    return f"Event {code}"


SESSION_FRESH_S: float = 10.0  # game yang dijeda atau ditutup berhenti mengirim data lap


class LiveState:
    """State gabungan satu sesi F1 25 / 2026 untuk dashboard, pelacak lap, dan engineer."""

    def __init__(self, packet_format: int = 2025) -> None:
        max_cars = max_cars_for_format(packet_format)
        self.session = SessionState(packet_format=packet_format)
        self.cars: list[CarState] = [CarState(car_index=i) for i in range(max_cars)]
        self.events: deque[RecordedEvent] = deque(maxlen=200)
        self.last_event: RecordedEvent | None = None
        self.packets_processed: int = 0
        self.last_packet_time_ns: int = 0
        self._lap_data_at: float | None = None  # jam laptop saat data lap terakhir tiba
        self._session_ended: bool = False
        self.best_lap_ms: int | None = None
        self.live_delta_s: float | None = None
        self.track_outline: list[tuple[float, float]] = []
        self.suggested_gear: int = 0
        self.next_front_wing_value: float = 0.0
        self.final_classification_num_cars: int = 0
        self.lobby_players: list[LobbyInfoData] = []
        self.motion_ex: PacketMotionExData | None = None
        self.time_trial: PacketTimeTrialData | None = None
        self.lap_positions: PacketLapPositionsData | None = None
        self.gap_history_by_lap: dict[int, dict[str, Any]] = {}
        self._last_gap_lap_num: int = 0

    def _record_player_lap_gap(self, cur_lap: int) -> None:
        """Simpan snapshot gap pemain saat memasuki lap baru untuk analisis tren gap per lap."""
        self._last_gap_lap_num = cur_lap
        rg = self.player_race_gaps()
        self.gap_history_by_lap[cur_lap] = {
            "lap": cur_lap,
            "position": rg.get("position", 0),
            "gap_ahead_s": rg.get("gap_ahead_s"),
            "gap_behind_s": rg.get("gap_behind_s"),
            "gap_leader_s": rg.get("gap_leader_s"),
            "ahead_driver": rg.get("ahead_driver"),
            "behind_driver": rg.get("behind_driver"),
        }

    def player_gap_trends(self) -> dict[str, Any]:
        """Hitung tren perubahan gap ke mobil depan & belakang dibandingkan lap sebelumnya."""
        rg = self.player_race_gaps()
        cur_lap = int(self.player_car.lap_num or 0)
        cur_ahead = rg.get("gap_ahead_s")
        cur_behind = rg.get("gap_behind_s")

        prev_entry: dict[str, Any] | None = None
        for lap_k in sorted(self.gap_history_by_lap.keys(), reverse=True):
            if lap_k < cur_lap:
                prev_entry = self.gap_history_by_lap[lap_k]
                break

        prev_ahead = prev_entry.get("gap_ahead_s") if prev_entry else None
        prev_behind = prev_entry.get("gap_behind_s") if prev_entry else None

        ahead_delta_s: float | None = None
        ahead_trend = "stabil"
        if cur_ahead is not None and prev_ahead is not None:
            ahead_delta_s = round(float(cur_ahead) - float(prev_ahead), 2)
            if ahead_delta_s <= -0.15:
                ahead_trend = "makin_dekat"
            elif ahead_delta_s >= 0.15:
                ahead_trend = "makin_jauh"

        behind_delta_s: float | None = None
        behind_trend = "stabil"
        if cur_behind is not None and prev_behind is not None:
            behind_delta_s = round(float(cur_behind) - float(prev_behind), 2)
            if behind_delta_s <= -0.15:
                behind_trend = "makin_dekat"
            elif behind_delta_s >= 0.15:
                behind_trend = "makin_jauh"

        return {
            "current_lap": cur_lap,
            "prev_lap": prev_entry["lap"] if prev_entry else None,
            "prev_lap_gap_ahead_s": prev_ahead,
            "prev_lap_gap_behind_s": prev_behind,
            "gap_ahead_delta_s_per_lap": ahead_delta_s,
            "gap_ahead_trend": ahead_trend,
            "gap_behind_delta_s_per_lap": behind_delta_s,
            "gap_behind_trend": behind_trend,
        }

    def session_phase(self, max_age_s: float = SESSION_FRESH_S) -> str:
        """"none" belum pernah ada sesi, "ended" sesinya sudah selesai, "stale" datanya berhenti masuk, "running" sedang berjalan."""
        if self._lap_data_at is None:
            return "none"
        lap = self.player_car.lap
        still_racing = lap is not None and lap.result_status == 2
        if self.final_classification_num_cars > 0 or (self._session_ended and not still_racing):
            return "ended"
        return "running" if time.monotonic() - self._lap_data_at <= max_age_s else "stale"

    def reset_for_session(self, session_uid: int = 0, packet_format: int = 2025) -> None:
        max_cars = max_cars_for_format(packet_format)
        self.session = SessionState(session_uid=session_uid, packet_format=packet_format)
        self.cars = [CarState(car_index=i) for i in range(max_cars)]
        self.events.clear()
        self.last_event = None
        self.best_lap_ms = None
        self.live_delta_s = None
        self.track_outline = []
        self.suggested_gear = 0
        self.next_front_wing_value = 0.0
        self.final_classification_num_cars = 0
        self.lobby_players = []
        self.motion_ex = None
        self.time_trial = None
        self.lap_positions = None
        self.gap_history_by_lap = {}
        self._last_gap_lap_num = 0
        self._lap_data_at = None
        self._session_ended = False

    def _ensure_car_capacity(self, packet_format: int) -> None:
        needed = max_cars_for_format(packet_format)
        if len(self.cars) != needed:
            current = len(self.cars)
            if needed > current:
                self.cars.extend(CarState(car_index=i) for i in range(current, needed))
            else:
                self.cars = self.cars[:needed]

    @property
    def player_car(self) -> CarState:
        idx = self.session.player_car_index
        if 0 <= idx < len(self.cars):
            return self.cars[idx]
        return self.cars[0]

    @property
    def active_cars(self) -> list[CarState]:
        return [c for c in self.cars if c.is_active]

    @property
    def standings(self) -> list[CarState]:
        ranked = [c for c in self.cars if c.is_active and c.position > 0]
        ranked.sort(key=lambda c: c.position)
        return ranked

    def gap_between_ms(self, front: CarState | None, rear: CarState | None) -> int | None:
        return compute_car_gap_ms(front, rear, track_length=self.session.track_length)

    def player_teammate(self) -> CarState | None:
        """Cari mobil rekan setim pemain berdasarkan kesamaan team_id yang valid."""
        p = self.player_car
        if p.team_id in (255, 65535) or p.team_id < 0:
            return None
        pool = self.standings or self.active_cars
        for c in pool:
            if not c.is_player and c.car_index != p.car_index and c.team_id == p.team_id:
                return c
        return None

    def signed_gap_ms(self, ref_car: CarState | None, target_car: CarState | None) -> int | None:
        """Gap bertanda (ms) dari ref_car ke target_car (+ berarti target di belakang ref, - di depan)."""
        if ref_car is None or target_car is None:
            return None
        if ref_car.car_index == target_car.car_index:
            return 0
        if ref_car.position > 0 and target_car.position > 0:
            if target_car.position > ref_car.position:
                g = self.gap_between_ms(ref_car, target_car)
                return g if g is not None else None
            g = self.gap_between_ms(target_car, ref_car)
            return -g if g is not None else None
        return None

    def is_drs_race_relevant(self) -> bool:
        """Apakah alert jarak DRS relevan saat ini (balapan aktif, trek kering, tanpa SC/DRSD, bukan di pit)."""
        s = self.session
        p = self.player_car
        # Practice (1..4), Qualifying (5..9), dan Time Trial (18) tidak memakai aturan battle DRS 1 detik
        if s.session_type in (1, 2, 3, 4, 5, 6, 7, 8, 9, 18):
            return False
        if s.safety_car_status != 0 or s.weather >= 3 or s.drs_disabled:
            return False
        if p.lap is None or p.lap_num < 2 or p.lap.pit_status != 0 or p.lap.result_status != 2:
            return False
        return True

    def player_race_gaps(self) -> dict[str, Any]:
        """Sumber kebenaran tunggal untuk gap depan, belakang, leader, & kelayakan DRS pemain."""
        p = self.player_car
        s = self.session
        standings = self.standings
        leader = standings[0] if standings else None

        ahead_car = (
            next(
                (c for c in standings if c.car_index != p.car_index and c.position == p.position - 1),
                None,
            )
            if p.position > 1
            else None
        )
        behind_car = (
            next(
                (c for c in standings if c.car_index != p.car_index and c.position == p.position + 1),
                None,
            )
            if p.position > 0
            else None
        )

        if p.position > 1:
            if ahead_car is not None:
                gap_ahead_ms = self.gap_between_ms(ahead_car, p)
            elif p.gap_to_front_ms > 0:
                gap_ahead_ms = p.gap_to_front_ms
            else:
                gap_ahead_ms = None
        else:
            gap_ahead_ms = None
        gap_behind_ms = (
            self.gap_between_ms(p, behind_car)
            if behind_car is not None
            else None
        )
        gap_leader_ms = (
            (self.gap_between_ms(leader, p) or p.gap_to_leader_ms)
            if (p.position > 1 and leader is not None)
            else 0
        )

        drs_relevant = self.is_drs_race_relevant()
        player_drs_ok = p.damage is None or not bool(p.damage.drs_fault)
        behind_drs_ok = (
            behind_car is not None
            and (behind_car.damage is None or not bool(behind_car.damage.drs_fault))
        )

        drs_eligible_ahead = bool(
            drs_relevant
            and player_drs_ok
            and ahead_car is not None
            and ahead_car.position == p.position - 1
            and ahead_car.lap is not None
            and ahead_car.lap.pit_status == 0
            and ahead_car.lap.result_status == 2
            and are_cars_on_same_racing_lap(ahead_car, p, s.track_length)
        )
        drs_eligible_behind = bool(
            drs_relevant
            and behind_drs_ok
            and behind_car is not None
            and behind_car.position == p.position + 1
            and behind_car.lap is not None
            and behind_car.lap.pit_status == 0
            and behind_car.lap.result_status == 2
            and are_cars_on_same_racing_lap(p, behind_car, s.track_length)
        )

        return {
            "ahead_car": ahead_car,
            "behind_car": behind_car,
            "leader_car": leader,
            "gap_ahead_ms": gap_ahead_ms,
            "gap_ahead_s": round(gap_ahead_ms / 1000.0, 2) if gap_ahead_ms is not None else None,
            "gap_behind_ms": gap_behind_ms,
            "gap_behind_s": round(gap_behind_ms / 1000.0, 2) if gap_behind_ms is not None else None,
            "gap_leader_ms": gap_leader_ms,
            "gap_leader_s": round(gap_leader_ms / 1000.0, 2),
            "drs_relevant": drs_relevant,
            "drs_eligible_ahead": drs_eligible_ahead,
            "drs_eligible_behind": drs_eligible_behind,
        }

    def player_fuel_summary(self) -> dict[str, Any]:
        """Tafsirkan m_fuelRemainingLaps sesuai spesifikasi F1 25 ('value on MFD').

        Pada sesi Race (total_laps > 1, bukan Practice/Quali/Time Trial), nilai MFD dari F1 25
        SUDAH berupa selisih/margin lap terhadap garis finis (+ = surplus, - = defisit/kurang).
        Pada sesi Practice/Quali, nilai MFD berupa perkiraan sisa lap bahan bakar di tangki.
        """
        p = self.player_car
        s = self.session
        if p.status is None:
            return {"available": False}

        raw_mfd = float(p.status.fuel_remaining_laps)
        is_race_mfd_delta = bool(
            s.total_laps > 1 and s.session_type not in (1, 2, 3, 4, 5, 6, 7, 8, 9, 18)
        )
        cur_lap = p.lap_num
        if is_race_mfd_delta:
            laps_remaining = max(0, s.total_laps - max(1, cur_lap) + 1)
            margin_laps: float | None = round(raw_mfd, 2)
            est_tank_laps = round(max(0.0, float(laps_remaining) + raw_mfd), 2)
        else:
            laps_remaining = None
            margin_laps = None
            est_tank_laps = round(max(0.0, raw_mfd), 2)

        return {
            "available": True,
            "is_mfd_delta": is_race_mfd_delta,
            "raw_mfd_laps": round(raw_mfd, 3),
            "margin_laps": margin_laps,
            "estimated_tank_laps": est_tank_laps,
            "laps_remaining": laps_remaining,
            "fuel_in_tank_kg": round(float(p.status.fuel_in_tank), 2),
            "fuel_capacity_kg": round(float(p.status.fuel_capacity), 1),
        }

    @property
    def weather_summary(self) -> dict[str, Any]:
        return {
            "weather": self.session.weather,
            "weather_name": weather_name(self.session.weather),
            "track_temperature": self.session.track_temperature,
            "air_temperature": self.session.air_temperature,
            "forecast_accuracy": self.session.forecast_accuracy,
            "samples": [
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
                for wf in self.session.weather_forecast
            ],
        }

    def update(self, packet: ParsedPacket, timestamp_ns: int | None = None) -> bool:
        """Terapkan satu paket terurai ke LiveState. Kembalikan True jika sesi berganti."""
        self.packets_processed += 1
        if timestamp_ns is not None:
            self.last_packet_time_ns = timestamp_ns

        if isinstance(packet, UnparsedPacket):
            return False

        header = packet.header
        session_changed = False
        if header.session_uid != 0:
            if self.session.session_uid == 0:
                self.session.session_uid = header.session_uid
            elif header.session_uid != self.session.session_uid:
                self.reset_for_session(
                    session_uid=header.session_uid,
                    packet_format=header.packet_format,
                )
                session_changed = True

        self._ensure_car_capacity(header.packet_format)
        self.session.packet_format = header.packet_format
        self.session.session_time = header.session_time
        self.session.frame_identifier = header.frame_identifier
        self.session.overall_frame_identifier = header.overall_frame_identifier
        self.session.player_car_index = header.player_car_index
        self.session.secondary_player_car_index = header.secondary_player_car_index

        for i, car in enumerate(self.cars):
            car.is_player = i == header.player_car_index

        if isinstance(packet, PacketMotionData):
            for i, row in enumerate(packet.car_motion_data):
                if i < len(self.cars):
                    self.cars[i].motion = row

        elif isinstance(packet, PacketSessionData):
            s = self.session
            s.weather = packet.weather
            s.track_temperature = packet.track_temperature
            s.air_temperature = packet.air_temperature
            s.total_laps = packet.total_laps
            s.track_length = packet.track_length
            s.session_type = packet.session_type
            s.track_id = packet.track_id
            s.formula = packet.formula
            s.session_time_left = packet.session_time_left
            s.session_duration = packet.session_duration
            s.pit_speed_limit = packet.pit_speed_limit
            s.game_paused = packet.game_paused
            s.safety_car_status = packet.safety_car_status
            s.num_safety_car_periods = packet.num_safety_car_periods
            s.num_virtual_safety_car_periods = packet.num_virtual_safety_car_periods
            s.num_red_flag_periods = packet.num_red_flag_periods
            s.pit_stop_window_ideal_lap = packet.pit_stop_window_ideal_lap
            s.pit_stop_window_latest_lap = packet.pit_stop_window_latest_lap
            s.pit_stop_rejoin_position = packet.pit_stop_rejoin_position
            s.sector2_lap_distance_start = packet.sector2_lap_distance_start
            s.sector3_lap_distance_start = packet.sector3_lap_distance_start
            s.forecast_accuracy = packet.forecast_accuracy
            n_mz = max(0, min(packet.num_marshal_zones, len(packet.marshal_zones)))
            s.marshal_zones = list(packet.marshal_zones[:n_mz])
            n_wf = max(0, min(packet.num_weather_forecast_samples, len(packet.weather_forecast_samples)))
            s.weather_forecast = list(packet.weather_forecast_samples[:n_wf])

        elif isinstance(packet, PacketLapData):
            if header.session_uid != 0:
                self._lap_data_at = time.monotonic()
            active_count = 0
            p_idx = self.session.player_car_index
            prev_player_lap = (
                self.cars[p_idx].lap.current_lap_num
                if (0 <= p_idx < len(self.cars) and self.cars[p_idx].lap is not None)
                else 0
            )
            for i, row in enumerate(packet.lap_data):
                if i < len(self.cars):
                    self.cars[i].lap = row
                    self.cars[i].update_lap_metrics(self.session.track_length)
                    if row.result_status >= 2:
                        active_count += 1
            if active_count > 0:
                self.session.num_active_cars = active_count
            if 0 <= p_idx < len(self.cars) and self.cars[p_idx].lap is not None:
                cur_player_lap = int(self.cars[p_idx].lap.current_lap_num)
                if cur_player_lap >= 1 and (
                    cur_player_lap != self._last_gap_lap_num or cur_player_lap > prev_player_lap
                ):
                    self._record_player_lap_gap(cur_player_lap)

        elif isinstance(packet, PacketParticipantsData):
            self.session.num_active_cars = packet.num_active_cars
            for i, row in enumerate(packet.participants):
                if i < len(self.cars):
                    self.cars[i].participant = row

        elif isinstance(packet, PacketCarTelemetryData):
            self.suggested_gear = packet.suggested_gear
            for i, row in enumerate(packet.car_telemetry_data):
                if i < len(self.cars):
                    self.cars[i].telemetry = row
                    if int(row.speed) > self.cars[i].top_speed_kph:
                        self.cars[i].top_speed_kph = int(row.speed)

        elif isinstance(packet, PacketCarStatusData):
            for i, row in enumerate(packet.car_status_data):
                if i < len(self.cars):
                    self.cars[i].status = row

        elif isinstance(packet, PacketCarDamageData):
            for i, row in enumerate(packet.car_damage_data):
                if i < len(self.cars):
                    self.cars[i].damage = row

        elif isinstance(packet, PacketCarSetupData):
            self.next_front_wing_value = packet.next_front_wing_value
            for i, row in enumerate(packet.car_setups):
                if i < len(self.cars):
                    self.cars[i].setup = row

        elif isinstance(packet, PacketFinalClassificationData):
            self.final_classification_num_cars = packet.num_cars
            for i, row in enumerate(packet.classification_data):
                if i < len(self.cars):
                    self.cars[i].final_classification = row

        elif isinstance(packet, PacketLobbyInfoData):
            n_players = max(0, min(packet.num_players, len(packet.lobby_players)))
            self.lobby_players = list(packet.lobby_players[:n_players])

        elif isinstance(packet, PacketSessionHistoryData):
            if 0 <= packet.car_idx < len(self.cars):
                self.cars[packet.car_idx].session_history = packet

        elif isinstance(packet, PacketTyreSetsData):
            if 0 <= packet.car_idx < len(self.cars):
                self.cars[packet.car_idx].tyre_sets = packet

        elif isinstance(packet, PacketMotionExData):
            self.motion_ex = packet

        elif isinstance(packet, PacketTimeTrialData):
            self.time_trial = packet

        elif isinstance(packet, PacketLapPositionsData):
            self.lap_positions = packet

        elif isinstance(packet, PacketEventData):
            details_dict: dict[str, Any] = {}
            if packet.details is not None and is_dataclass(packet.details):
                details_dict = asdict(packet.details)
            summary = _format_event_summary(packet.event_string_code, packet.details, self.cars)
            ev = RecordedEvent(
                session_uid=header.session_uid,
                session_time=header.session_time,
                frame_identifier=header.frame_identifier,
                code=packet.event_string_code,
                summary=summary,
                details=details_dict,
            )
            self.events.append(ev)
            self.last_event = ev
            if packet.event_string_code == "SEND":
                self._session_ended = True
            elif packet.event_string_code == "SSTA":
                self._session_ended = False
                self.final_classification_num_cars = 0
            if packet.event_string_code == "DRSE":
                self.session.drs_disabled = False
            elif packet.event_string_code == "DRSD":
                self.session.drs_disabled = True
            if isinstance(packet.details, SafetyCarDetails):
                if packet.details.event_type == 0:
                    self.session.safety_car_status = packet.details.safety_car_type
                elif packet.details.event_type == 3:
                    self.session.safety_car_status = 0

        return session_changed


__all__ = [
    "ERS_DEPLOY_MODE_NAMES",
    "FUEL_MIX_NAMES",
    "MAX_CARS_2025",
    "SAFETY_CAR_NAMES",
    "SESSION_TYPE_NAMES",
    "TEAM_COLORS",
    "TEAM_NAMES",
    "TRACK_NAMES",
    "VISUAL_TYRE_NAMES",
    "WEATHER_NAMES",
    "WHEEL_FL",
    "WHEEL_FR",
    "WHEEL_ORDER",
    "WHEEL_RL",
    "WHEEL_RR",
    "CarState",
    "LiveState",
    "RecordedEvent",
    "SessionState",
    "are_cars_on_same_racing_lap",
    "compute_car_gap_ms",
    "driver_tla",
    "f1_laps_remaining",
    "safety_car_name",
    "session_type_name",
    "team_color",
    "team_name",
    "track_name",
    "visual_tyre_name",
    "weather_name",
]
