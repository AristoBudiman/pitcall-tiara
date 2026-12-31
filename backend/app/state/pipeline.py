"""Orkestrasi pipeline telemetri: PacketDispatcher -> LiveState -> LapTracker -> TelemetryStore."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from app.config import SwapMode
from app.parser.dispatcher import PacketDispatcher
from app.parser.packets import PacketEventData, PacketSessionData
from app.state.lap_tracker import LapTracker, TrackerUpdate
from app.state.live_state import LiveState
from app.store.db import TelemetryStore

if TYPE_CHECKING:
    from app.coach.cues import CoachEngine
    from app.engineer.alerts import AutoRadioEngine


class TelemetryPipeline:
    """Menggabungkan parser, state engine, pelacak lap, pelatih AI, radio otomatis, dan penyimpanan SQLite."""

    def __init__(
        self,
        *,
        expected_format: int | None = 2025,
        lapdata_swap_status_grid: SwapMode = "auto",
        resample_m: float = 2.0,
        store: TelemetryStore | None = None,
        coach: CoachEngine | None = None,
        alerts: AutoRadioEngine | None = None,
        on_session_change: Callable[[int], None] | None = None,
    ) -> None:
        self.dispatcher = PacketDispatcher(
            expected_format=expected_format,
            lapdata_swap_status_grid=lapdata_swap_status_grid,
        )
        self.state = LiveState(packet_format=expected_format or 2025)
        self.tracker = LapTracker(resample_m=resample_m)
        self.store = store
        self.coach = coach
        self.alerts = alerts
        self.on_session_change = on_session_change
        self._persisted_session_uids: set[int] = set()

    def ingest_raw(
        self,
        data: bytes | memoryview,
        timestamp_ns: int | None = None,
    ) -> TrackerUpdate | None:
        """Urai satu paket mentah UDP, perbarui state, tracker, pelatih AI, dan simpan ke DB jika tersedia."""
        packet = self.dispatcher.dispatch(data)
        if packet is None:
            return None

        session_changed = self.state.update(packet, timestamp_ns=timestamp_ns)
        if session_changed and self.on_session_change is not None and self.state.session.session_uid != 0:
            self.on_session_change(self.state.session.session_uid)
        update = self.tracker.process(self.state, packet, session_reset=session_changed)

        if self.store is not None and self.state.session.session_uid != 0:
            uid = self.state.session.session_uid
            if (
                session_changed
                or uid not in self._persisted_session_uids
                or isinstance(packet, PacketSessionData)
            ):
                self.store.upsert_session(self.state.session)
                self._persisted_session_uids.add(uid)

            if isinstance(packet, PacketEventData) and self.state.last_event is not None:
                self.store.save_event(self.state.last_event)

            if update.completed_lap is not None:
                self.store.upsert_session(self.state.session)
                self.store.save_lap(update.completed_lap)

        if self.coach is not None:
            if update.completed_lap is not None:
                self.coach.on_lap_completed(self.state, update.completed_lap)
            self.coach.on_telemetry_tick(self.state, session_reset=session_changed)

        if self.alerts is not None:
            self.alerts.process(self.state, packet=packet, session_reset=session_changed)

        return update


__all__ = ["TelemetryPipeline"]
