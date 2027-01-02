"""Pelacak lap, validitas, flashback, status pit, serta akumulator jejak per lap."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.parser.dispatcher import ParsedPacket, UnparsedPacket
from app.parser.packets import (
    FlashbackDetails,
    PacketCarTelemetryData,
    PacketEventData,
    PacketLapData,
    PacketMotionData,
)
from app.state.live_state import LiveState
from app.store.traces import (
    COMPLETE_GAP_M,
    RawTraceSample,
    ResampledTrace,
    interpolate_time_at_distance,
    resample_trace,
    trace_is_complete,
)


@dataclass(slots=True)
class CompletedLap:
    session_uid: int
    lap_number: int
    lap_time_ms: int
    sector1_ms: int
    sector2_ms: int
    sector3_ms: int
    is_valid: bool
    is_pit_lap: bool
    tyre_compound: int
    tyre_age_laps: int
    fuel_start_kg: float
    fuel_end_kg: float
    track_id: int
    team_id: int
    formula: int
    car_index: int
    trace: ResampledTrace


@dataclass(slots=True, frozen=True)
class PitTransition:
    kind: Literal["pit_enter", "pit_exit"]
    lap_number: int
    session_time: float
    pit_lane_time_ms: int
    pit_stop_time_ms: int
    num_pit_stops: int


@dataclass(slots=True, frozen=True)
class FlashbackTransition:
    session_time: float
    target_frame_id: int
    target_session_time: float
    samples_discarded: int


@dataclass(slots=True)
class TrackerUpdate:
    completed_lap: CompletedLap | None = None
    pit_event: PitTransition | None = None
    flashback: FlashbackTransition | None = None


def _downsample_outline(xs: list[float], zs: list[float], max_points: int = 180) -> list[tuple[float, float]]:
    n = len(xs)
    if n == 0:
        return []
    if n <= max_points:
        return [(round(xs[i], 1), round(zs[i], 1)) for i in range(n)]
    step = n / max_points
    out: list[tuple[float, float]] = []
    for k in range(max_points):
        idx = min(n - 1, int(k * step))
        out.append((round(xs[idx], 1), round(zs[idx], 1)))
    return out


class LapTracker:
    """Melacak transisi lap pemain, lap valid/invalid, flashback, pit, dan jejak 2 m."""

    def __init__(self, resample_m: float = 2.0) -> None:
        self.resample_m = float(resample_m)
        self._session_uid: int = 0
        self._current_lap_num: int = 0
        self._current_lap_invalid: bool = False
        self._current_lap_had_pit: bool = False
        self._last_pit_status: int = 0
        self._last_current_lap_ms: int = 0
        self._sector1_ms: int = 0
        self._sector2_ms: int = 0
        self._fuel_start_kg: float = 0.0
        self._last_frame_id: int = 0
        self._last_overall_frame_id: int = 0
        self._raw_samples: list[RawTraceSample] = []
        self._previous_lap: tuple[int, list[RawTraceSample], bool, float] | None = None
        self._reference_trace: ResampledTrace | None = None
        self._reference_lap_time_ms: int | None = None
        self._best_lap_time_ms: int | None = None
        self._outline_rank: int = 0

    def reset(self, session_uid: int = 0) -> None:
        self._session_uid = session_uid
        self._current_lap_num = 0
        self._current_lap_invalid = False
        self._current_lap_had_pit = False
        self._last_pit_status = 0
        self._last_current_lap_ms = 0
        self._sector1_ms = 0
        self._sector2_ms = 0
        self._fuel_start_kg = 0.0
        self._last_frame_id = 0
        self._last_overall_frame_id = 0
        self._raw_samples = []
        self._previous_lap = None
        self._reference_trace = None
        self._reference_lap_time_ms = None
        self._best_lap_time_ms = None
        self._outline_rank = 0

    def _discard_samples_after(self, target_frame_id: int, target_session_time: float | None = None) -> int:
        before = len(self._raw_samples)
        if target_session_time is not None:
            self._raw_samples = [
                s
                for s in self._raw_samples
                if s.frame_id <= target_frame_id and s.session_time <= target_session_time + 1e-3
            ]
        else:
            self._raw_samples = [s for s in self._raw_samples if s.frame_id <= target_frame_id]
        return before - len(self._raw_samples)

    def _record_frame_sample(self, state: LiveState, frame_id: int, session_time: float) -> None:
        player = state.player_car
        lap = player.lap
        telem = player.telemetry
        if lap is None or telem is None:
            return
        if lap.current_lap_num < 1 or lap.lap_distance < 0.0:
            return

        motion = player.motion
        sample = RawTraceSample(
            lap_distance=float(lap.lap_distance),
            lap_time_s=float(lap.current_lap_time_in_ms) / 1000.0,
            speed=float(telem.speed),
            throttle=float(telem.throttle),
            brake=float(telem.brake),
            steer=float(telem.steer),
            gear=int(telem.gear),
            rpm=int(telem.engine_rpm),
            x=float(motion.world_position_x) if motion is not None else 0.0,
            z=float(motion.world_position_z) if motion is not None else 0.0,
            frame_id=frame_id,
            session_time=float(session_time),
        )
        if self._raw_samples and self._raw_samples[-1].frame_id == frame_id:
            self._raw_samples[-1] = sample
        else:
            self._raw_samples.append(sample)

        if self._reference_trace is not None:
            ref_t = interpolate_time_at_distance(self._reference_trace, sample.lap_distance)
            state.live_delta_s = round(sample.lap_time_s - ref_t, 3) if ref_t is not None else None
        else:
            state.live_delta_s = None

    def process(
        self,
        state: LiveState,
        packet: ParsedPacket,
        *,
        session_reset: bool = False,
    ) -> TrackerUpdate:
        """Proses paket sesudah state.update(packet) untuk melacak lap, pit, flashback, dan jejak."""
        update = TrackerUpdate()
        if isinstance(packet, UnparsedPacket):
            return update

        header = packet.header
        if session_reset or (
            header.session_uid != 0
            and self._session_uid != 0
            and header.session_uid != self._session_uid
        ):
            self.reset(session_uid=header.session_uid)
        elif self._session_uid == 0 and header.session_uid != 0:
            self._session_uid = header.session_uid

        # 1. Deteksi flashback eksplisit (event FLBK)
        if isinstance(packet, PacketEventData) and packet.event_string_code == "FLBK":
            if isinstance(packet.details, FlashbackDetails):
                target_frame = packet.details.flashback_frame_identifier
                target_time = packet.details.flashback_session_time
                discarded = self._discard_samples_after(target_frame, target_time)
                self._last_frame_id = target_frame
                self._last_overall_frame_id = max(self._last_overall_frame_id, header.overall_frame_identifier)
                update.flashback = FlashbackTransition(
                    session_time=header.session_time,
                    target_frame_id=target_frame,
                    target_session_time=target_time,
                    samples_discarded=discarded,
                )
                return update

        # 2. Deteksi flashback implisit (frame_identifier mundur sementara overall_frame_identifier maju)
        if (
            self._last_frame_id > 0
            and header.frame_identifier < self._last_frame_id
            and header.overall_frame_identifier >= self._last_overall_frame_id
        ):
            discarded = self._discard_samples_after(header.frame_identifier)
            update.flashback = FlashbackTransition(
                session_time=header.session_time,
                target_frame_id=header.frame_identifier,
                target_session_time=header.session_time,
                samples_discarded=discarded,
            )

        self._last_frame_id = header.frame_identifier
        self._last_overall_frame_id = max(self._last_overall_frame_id, header.overall_frame_identifier)

        player = state.player_car
        current_fuel = player.status.fuel_in_tank if player.status is not None else 0.0

        # 3. Pelacakan lap & pit pada PacketLapData
        if isinstance(packet, PacketLapData) and player.lap is not None:
            lap = player.lap
            if self._current_lap_num == 0 and lap.current_lap_num >= 1:
                self._current_lap_num = lap.current_lap_num
                self._current_lap_invalid = lap.current_lap_invalid != 0
                self._current_lap_had_pit = lap.pit_status != 0
                self._last_pit_status = lap.pit_status
                self._fuel_start_kg = current_fuel
            elif lap.current_lap_num > self._current_lap_num and self._current_lap_num >= 1:
                # Pastikan sampel frame lintas garis tidak masuk ke akhir lap sebelumnya
                self._raw_samples = [
                    s for s in self._raw_samples if s.frame_id != header.frame_identifier
                ]
                trace = resample_trace(
                    self._raw_samples,
                    step_m=self.resample_m,
                    track_length_m=state.session.track_length or None,
                )
                lap_time_ms = lap.last_lap_time_in_ms or self._last_current_lap_ms
                s1 = self._sector1_ms
                s2 = self._sector2_ms
                s3 = max(0, lap_time_ms - s1 - s2) if (s1 > 0 and s2 > 0 and lap_time_ms > s1 + s2) else 0
                is_valid = (not self._current_lap_invalid) and lap_time_ms > 0

                tyre_compound = player.status.visual_tyre_compound if player.status is not None else 0
                tyre_age = player.status.tyres_age_laps if player.status is not None else 0

                completed = CompletedLap(
                    session_uid=state.session.session_uid,
                    lap_number=self._current_lap_num,
                    lap_time_ms=lap_time_ms,
                    sector1_ms=s1,
                    sector2_ms=s2,
                    sector3_ms=s3,
                    is_valid=is_valid,
                    is_pit_lap=self._current_lap_had_pit,
                    tyre_compound=tyre_compound,
                    tyre_age_laps=tyre_age,
                    fuel_start_kg=self._fuel_start_kg,
                    fuel_end_kg=current_fuel,
                    track_id=state.session.track_id,
                    team_id=player.team_id,
                    formula=state.session.formula,
                    car_index=player.car_index,
                    trace=trace,
                )
                update.completed_lap = completed

                if is_valid and (self._best_lap_time_ms is None or lap_time_ms < self._best_lap_time_ms):
                    self._best_lap_time_ms = lap_time_ms
                    state.best_lap_ms = lap_time_ms

                # Jejak separuh, misalnya karena aplikasi dibuka di tengah lap, hanya menyumbang waktunya.
                if trace_is_complete(trace, lap_time_ms):
                    if is_valid and (
                        self._reference_lap_time_ms is None or lap_time_ms < self._reference_lap_time_ms
                    ):
                        self._reference_lap_time_ms = lap_time_ms
                        self._reference_trace = trace
                    # Bentuknya hanya diganti oleh yang lebih baik, jadi tidak berubah-ubah tiap lap.
                    rank = 1 if (self._current_lap_had_pit or not is_valid) else 2 if trace.distances[0] > COMPLETE_GAP_M else 3
                    titik = [(x, z) for x, z in zip(trace.x, trace.z, strict=True) if x or z]
                    if rank > self._outline_rank and len(titik) >= 20:
                        self._outline_rank = rank
                        state.track_outline = _downsample_outline([p[0] for p in titik], [p[1] for p in titik])

                # Reset untuk lap baru; lap lama disimpan karena flashback bisa kembali melewati garis start
                self._previous_lap = (self._current_lap_num, self._raw_samples, self._current_lap_had_pit, self._fuel_start_kg)
                self._raw_samples = []
                self._current_lap_num = lap.current_lap_num
                self._current_lap_invalid = lap.current_lap_invalid != 0
                self._current_lap_had_pit = lap.pit_status != 0
                self._last_current_lap_ms = lap.current_lap_time_in_ms
                self._sector1_ms = 0
                self._sector2_ms = 0
                self._fuel_start_kg = current_fuel
            elif 1 <= lap.current_lap_num < self._current_lap_num:
                # Flashback memundurkan nomor lap
                self._current_lap_num = lap.current_lap_num
                self._current_lap_invalid = lap.current_lap_invalid != 0
                self._current_lap_had_pit = lap.pit_status != 0
                self._raw_samples = []
                if self._previous_lap is not None and self._previous_lap[0] == lap.current_lap_num:
                    _, samples, had_pit, self._fuel_start_kg = self._previous_lap
                    self._raw_samples = [s for s in samples if s.frame_id < header.frame_identifier]
                    self._current_lap_had_pit = had_pit or lap.pit_status != 0
                self._previous_lap = None

            # Deteksi transisi masuk / keluar pit
            prev_pit = self._last_pit_status
            cur_pit = lap.pit_status
            if prev_pit == 0 and cur_pit != 0:
                update.pit_event = PitTransition(
                    kind="pit_enter",
                    lap_number=lap.current_lap_num,
                    session_time=header.session_time,
                    pit_lane_time_ms=lap.pit_lane_time_in_lane_in_ms,
                    pit_stop_time_ms=lap.pit_stop_timer_in_ms,
                    num_pit_stops=lap.num_pit_stops,
                )
            elif prev_pit != 0 and cur_pit == 0:
                update.pit_event = PitTransition(
                    kind="pit_exit",
                    lap_number=lap.current_lap_num,
                    session_time=header.session_time,
                    pit_lane_time_ms=lap.pit_lane_time_in_lane_in_ms,
                    pit_stop_time_ms=lap.pit_stop_timer_in_ms,
                    num_pit_stops=lap.num_pit_stops,
                )
            self._last_pit_status = cur_pit

            if lap.pit_status != 0:
                self._current_lap_had_pit = True
            if lap.current_lap_invalid != 0:
                self._current_lap_invalid = True

            s1_cur = player.sector1_ms
            s2_cur = player.sector2_ms
            if s1_cur > 0:
                self._sector1_ms = s1_cur
            if s2_cur > 0:
                self._sector2_ms = s2_cur
            if lap.current_lap_time_in_ms > 0:
                self._last_current_lap_ms = lap.current_lap_time_in_ms

        if self._fuel_start_kg == 0.0 and current_fuel > 0.0:
            self._fuel_start_kg = current_fuel

        if isinstance(packet, (PacketMotionData, PacketLapData, PacketCarTelemetryData)):
            self._record_frame_sample(state, header.frame_identifier, header.session_time)

        return update


__all__ = [
    "CompletedLap",
    "FlashbackTransition",
    "LapTracker",
    "PitTransition",
    "TrackerUpdate",
]
