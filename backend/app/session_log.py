"""Penyimpanan log radio & sesi balapan ke file logs/<tanggal>_<jam>.log (UTF-8 tanpa BOM, LF)."""

from __future__ import annotations

import logging
import threading
from datetime import datetime
from io import TextIOWrapper
from pathlib import Path

RADIO_LOG_PREFIXES: tuple[str, ...] = (
    "app.voice.service",
    "app.voice.queue",
    "app.voice.tts",
    "app.voice.stt",
    "app.voice.ptt",
    "app.engineer.llm",
    "app.engineer.alerts",
    "app.coach.cues",
    "app.udp.receiver",
    "app.main",
    "app.session_log",
)

SESSION_LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"


class _RadioLoggerFilter(logging.Filter):
    """Hanya loloskan log dari modul radio, pelatih, engineer, receiver UDP, dan siklus hidup sesi."""

    def filter(self, record: logging.LogRecord) -> bool:
        name = record.name or ""
        return any(name == p or name.startswith(p + ".") for p in RADIO_LOG_PREFIXES)


class FlushingFileHandler(logging.FileHandler):
    """FileHandler UTF-8 tanpa BOM dengan akhir baris LF yang langsung flush tiap baris."""

    def _open(self) -> TextIOWrapper:
        return open(
            self.baseFilename,
            self.mode,
            encoding=self.encoding or "utf-8",
            errors=self.errors,
            newline="\n",
        )

    def emit(self, record: logging.LogRecord) -> None:
        super().emit(record)
        self.flush()


def attach_session_file_logger(
    logs_dir: Path | str,
    *,
    now: datetime | None = None,
    level: int = logging.INFO,
) -> tuple[Path, logging.FileHandler]:
    """Buat file logs/<YYYYMMDD>_<HHMMSS>.log dan pasang handler ke root logger."""
    folder = Path(logs_dir)
    folder.mkdir(parents=True, exist_ok=True)
    ts = (now or datetime.now()).strftime("%Y%m%d_%H%M%S")
    log_path = folder / f"{ts}.log"
    suffix = 1
    while log_path.exists():
        log_path = folder / f"{ts}_{suffix}.log"
        suffix += 1

    handler = FlushingFileHandler(log_path, mode="a", encoding="utf-8")
    handler.setLevel(level)
    handler.setFormatter(logging.Formatter(SESSION_LOG_FORMAT))
    handler.addFilter(_RadioLoggerFilter())

    root_logger = logging.getLogger()
    if root_logger.level == logging.NOTSET or root_logger.level > level:
        root_logger.setLevel(level)
    root_logger.addHandler(handler)

    logging.getLogger(__name__).info("Log radio sesi disimpan ke %s", log_path)
    return log_path, handler


def detach_session_file_logger(handler: logging.Handler | None) -> None:
    """Lepas dan tutup FileHandler sesi dengan rapi."""
    if handler is None:
        return
    root_logger = logging.getLogger()
    try:
        root_logger.removeHandler(handler)
    finally:
        try:
            handler.flush()
        finally:
            handler.close()


class SessionLogManager:
    """Pengelola rotasi file log radio otomatis saat session_uid F1 berganti ke sesi baru."""

    def __init__(self, logs_dir: Path | str, *, level: int = logging.INFO) -> None:
        self.logs_dir = Path(logs_dir)
        self.level = level
        self._lock = threading.Lock()
        self.current_path: Path | None = None
        self._handler: logging.FileHandler | None = None
        self.history_paths: list[Path] = []

    def start(self, *, now: datetime | None = None) -> Path:
        with self._lock:
            detach_session_file_logger(self._handler)
            path, handler = attach_session_file_logger(self.logs_dir, now=now, level=self.level)
            self.current_path = path
            self._handler = handler
            self.history_paths.append(path)
            return path

    def rotate_for_session(self, session_uid: int, *, now: datetime | None = None) -> Path:
        with self._lock:
            detach_session_file_logger(self._handler)
            path, handler = attach_session_file_logger(self.logs_dir, now=now, level=self.level)
            self.current_path = path
            self._handler = handler
            self.history_paths.append(path)
        logging.getLogger(__name__).info(
            "Sesi F1 berganti (session_uid=%s), rotasi log ke %s",
            session_uid,
            path,
        )
        return path

    def close(self) -> None:
        with self._lock:
            handler = self._handler
            self._handler = None
            detach_session_file_logger(handler)


__all__ = [
    "FlushingFileHandler",
    "RADIO_LOG_PREFIXES",
    "SESSION_LOG_FORMAT",
    "SessionLogManager",
    "attach_session_file_logger",
    "detach_session_file_logger",
]
