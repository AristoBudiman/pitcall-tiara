"""Generator aba-aba pelatih AI ('drives with you') gaya radio campur Indonesia-Inggris."""

from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass
from typing import Any

from app.bahasa import asal, u
from app.coach.corners import CornerDefinition, detect_corners
from app.coach.metrics import CornerMetrics, analyze_lap_corners, summarize_worst_corners
from app.coach.reference import ReferenceLap, corners_for_track, resolve_reference_lap
from app.config import CoachConfig
from app.parser.header import WHEEL_FL, WHEEL_FR, WHEEL_RL, WHEEL_RR
from app.state.lap_tracker import CompletedLap
from app.state.live_state import LiveState
from app.store.db import TelemetryStore
from app.store.traces import interpolate_time_at_distance, trace_is_complete
from app.voice.queue import VoicePriority, VoiceQueue


@dataclass(slots=True)
class CoachCue:
    """Satu aba-aba pelatih untuk tikungan tertentu."""

    corner_number: int
    corner_name: str
    reason: str
    time_loss_s: float
    text: str
    trigger_distance_m: float
    source_lap: int
    delivered_lap: int | None = None
    delivered_at_session_time: float | None = None
    delivered_at_distance_m: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {**asdict(self), **asal(self.text)}


def _round_meters(val: float) -> int:
    """Bulatkan jarak meter ke kelipatan 5 m (minimal 5 m) agar enak diucapkan di radio."""
    mag = abs(val)
    if mag < 7.5:
        return max(3, int(round(mag)))
    return max(5, int(round(mag / 5.0) * 5))


# Batas kewajaran selisih metrik tikungan (Bug 33: tolak outlier ekstrem seperti 63 kph atau 65 m)
MAX_REASONABLE_BRAKE_DELTA_M: float = 40.0
MAX_REASONABLE_THROTTLE_DELTA_M: float = 40.0
MAX_REASONABLE_SPEED_DELTA_KPH: float = 25.0
MAX_REASONABLE_TIME_LOSS_S: float = 2.5


def is_metric_sane_for_cue(metric: CornerMetrics) -> bool:
    """Periksa apakah metrik tikungan masih dalam batas wajar (bukan spin/off-track/garis acuan tak cocok)."""
    if metric.time_loss_s > MAX_REASONABLE_TIME_LOSS_S:
        return False
    if metric.brake_delta_m is not None and abs(metric.brake_delta_m) > MAX_REASONABLE_BRAKE_DELTA_M:
        return False
    if metric.throttle_delta_m is not None and abs(metric.throttle_delta_m) > MAX_REASONABLE_THROTTLE_DELTA_M:
        return False
    if abs(metric.min_speed_delta_kph) > MAX_REASONABLE_SPEED_DELTA_KPH:
        return False
    return True


def build_cue_text(
    metric: CornerMetrics,
    *,
    had_lockup: bool = False,
    had_wheelspin: bool = False,
) -> tuple[str, str]:
    """Bangun (reason, text) gaya campur Indonesia santai + istilah F1 Inggris (<= 12 kata) dengan aksi konkret."""
    label = metric.name or f"T{metric.corner_number}"

    # Prioritas 0: deteksi traksi langsung dari Motion Ex (lock-up / wheelspin)
    if had_lockup:
        return "lockup", u("aba.lockup", f"{label}, tadi lock-up. Haluskan trail braking.", t=label)
    if had_wheelspin:
        return "wheelspin", u("aba.wheelspin", f"{label}, tadi wheelspin. Haluskan throttle di exit.", t=label)

    # Prioritas 1: titik rem telat (dibatasi <= MAX_REASONABLE_BRAKE_DELTA_M)
    if (
        metric.brake_delta_m is not None
        and 5.0 <= metric.brake_delta_m <= MAX_REASONABLE_BRAKE_DELTA_M
    ):
        meters = min(35, _round_meters(metric.brake_delta_m))
        return "late_brake", u("aba.rem_awal", f"{label}, brake {meters} meter lebih awal.", t=label, m=meters)

    # Prioritas 2: on-throttle telat di exit (dibatasi <= MAX_REASONABLE_THROTTLE_DELTA_M)
    if (
        metric.throttle_delta_m is not None
        and 8.0 <= metric.throttle_delta_m <= MAX_REASONABLE_THROTTLE_DELTA_M
    ):
        meters = min(35, _round_meters(metric.throttle_delta_m))
        return "late_throttle", u(
            "aba.gas_awal", f"{label}, on throttle {meters} meter lebih awal.", t=label, m=meters
        )

    # Prioritas 3: rem terlalu awal
    if (
        metric.brake_delta_m is not None
        and -MAX_REASONABLE_BRAKE_DELTA_M <= metric.brake_delta_m <= -8.0
    ):
        meters = min(35, _round_meters(metric.brake_delta_m))
        return "early_brake", u("aba.rem_dalam", f"{label}, brake {meters} meter lebih dalam.", t=label, m=meters)

    # Prioritas 4: kecepatan minimum di apex terlalu rendah (dibatasi <= MAX_REASONABLE_SPEED_DELTA_KPH)
    if -MAX_REASONABLE_SPEED_DELTA_KPH <= metric.min_speed_delta_kph <= -5.0:
        diff = min(20, int(round(abs(metric.min_speed_delta_kph))))
        return "low_min_speed", u(
            "aba.apex", f"{label}, bawa {diff} kph lebih cepat lewat apex.", t=label, kph=diff
        )

    # Prioritas 5: gear apex berbeda (aksi konkret)
    if metric.ref_min_gear > 0 and metric.min_gear > 0 and metric.min_gear != metric.ref_min_gear:
        return "wrong_gear", u(
            "aba.gigi", f"{label}, coba pakai gear {metric.ref_min_gear} di apex.", t=label, gigi=metric.ref_min_gear
        )

    # Prioritas 6: exit speed turun -> tindakan konkret pedal throttle (bukan kalimat umum)
    if metric.exit_speed_delta_kph <= -6.0:
        return "slow_exit", u("aba.keluar", f"{label}, buka throttle lebih halus dan awal di exit.", t=label)

    return "trail_brake_apex", u("aba.lepas", f"{label}, lepas rem lebih halus menuju apex.", t=label)


def _compute_trigger_distance(
    brake_start_m: float,
    cue_lead_m: float,
    track_length_m: float,
) -> float:
    raw = brake_start_m - cue_lead_m
    if raw >= 0.0:
        return round(raw, 1)
    if track_length_m > 0.0:
        return round((raw % track_length_m), 1)
    return 0.0


def _in_trigger_window(
    lap_distance_m: float,
    trigger_m: float,
    brake_start_m: float,
    track_length_m: float,
) -> bool:
    """Cek apakah lap_distance_m sudah masuk jendela [trigger_m, brake_start_m - 15 m]."""
    end_m = max(0.0, brake_start_m - 15.0)
    if trigger_m <= end_m:
        return trigger_m <= lap_distance_m <= end_m
    # Kasus wrap-around (mis. T1 dekat start/finish)
    if track_length_m > 0.0:
        return lap_distance_m >= trigger_m or lap_distance_m <= end_m
    return lap_distance_m <= end_m


def _min_battle_gap_s(state: LiveState) -> float | None:
    """Hitung jarak waktu (detik) terdekat ke mobil depan atau belakang memakai fungsi gap terpadu."""
    rg = state.player_race_gaps()
    gaps_s: list[float] = []
    if rg["gap_ahead_ms"] is not None and rg["gap_ahead_ms"] > 0:
        gaps_s.append(float(rg["gap_ahead_ms"]) / 1000.0)
    if rg["gap_behind_ms"] is not None and rg["gap_behind_ms"] > 0:
        gaps_s.append(float(rg["gap_behind_ms"]) / 1000.0)
    return min(gaps_s) if gaps_s else None


class CoachEngine:
    """Mesin Pelatih AI live: acuan best/ideal, delta live, metrik tikungan, aba-aba, & ringkasan lap."""

    def __init__(
        self,
        store: TelemetryStore,
        config: CoachConfig | None = None,
        voice_queue: VoiceQueue | None = None,
    ) -> None:
        self.store = store
        self.config = config or CoachConfig()
        self.voice_queue = voice_queue or VoiceQueue()

        self._session_uid: int = 0
        self._track_id: int = -1
        self._team_id: int | None = None
        self._formula: int | None = None
        self._current_lap_num: int = 0

        self.reference: ReferenceLap | None = None
        self._best_ms_without_trace: int | None = None
        self.corners: list[CornerDefinition] = []
        self.last_lap_metrics: list[CornerMetrics] = []
        self.last_lap_summary: list[CornerMetrics] = []
        self.last_analyzed_lap_number: int | None = None
        self.pending_cues: dict[int, CoachCue] = {}
        self.delivered_corners_in_lap: set[int] = set()
        self.cue_history: deque[CoachCue] = deque(maxlen=60)
        self.last_quiet_reason: str | None = None
        # Motion Ex traction tracking (lock-up roda depan & wheelspin roda belakang)
        self._lap_lockup_corners: set[int] = set()
        self._lap_wheelspin_corners: set[int] = set()
        self.lockup_count: int = 0
        self.wheelspin_count: int = 0
        self.last_traction_event: dict[str, Any] | None = None
        self._last_traction_frame: int = -1
        # Validasi acuan & konsistensi 2 lap (Bug 33)
        self._corner_loss_streak: dict[int, int] = {}
        self._lap_had_yellow_or_sc: bool = False
        self._lap_slipstream_frames: int = 0
        self._excluded_ref_laps: set[int] = set()
        self._current_tyre_compound: int | None = None
        self._exclude_lap1_in_session: bool = False

    def reset_session(self, session_uid: int = 0) -> None:
        self._session_uid = session_uid
        self._track_id = -1
        self._team_id = None
        self._formula = None
        self._current_lap_num = 0
        self.reference = None
        self._best_ms_without_trace = None
        self.corners = []
        self.last_lap_metrics = []
        self.last_lap_summary = []
        self.last_analyzed_lap_number = None
        self.pending_cues.clear()
        self.delivered_corners_in_lap.clear()
        self.last_quiet_reason = None
        self._lap_lockup_corners.clear()
        self._lap_wheelspin_corners.clear()
        self.lockup_count = 0
        self.wheelspin_count = 0
        self.last_traction_event = None
        self._last_traction_frame = -1
        self._corner_loss_streak.clear()
        self._lap_had_yellow_or_sc = False
        self._lap_slipstream_frames = 0
        self._excluded_ref_laps.clear()
        self._current_tyre_compound = None
        self._exclude_lap1_in_session = False

    def _find_corner_at_distance(self, lap_dist_m: float) -> CornerDefinition | None:
        for c in self.corners:
            if (c.brake_start_m - 30.0) <= lap_dist_m <= (c.exit_end_m + 60.0):
                return c
        return None

    def _detect_motion_ex_traction(self, state: LiveState) -> None:
        """Deteksi lock-up roda depan & wheelspin roda belakang dari Motion Ex (ID 13)."""
        mex = state.motion_ex
        player = state.player_car
        telem = player.telemetry
        lap = player.lap
        if mex is None or telem is None or lap is None or lap.pit_status != 0:
            return
        frame = mex.header.overall_frame_identifier
        if frame == self._last_traction_frame:
            return
        self._last_traction_frame = frame

        slip = mex.wheel_slip_ratio
        corner = self._find_corner_at_distance(float(lap.lap_distance))
        c_num = corner.corner_number if corner is not None else 0
        c_name = corner.name if corner is not None else "Track"

        # Lock-up: slip negatif besar di roda depan (FL/FR) saat pengereman
        front_min_slip = min(slip[WHEEL_FL], slip[WHEEL_FR])
        if (
            telem.brake >= 0.35
            and telem.speed >= 60
            and front_min_slip <= -self.config.lockup_slip_threshold
        ):
            self.lockup_count += 1
            if c_num > 0:
                self._lap_lockup_corners.add(c_num)
            self.last_traction_event = {
                "type": "lockup",
                "corner_number": c_num,
                "corner_name": c_name,
                "slip_ratio": round(float(front_min_slip), 3),
                "lap_num": lap.current_lap_num,
                "distance_m": round(float(lap.lap_distance), 1),
            }
            return

        # Wheelspin: slip positif besar di roda belakang (RL/RR) saat akselerasi
        rear_max_slip = max(slip[WHEEL_RL], slip[WHEEL_RR])
        if (
            telem.throttle >= 0.55
            and telem.speed >= 40
            and rear_max_slip >= self.config.wheelspin_slip_threshold
        ):
            self.wheelspin_count += 1
            if c_num > 0:
                self._lap_wheelspin_corners.add(c_num)
            self.last_traction_event = {
                "type": "wheelspin",
                "corner_number": c_num,
                "corner_name": c_name,
                "slip_ratio": round(float(rear_max_slip), 3),
                "lap_num": lap.current_lap_num,
                "distance_m": round(float(lap.lap_distance), 1),
            }

    def reload_corners(self, track_id: int) -> None:
        if track_id == self._track_id and track_id >= 0:
            self.corners = corners_for_track(self.store, track_id, self.reference)

    def refresh_reference(
        self,
        *,
        track_id: int,
        team_id: int | None = None,
        formula: int | None = None,
    ) -> ReferenceLap | None:
        if track_id < 0:
            return None
        ref = resolve_reference_lap(
            self.store,
            track_id=track_id,
            team_id=team_id,
            formula=formula,
            mode=self.config.reference,
            session_uid=self._session_uid if self._session_uid != 0 else None,
            tyre_compound=(
                self._current_tyre_compound
                if (self._current_tyre_compound is not None and self._current_tyre_compound > 0)
                else None
            ),
            exclude_lap1=bool(self._exclude_lap1_in_session),
            excluded_lap_numbers=set(self._excluded_ref_laps) if self._excluded_ref_laps else None,
        )
        self.reference = ref
        if ref is not None:
            self._ensure_corners(track_id, ref)
        return ref

    def _ensure_corners(self, track_id: int, ref: ReferenceLap) -> None:
        saved = corners_for_track(self.store, track_id, ref)
        if saved:
            self.corners = saved
            return
        detected = detect_corners(ref.trace)
        if detected:
            self.store.save_corners(track_id, [c.to_dict() for c in detected])
            self.corners = detected

    def update_config(
        self,
        *,
        enabled: bool | None = None,
        min_time_loss_s: float | None = None,
        cue_lead_m: float | None = None,
        quiet_gap_s: float | None = None,
        reference: str | None = None,
    ) -> None:
        if enabled is not None:
            self.config.enabled = bool(enabled)
        if min_time_loss_s is not None:
            self.config.min_time_loss_s = max(0.0, float(min_time_loss_s))
        if cue_lead_m is not None:
            self.config.cue_lead_m = max(30.0, float(cue_lead_m))
        if quiet_gap_s is not None:
            self.config.quiet_gap_s = max(0.0, float(quiet_gap_s))
        if reference is not None:
            self.config.reference = "ideal" if reference.lower() == "ideal" else "best"
            if self._track_id >= 0:
                self.refresh_reference(
                    track_id=self._track_id,
                    team_id=self._team_id,
                    formula=self._formula,
                )

    def quiet_reason(self, state: LiveState) -> str | None:
        """Kembalikan alasan diam jika pelatih tidak boleh berbicara saat ini, atau None."""
        if not self.config.enabled:
            return "disabled"
        if state.session.safety_car_status != 0:
            return "safety_car"
        if self.voice_queue.is_engineer_speaking:
            return "engineer_speaking"
        if getattr(self.voice_queue, "is_update_busy", False):
            return "engineer_update"
        player = state.player_car
        if player.lap is not None and player.lap.pit_status != 0:
            return "in_pit"
        gap_s = _min_battle_gap_s(state)
        if gap_s is not None and gap_s < self.config.quiet_gap_s:
            return "battle"
        return None

    def on_lap_completed(self, state: LiveState, lap: CompletedLap) -> list[CornerMetrics]:
        """Analisis lap yang baru selesai, perbarui ringkasan 3 tikungan terburuk, dan siapkan aba-aba."""
        self._track_id = lap.track_id
        self._team_id = lap.team_id
        self._formula = lap.formula

        # Catat apakah lap ini terkena bendera kuning/SC atau slipstream berat
        lap_compromised = self._lap_had_yellow_or_sc or (self._lap_slipstream_frames >= 60)
        is_race_multi = (
            state.session.session_type in (15, 16, 17)
            and state.session.num_active_cars > 1
            and self.config.exclude_race_lap1_reference
        )
        self._exclude_lap1_in_session = bool(is_race_multi)
        if lap.tyre_compound and lap.tyre_compound > 0:
            self._current_tyre_compound = int(lap.tyre_compound)
        if lap_compromised or lap.is_pit_lap:
            self._excluded_ref_laps.add(lap.lap_number)

        # Pastikan lap acuan sudah dimuat sebelum analisis (jika ada dari lap/sesi sebelumnya)
        prev_ref = self.reference
        if prev_ref is None and lap.track_id >= 0:
            prev_ref = self.refresh_reference(
                track_id=lap.track_id,
                team_id=lap.team_id,
                formula=lap.formula,
            )

        trace_ok = trace_is_complete(lap.trace, lap.lap_time_ms)
        # Waktu lap datang dari game, jadi tetap dihitung sebagai yang terbaik walau jejaknya tidak bisa menjadi acuan
        if (
            not trace_ok
            and lap.is_valid
            and lap.lap_time_ms > 0
            and not lap.is_pit_lap
            and (self._best_ms_without_trace is None or lap.lap_time_ms < self._best_ms_without_trace)
        ):
            self._best_ms_without_trace = lap.lap_time_ms

        metrics: list[CornerMetrics] = []
        self.pending_cues.clear()
        self.delivered_corners_in_lap.clear()

        min_streak = max(1, int(self.config.min_consistent_laps))
        skip_lap_for_cues = (
            not trace_ok
            or lap.is_pit_lap
            or lap_compromised
            or (is_race_multi and lap.lap_number <= 1)
        )

        if prev_ref is not None and not skip_lap_for_cues and len(lap.trace.distances) >= 20:
            if not self.corners:
                self._ensure_corners(lap.track_id, prev_ref)
            if self.corners:
                metrics = analyze_lap_corners(self.corners, lap.trace, prev_ref.trace)
                self.last_lap_metrics = metrics
                self.last_lap_summary = summarize_worst_corners(metrics, top_n=3)
                self.last_analyzed_lap_number = lap.lap_number

                track_len = float(state.session.track_length or prev_ref.trace.track_length_m or 0.0)
                corner_by_num = {c.corner_number: c for c in self.corners}
                for m in metrics:
                    had_lockup = m.corner_number in self._lap_lockup_corners
                    had_wheelspin = m.corner_number in self._lap_wheelspin_corners
                    sane = is_metric_sane_for_cue(m)
                    has_loss = sane and m.time_loss_s >= self.config.min_time_loss_s
                    if has_loss:
                        self._corner_loss_streak[m.corner_number] = (
                            self._corner_loss_streak.get(m.corner_number, 0) + 1
                        )
                    else:
                        self._corner_loss_streak[m.corner_number] = 0

                    consistent_loss = has_loss and self._corner_loss_streak[m.corner_number] >= min_streak
                    if consistent_loss or had_lockup or had_wheelspin:
                        c_def = corner_by_num.get(m.corner_number)
                        if c_def is None:
                            continue
                        reason, text = build_cue_text(
                            m,
                            had_lockup=had_lockup,
                            had_wheelspin=had_wheelspin,
                        )
                        trig = _compute_trigger_distance(
                            c_def.brake_start_m,
                            self.config.cue_lead_m,
                            track_len,
                        )
                        self.pending_cues[m.corner_number] = CoachCue(
                            corner_number=m.corner_number,
                            corner_name=m.name,
                            reason=reason,
                            time_loss_s=m.time_loss_s,
                            text=text,
                            trigger_distance_m=trig,
                            source_lap=lap.lap_number,
                        )

        self._lap_lockup_corners.clear()
        self._lap_wheelspin_corners.clear()
        self._lap_had_yellow_or_sc = False
        self._lap_slipstream_frames = 0

        # Perbarui acuan setelah lap ini tersimpan di DB (untuk lap berikutnya)
        if lap.track_id >= 0:
            self.refresh_reference(
                track_id=lap.track_id,
                team_id=lap.team_id,
                formula=lap.formula,
            )
            if self.reference is not None:
                state.best_lap_ms = min(self.reference.lap_time_ms, self._best_ms_without_trace or self.reference.lap_time_ms)

        return metrics

    def on_telemetry_tick(self, state: LiveState, *, session_reset: bool = False) -> CoachCue | None:
        """Perbarui delta live ke lap acuan dan kirim aba-aba saat mendekati tikungan bermasalah."""
        uid = state.session.session_uid
        if session_reset or (uid != 0 and self._session_uid != 0 and uid != self._session_uid):
            self.reset_session(uid)
        elif self._session_uid == 0 and uid != 0:
            self._session_uid = uid

        track_id = state.session.track_id
        player = state.player_car
        if track_id >= 0 and (track_id != self._track_id or self.reference is None):
            self._track_id = track_id
            self._team_id = player.team_id
            self._formula = state.session.formula
            self.refresh_reference(
                track_id=track_id,
                team_id=player.team_id,
                formula=state.session.formula,
            )

        lap = player.lap
        if lap is None or lap.current_lap_num < 1:
            return None

        if lap.current_lap_num != self._current_lap_num:
            self._current_lap_num = lap.current_lap_num
            self.delivered_corners_in_lap.clear()
            self._lap_had_yellow_or_sc = False
            self._lap_slipstream_frames = 0

        # Pantau bendera kuning / SC dan slipstream berat pada lap berjalan (Bug 33)
        if state.session.safety_car_status != 0 or (
            player.status is not None and player.status.vehicle_fia_flags == 3
        ):
            self._lap_had_yellow_or_sc = True
        if player.status is not None and player.status.visual_tyre_compound > 0:
            self._current_tyre_compound = int(player.status.visual_tyre_compound)
        if player.telemetry is not None and player.telemetry.speed >= 220:
            rg = state.player_race_gaps()
            ga = rg.get("gap_ahead_s")
            if ga is not None and 0.0 < float(ga) < 0.7:
                self._lap_slipstream_frames += 1

        # Deteksi lock-up & wheelspin dari Motion Ex (ID 13) jika tersedia
        self._detect_motion_ex_traction(state)

        # Hitung delta live berbasis jarak ke lap acuan (best atau ideal)
        if self.reference is not None and lap.lap_distance >= 0.0:
            ref_t = interpolate_time_at_distance(self.reference.trace, float(lap.lap_distance))
            if ref_t is not None:
                cur_t = float(lap.current_lap_time_in_ms) / 1000.0
                state.live_delta_s = round(cur_t - ref_t, 3)

        # Cek apakah kondisi diam
        q_reason = self.quiet_reason(state)
        self.last_quiet_reason = q_reason
        if q_reason is not None or not self.pending_cues or not self.corners:
            return None

        track_len = float(state.session.track_length or (self.reference.trace.track_length_m if self.reference else 0.0))
        lap_dist = float(lap.lap_distance)
        corner_by_num = {c.corner_number: c for c in self.corners}

        for c_num, cue in list(self.pending_cues.items()):
            if c_num in self.delivered_corners_in_lap:
                continue
            c_def = corner_by_num.get(c_num)
            if c_def is None:
                continue
            if _in_trigger_window(lap_dist, cue.trigger_distance_m, c_def.brake_start_m, track_len):
                cue.delivered_lap = lap.current_lap_num
                cue.delivered_at_session_time = round(float(state.session.session_time), 2)
                cue.delivered_at_distance_m = round(lap_dist, 1)
                self.delivered_corners_in_lap.add(c_num)
                self.cue_history.append(cue)
                self.voice_queue.enqueue(
                    VoicePriority.COACH,
                    "coach",
                    cue.text,
                    metadata={
                        "corner_number": cue.corner_number,
                        "corner_name": cue.corner_name,
                        "reason": cue.reason,
                        "time_loss_s": cue.time_loss_s,
                    },
                )
                return cue

        return None

    def snapshot(self) -> dict[str, Any]:
        """Kembalikan ringkasan status pelatih untuk WebSocket & REST API."""
        ref = self.reference
        recent_cues = [c.to_dict() for c in list(self.cue_history)[-20:][::-1]]
        return {
            "enabled": self.config.enabled,
            "reference_mode": self.config.reference,
            "min_time_loss_s": self.config.min_time_loss_s,
            "cue_lead_m": self.config.cue_lead_m,
            "quiet_gap_s": self.config.quiet_gap_s,
            "quiet_reason": self.last_quiet_reason,
            "track_id": self._track_id,
            "reference": {
                "mode": ref.mode,
                "lap_id": ref.lap_id,
                "lap_time_ms": ref.lap_time_ms,
                "source_lap_ids": ref.source_lap_ids,
            }
            if ref is not None
            else None,
            "corners": [c.to_dict() for c in self.corners],
            "last_analyzed_lap_number": self.last_analyzed_lap_number,
            "worst_corners": [m.to_dict() for m in self.last_lap_summary],
            "corner_metrics": [m.to_dict() for m in self.last_lap_metrics],
            "pending_cues": [c.to_dict() for c in self.pending_cues.values()],
            "last_cue": recent_cues[0] if recent_cues else None,
            "recent_cues": recent_cues,
            "traction": {
                "lockup_count": self.lockup_count,
                "wheelspin_count": self.wheelspin_count,
                "lap_lockup_corners": sorted(self._lap_lockup_corners),
                "lap_wheelspin_corners": sorted(self._lap_wheelspin_corners),
                "last_event": self.last_traction_event,
            },
            "voice_queue": self.voice_queue.recent(limit=15),
        }


__all__ = ["CoachCue", "CoachEngine", "build_cue_text"]
