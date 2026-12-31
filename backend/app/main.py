"""Entrypoint FastAPI + UDP Receiver + State Engine + SQLite Store."""

from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router as api_router
from app.api.ws import router as ws_router
from app.coach.cues import CoachEngine
from app.config import AppConfig, load_config
from app.engineer.alerts import AutoRadioEngine
from app.engineer.tools import EngineerToolbox
from app.sertifikat import pakai_sertifikat_windows
from app.session_log import SessionLogManager
from app.state.pipeline import TelemetryPipeline
from app.store.db import TelemetryStore
from app.udp.forwarder import UdpForwarder
from app.udp.receiver import UdpReceiver
from app.udp.recorder import PacketRecorder
from app.voice.queue import VoiceQueue
from app.voice.service import VoiceEngineerService

logger = logging.getLogger(__name__)


def create_app(
    config: AppConfig | None = None,
    *,
    enable_udp: bool = True,
    enable_file_log: bool | None = None,
    logs_dir: Path | str | None = None,
    mock_voice: bool | None = None,
    db_path: Path | str | None = None,
    config_path: Path | str | None = None,
    ws_hz: float = 20.0,
) -> FastAPI:
    """Bangun instance FastAPI beserta lifecycle receiver UDP, state engine, dan SQLite."""
    pakai_sertifikat_windows()
    cfg = config or load_config()
    resolved_db = Path(db_path) if db_path is not None else cfg.database_path()
    resolved_cfg_path = Path(config_path) if config_path is not None else (cfg.root_dir / "config.toml")
    resolved_mock_voice = (not enable_udp) if mock_voice is None else mock_voice
    resolved_file_log = enable_udp if enable_file_log is None else enable_file_log
    resolved_logs_dir = Path(logs_dir) if logs_dir is not None else cfg.resolve_path("logs")
    store = TelemetryStore(resolved_db)
    voice_queue = VoiceQueue(volume=cfg.voice.volume)
    coach = CoachEngine(store=store, config=cfg.coach, voice_queue=voice_queue)
    alerts = AutoRadioEngine(
        config=cfg.alerts,
        voice_queue=voice_queue,
        radio_chatter=cfg.engineer.radio_chatter,
        corners_provider=lambda: coach.corners,
    )
    log_manager: SessionLogManager | None = (
        SessionLogManager(resolved_logs_dir) if resolved_file_log else None
    )

    def _handle_session_change(new_uid: int) -> None:
        voice_queue.reset_dedup()
        if log_manager is not None and log_manager.current_path is not None:
            app.state.session_log_path = log_manager.rotate_for_session(new_uid)

    pipeline = TelemetryPipeline(
        expected_format=cfg.udp.format,
        lapdata_swap_status_grid=cfg.udp.lapdata_swap_status_grid,
        resample_m=cfg.trace.resample_m,
        store=store,
        coach=coach,
        alerts=alerts,
        on_session_change=_handle_session_change,
    )
    toolbox = EngineerToolbox(
        state=pipeline.state,
        store=store,
        coach=coach,
        alerts_config=cfg.alerts,
    )
    voice_service = VoiceEngineerService(
        config=cfg,
        toolbox=toolbox,
        voice_queue=voice_queue,
        mock_all=resolved_mock_voice,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if log_manager is not None:
            app.state.session_log_path = log_manager.start()
        else:
            app.state.session_log_path = None
        app.state.session_log_manager = log_manager
        store.init_db()
        voice_service.start()
        forwarder: UdpForwarder | None = None
        recorder: PacketRecorder | None = None
        receiver: UdpReceiver | None = None

        if enable_udp:
            forwarder = UdpForwarder(
                targets=cfg.forwarder.targets,
                enabled=cfg.forwarder.enabled,
            )
            recorder = PacketRecorder(
                folder=cfg.recordings_dir(),
                enabled=cfg.recorder.enabled,
            )
            receiver = UdpReceiver(
                host=cfg.udp.listen_host,
                port=cfg.udp.listen_port,
                expected_format=cfg.udp.format,
                forwarder=forwarder,
                recorder=recorder,
                on_packet=lambda _hdr, raw, ts: pipeline.ingest_raw(raw, timestamp_ns=ts),
                stats_interval_s=5.0,
            )
            app.state.forwarder = forwarder
            app.state.receiver = receiver
            await receiver.start()
        else:
            app.state.forwarder = None
            app.state.receiver = None

        try:
            yield
        finally:
            log_tts_stats = getattr(voice_service.tts, "log_session_stats", None)
            if callable(log_tts_stats):
                log_tts_stats(reason="shutdown")
            voice_service.stop()
            if receiver is not None:
                await receiver.stop()
            if recorder is not None:
                recorder.close()
            if forwarder is not None:
                forwarder.close()
            store.close()
            if log_manager is not None:
                log_manager.close()

    app = FastAPI(
        title="F1 25 Race Engineer & Telemetry API",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.state.config = cfg
    app.state.config_path = resolved_cfg_path
    app.state.forwarder = None
    app.state.store = store
    app.state.voice_queue = voice_queue
    app.state.coach = coach
    app.state.alerts = alerts
    app.state.toolbox = toolbox
    app.state.voice_service = voice_service
    app.state.pipeline = pipeline
    app.state.live_state = pipeline.state
    app.state.lap_tracker = pipeline.tracker
    app.state.ws_hz = ws_hz
    app.state.receiver = None

    app.include_router(api_router)
    app.include_router(ws_router)
    if os.environ.get("PITWALL_UCAP") == "1":
        from app.api.pitwall import pasang_kru, pasang_setir_aman
        from app.api.pitwall import router as pitwall_router

        app.include_router(pitwall_router)
        pasang_setir_aman()
        pasang_kru(app)
    return app


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    cfg = load_config()
    app = create_app(cfg, enable_udp=True)
    uvicorn.run(app, host=cfg.api.host, port=cfg.api.port, log_level="info")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
