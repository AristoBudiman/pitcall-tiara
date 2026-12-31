"""Mode uji suara tanpa game: putar ulang rekaman .bin (atau sesi sintetis) + PTT keyboard / mock."""

from __future__ import annotations

import argparse
import logging
import sys
import tempfile
import time
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.coach.cues import CoachEngine  # noqa: E402
from app.config import AppConfig, load_config  # noqa: E402
from app.engineer.tools import EngineerToolbox  # noqa: E402
from app.state.pipeline import TelemetryPipeline  # noqa: E402
from app.store.db import TelemetryStore  # noqa: E402
from app.udp.recorder import RecordedPacket, iter_recorded_packets  # noqa: E402
from app.voice.ptt import MockPttController  # noqa: E402
from app.voice.queue import VoiceQueue  # noqa: E402
from app.voice.service import VoiceEngineerService, VoiceInteractionResult  # noqa: E402
from app.voice.stt import MockSttEngine  # noqa: E402
from tools.replay import parse_speed  # noqa: E402
from tools.synth_session import simulate_session  # noqa: E402

logger = logging.getLogger(__name__)


def run_voice_replay_test(
    *,
    file_path: Path | None = None,
    use_synth: bool = False,
    speed: str | float = "max",
    loop: bool = False,
    config: AppConfig | None = None,
    mock_voice: bool = False,
    mock_questions: Sequence[str] = (),
    db_path: Path | None = None,
) -> list[VoiceInteractionResult]:
    """Jalankan replay paket ke pipeline + VoiceEngineerService (PTT keyboard atau mock)."""
    cfg = config or load_config()
    if not mock_voice:
        cfg = replace(cfg, ptt=replace(cfg.ptt, device="keyboard"))

    speed_mult = parse_speed(speed)

    tmp_dir_ctx = None
    if db_path is None:
        tmp_dir_ctx = tempfile.TemporaryDirectory()
        resolved_db = Path(tmp_dir_ctx.name) / "voice_replay.db"
    else:
        resolved_db = Path(db_path)

    store = TelemetryStore(resolved_db)
    store.init_db()
    vq = VoiceQueue(volume=cfg.voice.volume)
    coach = CoachEngine(store=store, config=cfg.coach, voice_queue=vq)
    pipeline = TelemetryPipeline(
        expected_format=cfg.udp.format,
        lapdata_swap_status_grid=cfg.udp.lapdata_swap_status_grid,
        resample_m=cfg.trace.resample_m,
        store=store,
        coach=coach,
    )
    toolbox = EngineerToolbox(
        state=pipeline.state,
        store=store,
        coach=coach,
        alerts_config=cfg.alerts,
    )

    custom_stt = MockSttEngine(list(mock_questions), language=cfg.voice.stt_language) if mock_questions else None
    custom_ptt = MockPttController() if (mock_voice or mock_questions) else None
    svc = VoiceEngineerService(
        config=cfg,
        toolbox=toolbox,
        voice_queue=vq,
        ptt=custom_ptt,
        stt=custom_stt,
        mock_all=True if (mock_voice or mock_questions) else None,
        start_tts_worker=not mock_questions,
    )

    def _load_packets() -> list[RecordedPacket]:
        if file_path is not None and not use_synth:
            return list(iter_recorded_packets(file_path))
        sim = simulate_session(
            target_player_laps=2,
            tick_hz=20.0,
            num_active_cars=6,
            enable_safety_car=False,
            enable_pit_stop=False,
        )
        return sim.packets

    packets = _load_packets()
    results: list[VoiceInteractionResult] = []
    svc.start()
    try:
        logger.info(
            "Mode uji suara aktif (%d paket, speed=%s, PTT=%s [%s]).",
            len(packets),
            speed,
            svc.ptt.mode,
            cfg.ptt.keyboard_key,
        )
        while True:
            prev_ts: int | None = None
            for idx, rec in enumerate(packets):
                if speed_mult is not None and prev_ts is not None and rec.timestamp_ns > prev_ts:
                    delay_s = ((rec.timestamp_ns - prev_ts) / 1_000_000_000.0) / speed_mult
                    if delay_s > 0.0:
                        time.sleep(min(delay_s, 0.25))
                prev_ts = rec.timestamp_ns
                pipeline.ingest_raw(rec.data, timestamp_ns=rec.timestamp_ns)

                # Jika ada daftar pertanyaan mock, ajukan setelah sebagian sesi masuk
                if mock_questions and idx == max(0, len(packets) // 2):
                    for _ in mock_questions:
                        if isinstance(svc.ptt, MockPttController):
                            svc.ptt.simulate_hold(0.02)
                            res = svc.recent_interactions(1)[0]
                            # Simpan objek hasil dari history internal
                            with svc._lock:
                                results.append(svc._interactions[-1])
                            logger.info(
                                "Tanya: '%s' -> Jawab: '%s' (total=%.3fs)",
                                res["transcript"],
                                res["answer"],
                                res["latency"]["total_s"],
                            )

            if not loop or mock_questions:
                break
    except KeyboardInterrupt:
        logger.info("Mode uji replay suara dihentikan.")
    finally:
        svc.stop()
        store.close()
        if tmp_dir_ctx is not None:
            tmp_dir_ctx.cleanup()

    return results


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Uji Race Engineer suara tanpa game memakai file rekaman .bin + PTT keyboard."
    )
    parser.add_argument("--file", type=Path, default=None, help="Path ke file rekaman .bin")
    parser.add_argument(
        "--synth",
        action="store_true",
        help="Gunakan sesi sintetis bawaan jika belum ada rekaman .bin",
    )
    parser.add_argument("--speed", default="1x", help="Kecepatan replay: 1x, 4x, atau max")
    parser.add_argument("--loop", action="store_true", help="Putar ulang terus menerus")
    parser.add_argument(
        "--mock-voice",
        action="store_true",
        help="Paksa mode mock untuk PTT/STT/LLM/TTS",
    )
    parser.add_argument(
        "--mock-questions",
        nargs="*",
        default=(),
        help="Daftar pertanyaan otomatis untuk diuji di tengah replay",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    args = build_arg_parser().parse_args(argv)
    use_synth = bool(args.synth or args.file is None)
    run_voice_replay_test(
        file_path=args.file,
        use_synth=use_synth,
        speed=args.speed,
        loop=args.loop,
        mock_voice=args.mock_voice,
        mock_questions=args.mock_questions,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
