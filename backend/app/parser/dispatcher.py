"""Dispatcher paket UDP ke parser masing-masing, aman terhadap paket belum terdukung."""

from __future__ import annotations

import logging
import struct
from collections import Counter
from dataclasses import dataclass
from typing import Literal

from app.parser.header import (
    HEADER_SIZE,
    SUPPORTED_FORMATS,
    PacketHeader,
    PacketId,
    parse_header,
)
from app.parser.packets import (
    LapDataSwapResolver,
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
    parse_car_damage_packet,
    parse_car_setup_packet,
    parse_car_status_packet,
    parse_car_telemetry_packet,
    parse_event_packet,
    parse_final_classification_packet,
    parse_lap_data_packet,
    parse_lap_positions_packet,
    parse_lobby_info_packet,
    parse_motion_ex_packet,
    parse_motion_packet,
    parse_participants_packet,
    parse_session_history_packet,
    parse_session_packet,
    parse_time_trial_packet,
    parse_tyre_sets_packet,
)

logger = logging.getLogger(__name__)

SwapMode = Literal["auto"] | bool


@dataclass(slots=True, frozen=True)
class UnparsedPacket:
    """Representasi paket yang belum diparsing (mis. ID baru 2026), tetap dihitung tanpa crash."""

    header: PacketHeader
    raw_size: int


ParsedPacket = (
    PacketMotionData
    | PacketSessionData
    | PacketLapData
    | PacketEventData
    | PacketParticipantsData
    | PacketCarSetupData
    | PacketCarTelemetryData
    | PacketCarStatusData
    | PacketFinalClassificationData
    | PacketLobbyInfoData
    | PacketCarDamageData
    | PacketSessionHistoryData
    | PacketTyreSetsData
    | PacketMotionExData
    | PacketTimeTrialData
    | PacketLapPositionsData
    | UnparsedPacket
)


class PacketDispatcher:
    """Mengarahkan bytes paket UDP ke parser berdasarkan packetId di header."""

    def __init__(
        self,
        expected_format: int | None = 2025,
        lapdata_swap_status_grid: SwapMode = "auto",
    ) -> None:
        self.expected_format = expected_format
        self.swap_resolver = LapDataSwapResolver(mode=lapdata_swap_status_grid)
        self.parsed_counts: Counter[int] = Counter()
        self.unparsed_counts: Counter[int] = Counter()
        self.error_counts: Counter[int] = Counter()
        self._warned_formats: set[int] = set()

    def dispatch(self, data: bytes | memoryview) -> ParsedPacket | None:
        """Urai paket jika format cocok; kembalikan UnparsedPacket jika ID belum punya parser."""
        if len(data) < HEADER_SIZE:
            return None

        header = parse_header(data)
        if header.packet_format not in SUPPORTED_FORMATS:
            if header.packet_format not in self._warned_formats:
                self._warned_formats.add(header.packet_format)
                logger.warning(
                    "Dispatcher mengabaikan packetFormat tak dikenal: %d",
                    header.packet_format,
                )
            return None

        if self.expected_format is not None and header.packet_format != self.expected_format:
            if header.packet_format not in self._warned_formats:
                self._warned_formats.add(header.packet_format)
                logger.warning(
                    "Dispatcher mengabaikan packetFormat=%d (diharapkan %d)",
                    header.packet_format,
                    self.expected_format,
                )
            return None

        pid = header.packet_id
        try:
            if pid == PacketId.MOTION:
                res: ParsedPacket = parse_motion_packet(data)
            elif pid == PacketId.SESSION:
                res = parse_session_packet(data)
            elif pid == PacketId.LAP_DATA:
                res = parse_lap_data_packet(data, resolver=self.swap_resolver)
            elif pid == PacketId.EVENT:
                res = parse_event_packet(data)
            elif pid == PacketId.PARTICIPANTS:
                res = parse_participants_packet(data)
            elif pid == PacketId.CAR_SETUPS:
                res = parse_car_setup_packet(data)
            elif pid == PacketId.CAR_TELEMETRY:
                res = parse_car_telemetry_packet(data)
            elif pid == PacketId.CAR_STATUS:
                res = parse_car_status_packet(data)
            elif pid == PacketId.FINAL_CLASSIFICATION:
                res = parse_final_classification_packet(data)
            elif pid == PacketId.LOBBY_INFO:
                res = parse_lobby_info_packet(data)
            elif pid == PacketId.CAR_DAMAGE:
                res = parse_car_damage_packet(data)
            elif pid == PacketId.SESSION_HISTORY:
                res = parse_session_history_packet(data)
            elif pid == PacketId.TYRE_SETS:
                res = parse_tyre_sets_packet(data)
            elif pid == PacketId.MOTION_EX:
                res = parse_motion_ex_packet(data)
            elif pid == PacketId.TIME_TRIAL:
                res = parse_time_trial_packet(data)
            elif pid == PacketId.LAP_POSITIONS:
                res = parse_lap_positions_packet(data)
            else:
                self.unparsed_counts[pid] += 1
                return UnparsedPacket(header=header, raw_size=len(data))
        except (ValueError, struct.error) as exc:
            self.error_counts[pid] += 1
            logger.warning("Gagal mengurai paket ID=%d (%d byte): %s", pid, len(data), exc)
            return None

        self.parsed_counts[pid] += 1
        return res
