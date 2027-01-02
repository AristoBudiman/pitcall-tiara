"""Endpoint REST FastAPI untuk konfigurasi, live snapshot, sesi, lap, dan jejak."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.api.ws import build_live_snapshot
from app.coach.corners import CornerDefinition, detect_corners
from app.coach.cues import CoachEngine
from app.coach.metrics import analyze_lap_corners, summarize_worst_corners
from app.coach.reference import corners_for_track, resolve_reference_lap
from app.config import AppConfig, SwapMode, UdpConfig, save_config
from app.state.live_state import LiveState
from app.store.db import TelemetryStore
from app.store.traces import compare_traces
from app.udp.forwarder import parse_target

router = APIRouter(prefix="/api")


def _get_store(request: Request) -> TelemetryStore:
    return request.app.state.store  # type: ignore[no-any-return]


def _get_state(request: Request) -> LiveState:
    return request.app.state.live_state  # type: ignore[no-any-return]


def _get_config(request: Request) -> AppConfig:
    return request.app.state.config  # type: ignore[no-any-return]


def _get_coach(request: Request) -> CoachEngine:
    return request.app.state.coach  # type: ignore[no-any-return]


@router.get("/health")
def get_health(request: Request) -> dict[str, Any]:
    state = _get_state(request)
    return {
        "status": "ok",
        "packets_processed": state.packets_processed,
        "session_uid": str(state.session.session_uid),
    }


@router.get("/live")
def get_live(request: Request) -> dict[str, Any]:
    return build_live_snapshot(
        _get_state(request),
        coach=getattr(request.app.state, "coach", None),
        alerts=getattr(request.app.state, "alerts", None),
        voice_service=getattr(request.app.state, "voice_service", None),
    )


@router.get("/config/thresholds")
def get_thresholds(request: Request) -> dict[str, Any]:
    cfg = _get_config(request)
    return {
        **asdict(cfg.alerts),
        "steering_lock_deg": int(cfg.dashboard.steering_lock_deg),
    }


@router.get("/sessions")
def list_sessions(
    request: Request,
    limit: int = Query(default=50, ge=1, le=500),
) -> list[dict[str, Any]]:
    return _get_store(request).list_sessions(limit=limit)


@router.get("/sessions/{session_uid}")
def get_session_detail(request: Request, session_uid: str) -> dict[str, Any]:
    store = _get_store(request)
    sess = store.get_session(session_uid)
    if sess is None:
        raise HTTPException(status_code=404, detail=f"Sesi {session_uid} tidak ditemukan")
    return {
        "session": sess,
        "laps": store.list_laps(session_uid=session_uid),
        "events": store.list_events(session_uid=session_uid),
    }


@router.get("/laps")
def list_laps(
    request: Request,
    session_uid: str | None = None,
    track_id: int | None = None,
    team_id: int | None = None,
    valid_only: bool = False,
    with_trace: bool = False,
) -> list[dict[str, Any]]:
    return _get_store(request).list_laps(
        session_uid=session_uid,
        track_id=track_id,
        team_id=team_id,
        valid_only=valid_only,
        with_trace=with_trace,
    )


@router.get("/laps/best")
def get_best_lap(
    request: Request,
    track_id: int = Query(...),
    team_id: int | None = None,
    formula: int | None = None,
) -> dict[str, Any]:
    best = _get_store(request).get_best_lap(track_id=track_id, team_id=team_id, formula=formula)
    if best is None:
        raise HTTPException(status_code=404, detail="Lap terbaik tidak ditemukan")
    return best


@router.get("/laps/compare")
def compare_laps(
    request: Request,
    lap_a: int = Query(..., description="ID lap acuan (A)"),
    lap_b: int = Query(..., description="ID lap pembanding (B)"),
    mini_sector_m: float = Query(default=75.0, ge=25.0, le=300.0),
) -> dict[str, Any]:
    store = _get_store(request)
    meta_a = store.get_lap(lap_a)
    meta_b = store.get_lap(lap_b)
    for meta in (meta_a, meta_b):
        if meta is not None:
            meta["trace_complete"] = store.lap_trace_complete(int(meta["id"]))
    if meta_a is None:
        raise HTTPException(status_code=404, detail=f"Lap A ({lap_a}) tidak ditemukan")
    if meta_b is None:
        raise HTTPException(status_code=404, detail=f"Lap B ({lap_b}) tidak ditemukan")
    trace_a = store.get_lap_trace(lap_a)
    trace_b = store.get_lap_trace(lap_b)
    if trace_a is None or trace_b is None:
        raise HTTPException(status_code=404, detail="Jejak lap tidak ditemukan untuk perbandingan")

    comparison = compare_traces(trace_a, trace_b, mini_sector_m=mini_sector_m)
    return {
        "lap_a": meta_a,
        "lap_b": meta_b,
        **comparison,
    }


@router.get("/laps/{lap_id}")
def get_lap(request: Request, lap_id: int) -> dict[str, Any]:
    lap = _get_store(request).get_lap(lap_id)
    if lap is None:
        raise HTTPException(status_code=404, detail=f"Lap {lap_id} tidak ditemukan")
    return lap


@router.get("/laps/{lap_id}/trace")
def get_lap_trace(request: Request, lap_id: int) -> dict[str, Any]:
    trace = _get_store(request).get_lap_trace(lap_id)
    if trace is None:
        raise HTTPException(status_code=404, detail=f"Jejak lap {lap_id} tidak ditemukan")
    return {**trace.to_dict(), "trace_complete": _get_store(request).lap_trace_complete(lap_id)}


class CornerPayload(BaseModel):
    corner_number: int = Field(..., ge=1, le=50)
    name: str = Field(default="")
    brake_start_m: float = Field(..., ge=0.0)
    apex_m: float = Field(..., ge=0.0)
    throttle_on_m: float = Field(..., ge=0.0)
    exit_end_m: float = Field(..., ge=0.0)


@router.get("/tracks/{track_id}/corners")
def get_track_corners(request: Request, track_id: int) -> list[dict[str, Any]]:
    return [{"track_id": track_id, **c.to_dict()} for c in corners_for_track(_get_store(request), track_id)]


@router.put("/tracks/{track_id}/corners")
def update_track_corners(
    request: Request,
    track_id: int,
    corners: list[CornerPayload],
) -> list[dict[str, Any]]:
    store = _get_store(request)
    normalized = [
        {
            "corner_number": c.corner_number,
            "name": c.name or f"T{c.corner_number}",
            "brake_start_m": c.brake_start_m,
            "apex_m": c.apex_m,
            "throttle_on_m": c.throttle_on_m,
            "exit_end_m": c.exit_end_m,
        }
        for c in sorted(corners, key=lambda item: item.corner_number)
    ]
    store.save_corners(track_id, normalized)
    coach = getattr(request.app.state, "coach", None)
    if coach is not None:
        coach.reload_corners(track_id)
    return store.get_corners(track_id)


@router.post("/tracks/{track_id}/corners/detect")
def detect_track_corners(
    request: Request,
    track_id: int,
    team_id: int | None = None,
    mode: str = Query(default="best"),
) -> list[dict[str, Any]]:
    store = _get_store(request)
    ref = resolve_reference_lap(store, track_id=track_id, team_id=team_id, mode=mode)
    if ref is None:
        raise HTTPException(status_code=404, detail=f"Lap acuan tidak ditemukan untuk track {track_id}")
    detected: list[CornerDefinition] = detect_corners(ref.trace)
    store.save_corners(track_id, [c.to_dict() for c in detected])
    coach = getattr(request.app.state, "coach", None)
    if coach is not None:
        coach.reload_corners(track_id)
    return store.get_corners(track_id)


class CoachConfigPatch(BaseModel):
    enabled: bool | None = None
    min_time_loss_s: float | None = Field(default=None, ge=0.0, le=5.0)
    cue_lead_m: float | None = Field(default=None, ge=30.0, le=600.0)
    quiet_gap_s: float | None = Field(default=None, ge=0.0, le=10.0)
    reference: str | None = Field(default=None, pattern="^(best|ideal)$")


@router.get("/coach/status")
def get_coach_status(request: Request) -> dict[str, Any]:
    return _get_coach(request).snapshot()


@router.patch("/coach/config")
def patch_coach_config(request: Request, body: CoachConfigPatch) -> dict[str, Any]:
    coach = _get_coach(request)
    coach.update_config(
        enabled=body.enabled,
        min_time_loss_s=body.min_time_loss_s,
        cue_lead_m=body.cue_lead_m,
        quiet_gap_s=body.quiet_gap_s,
        reference=body.reference,
    )
    return coach.snapshot()


@router.get("/coach/analyze/{lap_id}")
def analyze_lap_with_coach(
    request: Request,
    lap_id: int,
    mode: str = Query(default="best", pattern="^(best|ideal)$"),
    ref_lap_id: int | None = None,
) -> dict[str, Any]:
    store = _get_store(request)
    lap = store.get_lap(lap_id)
    if lap is None:
        raise HTTPException(status_code=404, detail=f"Lap {lap_id} tidak ditemukan")
    lap_trace = store.get_lap_trace(lap_id)
    if lap_trace is None:
        raise HTTPException(status_code=404, detail=f"Jejak lap {lap_id} tidak ditemukan")

    track_id = int(lap["track_id"])
    team_id = int(lap["team_id"])
    formula = int(lap["formula"])
    if ref_lap_id is not None:
        ref_meta = store.get_lap(ref_lap_id)
        ref_trace = store.get_lap_trace(ref_lap_id)
        if ref_meta is None or ref_trace is None:
            raise HTTPException(status_code=404, detail=f"Lap acuan {ref_lap_id} tidak ditemukan")
        ref_info = {
            "mode": "custom",
            "lap_id": ref_lap_id,
            "lap_time_ms": int(ref_meta["lap_time_ms"]),
            "source_lap_ids": [ref_lap_id],
        }
    else:
        ref = resolve_reference_lap(
            store,
            track_id=track_id,
            team_id=team_id,
            formula=formula,
            mode=mode,
        )
        if ref is None:
            raise HTTPException(status_code=404, detail="Lap acuan tidak ditemukan")
        ref_trace = ref.trace
        ref_info = {
            "mode": ref.mode,
            "lap_id": ref.lap_id,
            "lap_time_ms": ref.lap_time_ms,
            "source_lap_ids": ref.source_lap_ids,
        }

    corners = corners_for_track(store, track_id, ref if ref_lap_id is None else None)
    if not corners and store.lap_trace_complete(ref_lap_id or ref_info["source_lap_ids"][0]):
        corners = detect_corners(ref_trace)
        if corners:
            store.save_corners(track_id, [c.to_dict() for c in corners])

    # Lubang pada jejak separuh diisi garis lurus, jadi rugi waktu per tikungannya bukan data sungguhan
    lap["trace_complete"] = store.lap_trace_complete(lap_id)
    utuh = lap["trace_complete"] and (ref_lap_id is None or store.lap_trace_complete(ref_lap_id))
    metrics = analyze_lap_corners(corners, lap_trace, ref_trace) if utuh else []
    worst = summarize_worst_corners(metrics, top_n=3)
    return {
        "lap": lap,
        "reference": ref_info,
        "corners": [c.to_dict() for c in corners],
        "corner_metrics": [m.to_dict() for m in metrics],
        "worst_corners": [m.to_dict() for m in worst],
    }


@router.get("/events/{session_uid}")
def list_events(
    request: Request,
    session_uid: str,
    limit: int = Query(default=200, ge=1, le=1000),
) -> list[dict[str, Any]]:
    return _get_store(request).list_events(session_uid=session_uid, limit=limit)


class EngineerAskPayload(BaseModel):
    question: str = Field(..., min_length=1, max_length=300)


@router.post("/engineer/ask")
def ask_race_engineer(request: Request, body: EngineerAskPayload) -> dict[str, Any]:
    voice_service = getattr(request.app.state, "voice_service", None)
    if voice_service is None:
        raise HTTPException(status_code=503, detail="Layanan Race Engineer belum aktif")
    return voice_service.ask_text(body.question).to_dict()  # type: ignore[no-any-return]


@router.get("/voice/status")
def get_voice_status(request: Request) -> dict[str, Any]:
    voice_service = getattr(request.app.state, "voice_service", None)
    if voice_service is None:
        raise HTTPException(status_code=503, detail="Layanan suara belum aktif")
    return voice_service.status_snapshot()  # type: ignore[no-any-return]


class UdpSettingsPayload(BaseModel):
    listen_host: str = Field(min_length=1, max_length=64)
    listen_port: int = Field(ge=1024, le=65535)
    format: int = Field(ge=2025, le=2026)
    lapdata_swap_status_grid: SwapMode = "auto"


class ForwarderSettingsPayload(BaseModel):
    enabled: bool
    targets: list[str] = Field(default_factory=list)


class RecorderSettingsPayload(BaseModel):
    enabled: bool
    folder: str = Field(min_length=1, max_length=256)


class CoachSettingsPayload(BaseModel):
    enabled: bool
    min_time_loss_s: float = Field(ge=0.0, le=5.0)
    cue_lead_m: float = Field(ge=30.0, le=600.0)
    quiet_gap_s: float = Field(ge=0.0, le=10.0)
    reference: str = Field(pattern="^(best|ideal)$")


class EngineerSettingsPayload(BaseModel):
    model: str = Field(min_length=1, max_length=128)
    max_words: int = Field(ge=6, le=60)
    radio_chatter: str = Field(default="normal", pattern="^(off|minimal|normal|full)$")


class VoiceSettingsPayload(BaseModel):
    stt_engine: str = Field(default="gemini", pattern="^(gemini|whisper|mock)$")
    stt_model: str = Field(min_length=1, max_length=64)
    stt_language: str = Field(min_length=2, max_length=16)
    stt_device: str = Field(default="cpu", min_length=1, max_length=32)
    stt_compute_type: str = Field(default="int8", min_length=1, max_length=32)
    stt_cpu_threads: int = Field(default=2, ge=1, le=8)
    tts_engine: str = Field(min_length=1, max_length=32)
    edge_voice: str = Field(default="id-ID-ArdiNeural", min_length=1, max_length=128)
    edge_rate: str = Field(default="+15%", min_length=2, max_length=16)
    edge_timeout_s: float = Field(default=3.0, ge=0.2, le=15.0)
    piper_voice: str = Field(default="", max_length=512)
    piper_executable: str = Field(default="piper", max_length=512)
    volume: float = Field(ge=0.0, le=1.0)
    latency_target_s: float = Field(ge=0.5, le=10.0)
    min_ptt_duration_s: float = Field(default=0.3, ge=0.0, le=3.0)


class PttSettingsPayload(BaseModel):
    device: str = Field(pattern="^(joystick|keyboard|mock)$")
    joystick_name_contains: str = Field(default="Fantech", max_length=128)
    joystick_button: int = Field(ge=0, le=64)
    keyboard_key: str = Field(min_length=1, max_length=32)


class AlertsSettingsPayload(BaseModel):
    enabled: bool
    tyre_wear_pct: float = Field(ge=10.0, le=100.0)
    tyre_temp_high_c: float = Field(ge=60.0, le=160.0)
    brake_temp_high_c: float = Field(ge=300.0, le=1500.0)
    fuel_laps_margin: float = Field(ge=0.0, le=5.0)
    drs_gap_s: float = Field(ge=0.2, le=3.0)
    rain_warning_min: int = Field(ge=1, le=60)


class DashboardSettingsPayload(BaseModel):
    steering_lock_deg: int = Field(default=360, ge=90, le=1080)


class SettingsUpdatePayload(BaseModel):
    udp: UdpSettingsPayload | None = None
    forwarder: ForwarderSettingsPayload | None = None
    recorder: RecorderSettingsPayload | None = None
    coach: CoachSettingsPayload | None = None
    engineer: EngineerSettingsPayload | None = None
    voice: VoiceSettingsPayload | None = None
    ptt: PttSettingsPayload | None = None
    alerts: AlertsSettingsPayload | None = None
    dashboard: DashboardSettingsPayload | None = None


def _serialize_settings(cfg: AppConfig) -> dict[str, Any]:
    return {
        "udp": asdict(cfg.udp),
        "forwarder": asdict(cfg.forwarder),
        "recorder": asdict(cfg.recorder),
        "api": asdict(cfg.api),
        "coach": asdict(cfg.coach),
        "engineer": asdict(cfg.engineer),
        "voice": asdict(cfg.voice),
        "ptt": asdict(cfg.ptt),
        "alerts": asdict(cfg.alerts),
        "dashboard": asdict(cfg.dashboard),
        "has_gemini_api_key": bool(cfg.gemini_api_key.strip()),
    }


@router.get("/settings")
def get_settings(request: Request) -> dict[str, Any]:
    return _serialize_settings(_get_config(request))


@router.put("/settings")
def update_settings(request: Request, body: SettingsUpdatePayload) -> dict[str, Any]:
    cfg = _get_config(request)
    restart_required = False

    if body.udp is not None:
        try:
            validated_udp = UdpConfig(
                listen_host=body.udp.listen_host.strip(),
                listen_port=body.udp.listen_port,
                format=body.udp.format,
                lapdata_swap_status_grid=body.udp.lapdata_swap_status_grid,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        if (
            validated_udp.listen_host != cfg.udp.listen_host
            or validated_udp.listen_port != cfg.udp.listen_port
            or validated_udp.format != cfg.udp.format
        ):
            restart_required = True
        cfg.udp.listen_host = validated_udp.listen_host
        cfg.udp.listen_port = validated_udp.listen_port
        cfg.udp.format = validated_udp.format
        cfg.udp.lapdata_swap_status_grid = validated_udp.lapdata_swap_status_grid
        pipeline = getattr(request.app.state, "pipeline", None)
        if pipeline is not None:
            pipeline.dispatcher.lapdata_swap_status_grid = validated_udp.lapdata_swap_status_grid

    if body.forwarder is not None:
        cleaned_targets = [t.strip() for t in body.forwarder.targets if t.strip()]
        try:
            parsed_targets = [parse_target(t) for t in cleaned_targets]
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        cfg.forwarder.enabled = body.forwarder.enabled
        cfg.forwarder.targets = cleaned_targets
        fwd = getattr(request.app.state, "forwarder", None)
        if fwd is not None:
            fwd.enabled = body.forwarder.enabled
            fwd.targets = parsed_targets

    if body.recorder is not None:
        if body.recorder.enabled != cfg.recorder.enabled or body.recorder.folder != cfg.recorder.folder:
            restart_required = True
        cfg.recorder.enabled = body.recorder.enabled
        cfg.recorder.folder = body.recorder.folder.strip()

    if body.coach is not None:
        _get_coach(request).update_config(
            enabled=body.coach.enabled,
            min_time_loss_s=body.coach.min_time_loss_s,
            cue_lead_m=body.coach.cue_lead_m,
            quiet_gap_s=body.coach.quiet_gap_s,
            reference=body.coach.reference,
        )

    if body.engineer is not None:
        cfg.engineer.model = body.engineer.model.strip()
        cfg.engineer.max_words = body.engineer.max_words
        if "radio_chatter" in body.engineer.model_fields_set:
            cfg.engineer.radio_chatter = body.engineer.radio_chatter.strip().lower()
            alerts_eng = getattr(request.app.state, "alerts", None)
            if alerts_eng is not None and hasattr(alerts_eng, "set_radio_chatter"):
                alerts_eng.set_radio_chatter(cfg.engineer.radio_chatter)

    if body.voice is not None:
        incoming_stt_engine = (
            body.voice.stt_engine.strip().lower()
            if "stt_engine" in body.voice.model_fields_set
            else cfg.voice.stt_engine
        )
        incoming_cpu_threads = (
            int(body.voice.stt_cpu_threads)
            if "stt_cpu_threads" in body.voice.model_fields_set
            else cfg.voice.stt_cpu_threads
        )
        if (
            incoming_stt_engine != cfg.voice.stt_engine
            or body.voice.stt_model != cfg.voice.stt_model
            or body.voice.stt_device.strip().lower() != cfg.voice.stt_device
            or body.voice.stt_compute_type.strip().lower() != cfg.voice.stt_compute_type
            or incoming_cpu_threads != cfg.voice.stt_cpu_threads
            or body.voice.tts_engine != cfg.voice.tts_engine
            or body.voice.edge_voice != cfg.voice.edge_voice
            or body.voice.edge_rate != cfg.voice.edge_rate
            or abs(body.voice.edge_timeout_s - cfg.voice.edge_timeout_s) > 1e-6
            or body.voice.piper_voice != cfg.voice.piper_voice
        ):
            restart_required = True
        cfg.voice.stt_engine = incoming_stt_engine
        cfg.voice.stt_model = body.voice.stt_model.strip()
        cfg.voice.stt_language = body.voice.stt_language.strip()
        cfg.voice.stt_device = body.voice.stt_device.strip().lower() or "cpu"
        cfg.voice.stt_compute_type = body.voice.stt_compute_type.strip().lower() or "int8"
        cfg.voice.stt_cpu_threads = max(1, min(8, incoming_cpu_threads))
        cfg.voice.tts_engine = body.voice.tts_engine.strip().lower()
        cfg.voice.edge_voice = body.voice.edge_voice.strip() or "id-ID-ArdiNeural"
        cfg.voice.edge_rate = body.voice.edge_rate.strip() or "+15%"
        cfg.voice.edge_timeout_s = float(body.voice.edge_timeout_s)
        cfg.voice.piper_voice = body.voice.piper_voice.strip()
        cfg.voice.piper_executable = body.voice.piper_executable.strip() or "piper"
        cfg.voice.volume = round(float(body.voice.volume), 3)
        cfg.voice.latency_target_s = float(body.voice.latency_target_s)
        if "min_ptt_duration_s" in body.voice.model_fields_set:
            cfg.voice.min_ptt_duration_s = max(0.0, float(body.voice.min_ptt_duration_s))
        vq = getattr(request.app.state, "voice_queue", None)
        if vq is not None:
            vq.set_volume(cfg.voice.volume)

    if body.ptt is not None:
        if (
            body.ptt.device != cfg.ptt.device
            or body.ptt.joystick_button != cfg.ptt.joystick_button
            or body.ptt.keyboard_key != cfg.ptt.keyboard_key
            or body.ptt.joystick_name_contains != cfg.ptt.joystick_name_contains
        ):
            restart_required = True
        cfg.ptt.device = body.ptt.device
        cfg.ptt.joystick_name_contains = body.ptt.joystick_name_contains.strip()
        cfg.ptt.joystick_button = body.ptt.joystick_button
        cfg.ptt.keyboard_key = body.ptt.keyboard_key.strip().lower()

    if body.alerts is not None:
        cfg.alerts.enabled = body.alerts.enabled
        cfg.alerts.tyre_wear_pct = body.alerts.tyre_wear_pct
        cfg.alerts.tyre_temp_high_c = body.alerts.tyre_temp_high_c
        cfg.alerts.brake_temp_high_c = body.alerts.brake_temp_high_c
        cfg.alerts.fuel_laps_margin = body.alerts.fuel_laps_margin
        cfg.alerts.drs_gap_s = body.alerts.drs_gap_s
        cfg.alerts.rain_warning_min = body.alerts.rain_warning_min

    if body.dashboard is not None:
        cfg.dashboard.steering_lock_deg = int(body.dashboard.steering_lock_deg)

    config_path = getattr(request.app.state, "config_path", None)
    save_config(cfg, config_path=config_path)

    return {
        "settings": _serialize_settings(cfg),
        "restart_required": restart_required,
    }


__all__ = ["router"]
