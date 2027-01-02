"""Penyimpanan SQLite (sessions, laps, lap_traces, events, corners) dan API internal."""

from __future__ import annotations

import json
import sqlite3
import struct
import threading
import zlib
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any

from app.store.traces import ResampledTrace, compress_trace, decompress_trace, trace_is_complete

if TYPE_CHECKING:
    from app.state.lap_tracker import CompletedLap
    from app.state.live_state import RecordedEvent, SessionState


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _uid_str(session_uid: int | str) -> str:
    return str(session_uid)


class TelemetryStore:
    """Wrapper SQLite sinkron/thread-safe untuk menyimpan sesi, lap, jejak terkompresi, event, dan tikungan."""

    def __init__(self, db_path: Path | str = "telemetry.db") -> None:
        self.db_path = Path(db_path)
        self._lock = threading.RLock()
        self._conn: sqlite3.Connection | None = None
        self._trace_complete: dict[int, bool] = {}

    def init_db(self) -> None:
        with self._lock:
            if self._conn is not None:
                return
            if str(self.db_path) != ":memory:":
                self.db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    session_uid TEXT PRIMARY KEY,
                    packet_format INTEGER NOT NULL,
                    track_id INTEGER NOT NULL,
                    session_type INTEGER NOT NULL,
                    formula INTEGER NOT NULL,
                    track_length INTEGER NOT NULL,
                    total_laps INTEGER NOT NULL,
                    weather INTEGER NOT NULL,
                    track_temperature INTEGER NOT NULL,
                    air_temperature INTEGER NOT NULL,
                    started_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS laps (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_uid TEXT NOT NULL,
                    lap_number INTEGER NOT NULL,
                    car_index INTEGER NOT NULL,
                    track_id INTEGER NOT NULL,
                    team_id INTEGER NOT NULL,
                    formula INTEGER NOT NULL,
                    lap_time_ms INTEGER NOT NULL,
                    sector1_ms INTEGER NOT NULL,
                    sector2_ms INTEGER NOT NULL,
                    sector3_ms INTEGER NOT NULL,
                    is_valid INTEGER NOT NULL,
                    is_pit_lap INTEGER NOT NULL,
                    tyre_compound INTEGER NOT NULL,
                    tyre_age_laps INTEGER NOT NULL,
                    fuel_start_kg REAL NOT NULL,
                    fuel_end_kg REAL NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(session_uid, lap_number, car_index)
                );

                CREATE TABLE IF NOT EXISTS lap_traces (
                    lap_id INTEGER PRIMARY KEY REFERENCES laps(id) ON DELETE CASCADE,
                    step_m REAL NOT NULL,
                    num_points INTEGER NOT NULL,
                    data_blob BLOB NOT NULL
                );

                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_uid TEXT NOT NULL,
                    session_time REAL NOT NULL,
                    frame_identifier INTEGER NOT NULL,
                    code TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    details_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS corners (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    track_id INTEGER NOT NULL,
                    corner_number INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    brake_start_m REAL NOT NULL,
                    apex_m REAL NOT NULL,
                    throttle_on_m REAL NOT NULL,
                    exit_end_m REAL NOT NULL,
                    UNIQUE(track_id, corner_number)
                );

                CREATE INDEX IF NOT EXISTS idx_laps_best
                    ON laps(track_id, team_id, is_valid, lap_time_ms);
                CREATE INDEX IF NOT EXISTS idx_laps_session
                    ON laps(session_uid, lap_number);
                CREATE INDEX IF NOT EXISTS idx_events_session
                    ON events(session_uid, id);
                """
            )
            conn.commit()
            self._conn = conn

    def _require_conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self.init_db()
        assert self._conn is not None
        return self._conn

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    def upsert_session(self, session: SessionState) -> None:
        if session.session_uid == 0:
            return
        now = _utc_now_iso()
        uid = _uid_str(session.session_uid)
        with self._lock:
            conn = self._require_conn()
            with conn:
                conn.execute(
                    """
                    INSERT INTO sessions (
                        session_uid, packet_format, track_id, session_type, formula,
                        track_length, total_laps, weather, track_temperature, air_temperature,
                        started_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(session_uid) DO UPDATE SET
                        packet_format = excluded.packet_format,
                        track_id = CASE WHEN excluded.track_id >= 0 THEN excluded.track_id ELSE sessions.track_id END,
                        session_type = CASE WHEN excluded.session_type > 0 THEN excluded.session_type ELSE sessions.session_type END,
                        formula = excluded.formula,
                        track_length = CASE WHEN excluded.track_length > 0 THEN excluded.track_length ELSE sessions.track_length END,
                        total_laps = CASE WHEN excluded.total_laps > 0 THEN excluded.total_laps ELSE sessions.total_laps END,
                        weather = excluded.weather,
                        track_temperature = excluded.track_temperature,
                        air_temperature = excluded.air_temperature,
                        updated_at = excluded.updated_at
                    """,
                    (
                        uid,
                        session.packet_format,
                        session.track_id,
                        session.session_type,
                        session.formula,
                        session.track_length,
                        session.total_laps,
                        session.weather,
                        session.track_temperature,
                        session.air_temperature,
                        now,
                        now,
                    ),
                )

    def save_lap(self, lap: CompletedLap) -> int:
        now = _utc_now_iso()
        uid = _uid_str(lap.session_uid)
        blob = compress_trace(lap.trace)
        num_points = len(lap.trace.distances)
        with self._lock:
            conn = self._require_conn()
            with conn:
                row = conn.execute(
                    """
                    INSERT INTO laps (
                        session_uid, lap_number, car_index, track_id, team_id, formula,
                        lap_time_ms, sector1_ms, sector2_ms, sector3_ms,
                        is_valid, is_pit_lap, tyre_compound, tyre_age_laps,
                        fuel_start_kg, fuel_end_kg, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(session_uid, lap_number, car_index) DO UPDATE SET
                        track_id = excluded.track_id,
                        team_id = excluded.team_id,
                        formula = excluded.formula,
                        lap_time_ms = excluded.lap_time_ms,
                        sector1_ms = excluded.sector1_ms,
                        sector2_ms = excluded.sector2_ms,
                        sector3_ms = excluded.sector3_ms,
                        is_valid = excluded.is_valid,
                        is_pit_lap = excluded.is_pit_lap,
                        tyre_compound = excluded.tyre_compound,
                        tyre_age_laps = excluded.tyre_age_laps,
                        fuel_start_kg = excluded.fuel_start_kg,
                        fuel_end_kg = excluded.fuel_end_kg
                    RETURNING id
                    """,
                    (
                        uid,
                        lap.lap_number,
                        lap.car_index,
                        lap.track_id,
                        lap.team_id,
                        lap.formula,
                        lap.lap_time_ms,
                        lap.sector1_ms,
                        lap.sector2_ms,
                        lap.sector3_ms,
                        1 if lap.is_valid else 0,
                        1 if lap.is_pit_lap else 0,
                        lap.tyre_compound,
                        lap.tyre_age_laps,
                        lap.fuel_start_kg,
                        lap.fuel_end_kg,
                        now,
                    ),
                ).fetchone()
                lap_id = int(row["id"])
                conn.execute(
                    """
                    INSERT INTO lap_traces (lap_id, step_m, num_points, data_blob)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(lap_id) DO UPDATE SET
                        step_m = excluded.step_m,
                        num_points = excluded.num_points,
                        data_blob = excluded.data_blob
                    """,
                    (lap_id, lap.trace.step_m, num_points, sqlite3.Binary(blob)),
                )
            self._trace_complete.pop(lap_id, None)
        return lap_id

    def save_event(self, event: RecordedEvent) -> int:
        now = _utc_now_iso()
        uid = _uid_str(event.session_uid)
        details_json = json.dumps(event.details, ensure_ascii=False)
        with self._lock:
            conn = self._require_conn()
            with conn:
                cur = conn.execute(
                    """
                    INSERT INTO events (
                        session_uid, session_time, frame_identifier,
                        code, summary, details_json, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        uid,
                        event.session_time,
                        event.frame_identifier,
                        event.code,
                        event.summary,
                        details_json,
                        now,
                    ),
                )
                return int(cur.lastrowid or 0)

    def list_sessions(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._require_conn()
            rows = conn.execute(
                """
                SELECT
                    s.*,
                    COUNT(l.id) AS lap_count,
                    MIN(CASE WHEN l.is_valid = 1 AND l.lap_time_ms > 0 THEN l.lap_time_ms END) AS best_lap_ms
                FROM sessions s
                LEFT JOIN laps l ON l.session_uid = s.session_uid
                GROUP BY s.session_uid
                ORDER BY s.updated_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_session(self, session_uid: int | str) -> dict[str, Any] | None:
        uid = _uid_str(session_uid)
        with self._lock:
            conn = self._require_conn()
            row = conn.execute(
                """
                SELECT
                    s.*,
                    COUNT(l.id) AS lap_count,
                    MIN(CASE WHEN l.is_valid = 1 AND l.lap_time_ms > 0 THEN l.lap_time_ms END) AS best_lap_ms
                FROM sessions s
                LEFT JOIN laps l ON l.session_uid = s.session_uid
                WHERE s.session_uid = ?
                GROUP BY s.session_uid
                """,
                (uid,),
            ).fetchone()
        return dict(row) if row is not None else None

    def list_laps(
        self,
        session_uid: int | str | None = None,
        track_id: int | None = None,
        team_id: int | None = None,
        valid_only: bool = False,
        with_trace: bool = False,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if session_uid is not None:
            clauses.append("session_uid = ?")
            params.append(_uid_str(session_uid))
        if track_id is not None:
            clauses.append("track_id = ?")
            params.append(track_id)
        if team_id is not None:
            clauses.append("team_id = ?")
            params.append(team_id)
        if valid_only:
            clauses.append("is_valid = 1 AND lap_time_ms > 0")

        where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        sql = f"SELECT * FROM laps {where} ORDER BY created_at ASC, lap_number ASC"
        with self._lock:
            conn = self._require_conn()
            rows = conn.execute(sql, params).fetchall()
        out = [dict(r) for r in rows]
        if with_trace:
            for lap in out:
                lap["trace_complete"] = self.lap_trace_complete(int(lap["id"]))
        return out

    def get_lap(self, lap_id: int) -> dict[str, Any] | None:
        with self._lock:
            conn = self._require_conn()
            row = conn.execute("SELECT * FROM laps WHERE id = ?", (lap_id,)).fetchone()
        return dict(row) if row is not None else None

    def get_best_lap(
        self,
        track_id: int,
        team_id: int | None = None,
        formula: int | None = None,
    ) -> dict[str, Any] | None:
        clauses = ["track_id = ?", "is_valid = 1", "lap_time_ms > 0"]
        params: list[Any] = [track_id]
        if team_id is not None:
            clauses.append("team_id = ?")
            params.append(team_id)
        if formula is not None:
            clauses.append("formula = ?")
            params.append(formula)
        sql = (
            f"SELECT * FROM laps WHERE {' AND '.join(clauses)} "
            "ORDER BY lap_time_ms ASC LIMIT 1"
        )
        with self._lock:
            conn = self._require_conn()
            row = conn.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    def get_lap_trace(self, lap_id: int) -> ResampledTrace | None:
        with self._lock:
            conn = self._require_conn()
            row = conn.execute(
                "SELECT data_blob FROM lap_traces WHERE lap_id = ?",
                (lap_id,),
            ).fetchone()
        if row is None:
            return None
        return decompress_trace(bytes(row["data_blob"]))

    def lap_trace_complete(self, lap_id: int) -> bool:
        """Apakah jejak lap ini utuh. Dihitung dari data yang tersimpan, jadi berlaku juga untuk lap lama."""
        known = self._trace_complete.get(lap_id)
        if known is None:
            lap = self.get_lap(lap_id)
            try:
                trace = self.get_lap_trace(lap_id)
            except (ValueError, struct.error, zlib.error):
                trace = None
            known = lap is not None and trace is not None and trace_is_complete(trace, int(lap["lap_time_ms"]))
            if lap is not None:
                self._trace_complete[lap_id] = known
        return known

    def list_events(self, session_uid: int | str, limit: int = 200) -> list[dict[str, Any]]:
        uid = _uid_str(session_uid)
        with self._lock:
            conn = self._require_conn()
            rows = conn.execute(
                """
                SELECT id, session_uid, session_time, frame_identifier, code, summary, details_json, created_at
                FROM events
                WHERE session_uid = ?
                ORDER BY id ASC
                LIMIT ?
                """,
                (uid, limit),
            ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            try:
                d["details"] = json.loads(d.pop("details_json"))
            except json.JSONDecodeError:
                d["details"] = {}
            out.append(d)
        return out

    def save_corners(self, track_id: int, corners: Sequence[dict[str, Any]]) -> None:
        with self._lock:
            conn = self._require_conn()
            with conn:
                conn.execute("DELETE FROM corners WHERE track_id = ?", (track_id,))
                for c in corners:
                    conn.execute(
                        """
                        INSERT INTO corners (
                            track_id, corner_number, name,
                            brake_start_m, apex_m, throttle_on_m, exit_end_m
                        )
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            track_id,
                            int(c["corner_number"]),
                            str(c.get("name", f"T{c['corner_number']}")),
                            float(c["brake_start_m"]),
                            float(c["apex_m"]),
                            float(c["throttle_on_m"]),
                            float(c["exit_end_m"]),
                        ),
                    )

    def get_corners(self, track_id: int) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._require_conn()
            rows = conn.execute(
                "SELECT * FROM corners WHERE track_id = ? ORDER BY corner_number ASC",
                (track_id,),
            ).fetchall()
        return [dict(r) for r in rows]


__all__ = ["TelemetryStore"]
