"""Perekam dan pembaca file rekaman paket UDP biner (.bin).

Format berulang little-endian:
    [uint64 timestamp_ns][uint16 panjang][bytes payload]
"""

from __future__ import annotations

import atexit
import logging
import struct
import time
import weakref
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import BinaryIO

logger = logging.getLogger(__name__)

RECORD_FRAME_FORMAT = "<QH"
RECORD_FRAME_STRUCT = struct.Struct(RECORD_FRAME_FORMAT)
RECORD_FRAME_HEADER_SIZE: int = 10

_ACTIVE_RECORDERS: set[weakref.ref[PacketRecorder]] = set()


def _close_active_recorders() -> None:
    for ref in list(_ACTIVE_RECORDERS):
        rec = ref()
        if rec is not None:
            try:
                rec.close()
            except Exception:
                pass


atexit.register(_close_active_recorders)


@dataclass(slots=True, frozen=True)
class RecordedPacket:
    timestamp_ns: int
    data: bytes


class PacketRecorder:
    """Menyimpan aliran paket UDP ke recordings/<tanggal>_<sesi>.bin."""

    def __init__(
        self,
        folder: Path | str = "recordings",
        enabled: bool = True,
        file_path: Path | None = None,
        session_label: str | None = None,
    ) -> None:
        self.folder = Path(folder)
        self.enabled = enabled
        self._pinned_path = file_path
        self._session_label = session_label

        self._handle: BinaryIO | None = None
        self._current_path: Path | None = None
        self._current_session_uid: int | None = None
        self.packets_written: int = 0
        self.bytes_written: int = 0
        self._self_ref: weakref.ref[PacketRecorder] = weakref.ref(self)
        _ACTIVE_RECORDERS.add(self._self_ref)

    @property
    def current_path(self) -> Path | None:
        return self._current_path

    def _build_path(self, session_uid: int | None) -> Path:
        if self._pinned_path is not None:
            return self._pinned_path
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        if self._session_label:
            sess = self._session_label
        elif session_uid:
            sess = f"{session_uid:016x}"
        else:
            sess = "session"
        return self.folder / f"{stamp}_{sess}.bin"

    def _ensure_open(self, session_uid: int | None) -> BinaryIO:
        if (
            self._handle is not None
            and self._pinned_path is None
            and session_uid
            and self._current_session_uid
            and session_uid != self._current_session_uid
        ):
            # Ganti file otomatis saat sessionUID berubah ke sesi baru
            self.close()

        if self._handle is None:
            target = self._build_path(session_uid)
            target.parent.mkdir(parents=True, exist_ok=True)
            self._handle = target.open("ab")
            self._current_path = target
            if session_uid:
                self._current_session_uid = session_uid
            logger.info("Merekam paket UDP ke %s", target)
        elif session_uid and not self._current_session_uid:
            self._current_session_uid = session_uid
        return self._handle

    def write_packet(
        self,
        data: bytes,
        timestamp_ns: int | None = None,
        session_uid: int | None = None,
    ) -> None:
        if not self.enabled:
            return
        length = len(data)
        if length > 0xFFFF:
            raise ValueError(f"Ukuran paket melebihi uint16 maksimum: {length}")
        ts = timestamp_ns if timestamp_ns is not None else time.time_ns()
        fh = self._ensure_open(session_uid)
        header_bytes = RECORD_FRAME_STRUCT.pack(ts, length)
        fh.write(header_bytes + data)
        fh.flush()
        self.packets_written += 1
        self.bytes_written += RECORD_FRAME_HEADER_SIZE + length

    def flush(self) -> None:
        if self._handle is not None:
            self._handle.flush()

    def close(self) -> None:
        if self._handle is not None:
            try:
                self._handle.flush()
            finally:
                self._handle.close()
                self._handle = None
        _ACTIVE_RECORDERS.discard(self._self_ref)

    def __enter__(self) -> PacketRecorder:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def iter_recorded_packets(file_path: Path | str) -> Iterator[RecordedPacket]:
    """Iterasi semua paket dari file rekaman .bin berformat [u64 ts_ns][u16 len][bytes]."""
    path = Path(file_path)
    with path.open("rb") as fh:
        while True:
            hdr = fh.read(RECORD_FRAME_HEADER_SIZE)
            if not hdr:
                break
            if len(hdr) < RECORD_FRAME_HEADER_SIZE:
                logger.warning(
                    "Header frame terakhir rekaman terpotong di %s: dapat %d/%d byte; diabaikan.",
                    path,
                    len(hdr),
                    RECORD_FRAME_HEADER_SIZE,
                )
                break
            ts_ns, length = RECORD_FRAME_STRUCT.unpack(hdr)
            payload = fh.read(length)
            if len(payload) < length:
                logger.warning(
                    "Payload frame terakhir rekaman terpotong di %s: harap %d byte, dapat %d byte; diabaikan.",
                    path,
                    length,
                    len(payload),
                )
                break
            yield RecordedPacket(timestamp_ns=ts_ns, data=payload)


def write_recorded_packets(
    file_path: Path | str,
    packets: Iterable[tuple[int, bytes] | RecordedPacket],
) -> int:
    """Tulis kumpulan paket ke file .bin baru. Mengembalikan jumlah paket yang ditulis."""
    path = Path(file_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("wb") as fh:
        for item in packets:
            if isinstance(item, RecordedPacket):
                ts_ns, data = item.timestamp_ns, item.data
            else:
                ts_ns, data = item
            fh.write(RECORD_FRAME_STRUCT.pack(ts_ns, len(data)))
            fh.write(data)
            count += 1
    return count
