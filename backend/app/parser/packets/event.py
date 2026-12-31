"""Parser dan packer Packet 3 — Event Data (45 byte di format 2025 & 2026)."""

from __future__ import annotations

import struct
from dataclasses import dataclass
from enum import StrEnum

from app.parser.header import HEADER_SIZE, PacketHeader, PacketId, pack_header, parse_header

EVENT_CODE_LEN: int = 4
EVENT_DETAILS_UNION_SIZE: int = 12
PACKET_EVENT_SIZE: int = 45
PACKET_EVENT_BODY_STRUCT = struct.Struct("<4s12s")


class EventCode(StrEnum):
    SESSION_STARTED = "SSTA"
    SESSION_ENDED = "SEND"
    FASTEST_LAP = "FTLP"
    RETIREMENT = "RTMT"
    DRS_ENABLED = "DRSE"
    DRS_DISABLED = "DRSD"
    TEAM_MATE_IN_PITS = "TMPT"
    CHEQUERED_FLAG = "CHQF"
    RACE_WINNER = "RCWN"
    PENALTY = "PENA"
    SPEED_TRAP = "SPTP"
    START_LIGHTS = "STLG"
    LIGHTS_OUT = "LGOT"
    DRIVE_THROUGH_SERVED = "DTSV"
    STOP_GO_SERVED = "SGSV"
    FLASHBACK = "FLBK"
    BUTTON_STATUS = "BUTN"
    RED_FLAG = "RDFL"
    OVERTAKE = "OVTK"
    SAFETY_CAR = "SCAR"
    COLLISION = "COLL"


ALL_EVENT_CODES: tuple[str, ...] = tuple(e.value for e in EventCode)

_FASTEST_LAP_STRUCT = struct.Struct("<Bf")
_RETIREMENT_STRUCT = struct.Struct("<BB")
_DRS_DISABLED_STRUCT = struct.Struct("<B")
_VEHICLE_ONLY_STRUCT = struct.Struct("<B")
_PENALTY_STRUCT = struct.Struct("<BBBBBBB")
_SPEED_TRAP_STRUCT = struct.Struct("<BfBBBf")
_START_LIGHTS_STRUCT = struct.Struct("<B")
_STOP_GO_SERVED_STRUCT = struct.Struct("<Bf")
_FLASHBACK_STRUCT = struct.Struct("<If")
_BUTTONS_STRUCT = struct.Struct("<I")
_OVERTAKE_STRUCT = struct.Struct("<BB")
_SAFETY_CAR_STRUCT = struct.Struct("<BB")
_COLLISION_2025_STRUCT = struct.Struct("<BB")
_COLLISION_2026_STRUCT = struct.Struct("<BBB")


@dataclass(slots=True, frozen=True)
class FastestLapDetails:
    vehicle_idx: int
    lap_time: float


@dataclass(slots=True, frozen=True)
class RetirementDetails:
    vehicle_idx: int
    reason: int


@dataclass(slots=True, frozen=True)
class DRSDisabledDetails:
    reason: int


@dataclass(slots=True, frozen=True)
class TeamMateInPitsDetails:
    vehicle_idx: int


@dataclass(slots=True, frozen=True)
class RaceWinnerDetails:
    vehicle_idx: int


@dataclass(slots=True, frozen=True)
class PenaltyDetails:
    penalty_type: int
    infringement_type: int
    vehicle_idx: int
    other_vehicle_idx: int
    time: int
    lap_num: int
    places_gained: int


@dataclass(slots=True, frozen=True)
class SpeedTrapDetails:
    vehicle_idx: int
    speed: float
    is_overall_fastest_in_session: int
    is_driver_fastest_in_session: int
    fastest_vehicle_idx_in_session: int
    fastest_speed_in_session: float


@dataclass(slots=True, frozen=True)
class StartLightsDetails:
    num_lights: int


@dataclass(slots=True, frozen=True)
class DriveThroughServedDetails:
    vehicle_idx: int


@dataclass(slots=True, frozen=True)
class StopGoServedDetails:
    vehicle_idx: int
    stop_time: float


@dataclass(slots=True, frozen=True)
class FlashbackDetails:
    flashback_frame_identifier: int
    flashback_session_time: float


@dataclass(slots=True, frozen=True)
class ButtonsDetails:
    button_status: int


@dataclass(slots=True, frozen=True)
class OvertakeDetails:
    overtaking_vehicle_idx: int
    being_overtaken_vehicle_idx: int


@dataclass(slots=True, frozen=True)
class SafetyCarDetails:
    safety_car_type: int
    event_type: int


@dataclass(slots=True, frozen=True)
class CollisionDetails:
    vehicle1_idx: int
    vehicle2_idx: int
    severity: int | None = None  # Tersedia di format 2026


EventDetails = (
    FastestLapDetails
    | RetirementDetails
    | DRSDisabledDetails
    | TeamMateInPitsDetails
    | RaceWinnerDetails
    | PenaltyDetails
    | SpeedTrapDetails
    | StartLightsDetails
    | DriveThroughServedDetails
    | StopGoServedDetails
    | FlashbackDetails
    | ButtonsDetails
    | OvertakeDetails
    | SafetyCarDetails
    | CollisionDetails
    | None
)


@dataclass(slots=True, frozen=True)
class PacketEventData:
    header: PacketHeader
    event_string_code: str
    details: EventDetails = None


def parse_event_packet(data: bytes | memoryview) -> PacketEventData:
    """Urai PacketEventData (ID 3, 45 byte) beserta union EventDataDetails."""
    header = parse_header(data)
    if header.packet_id != PacketId.EVENT:
        raise ValueError(f"Bukan paket Event: packet_id={header.packet_id}")
    if len(data) < PACKET_EVENT_SIZE:
        raise ValueError(f"Ukuran PacketEventData tidak valid: {len(data)} < {PACKET_EVENT_SIZE}")

    raw_code, raw_union = PACKET_EVENT_BODY_STRUCT.unpack_from(data, HEADER_SIZE)
    code = raw_code.decode("ascii", errors="replace")

    details: EventDetails = None
    if code in ("SSTA", "SEND", "DRSE", "CHQF", "LGOT", "RDFL"):
        details = None
    elif code == "FTLP":
        details = FastestLapDetails(*_FASTEST_LAP_STRUCT.unpack_from(raw_union, 0))
    elif code == "RTMT":
        details = RetirementDetails(*_RETIREMENT_STRUCT.unpack_from(raw_union, 0))
    elif code == "DRSD":
        details = DRSDisabledDetails(*_DRS_DISABLED_STRUCT.unpack_from(raw_union, 0))
    elif code == "TMPT":
        details = TeamMateInPitsDetails(*_VEHICLE_ONLY_STRUCT.unpack_from(raw_union, 0))
    elif code == "RCWN":
        details = RaceWinnerDetails(*_VEHICLE_ONLY_STRUCT.unpack_from(raw_union, 0))
    elif code == "PENA":
        details = PenaltyDetails(*_PENALTY_STRUCT.unpack_from(raw_union, 0))
    elif code == "SPTP":
        details = SpeedTrapDetails(*_SPEED_TRAP_STRUCT.unpack_from(raw_union, 0))
    elif code == "STLG":
        details = StartLightsDetails(*_START_LIGHTS_STRUCT.unpack_from(raw_union, 0))
    elif code == "DTSV":
        details = DriveThroughServedDetails(*_VEHICLE_ONLY_STRUCT.unpack_from(raw_union, 0))
    elif code == "SGSV":
        details = StopGoServedDetails(*_STOP_GO_SERVED_STRUCT.unpack_from(raw_union, 0))
    elif code == "FLBK":
        details = FlashbackDetails(*_FLASHBACK_STRUCT.unpack_from(raw_union, 0))
    elif code == "BUTN":
        details = ButtonsDetails(*_BUTTONS_STRUCT.unpack_from(raw_union, 0))
    elif code == "OVTK":
        details = OvertakeDetails(*_OVERTAKE_STRUCT.unpack_from(raw_union, 0))
    elif code == "SCAR":
        details = SafetyCarDetails(*_SAFETY_CAR_STRUCT.unpack_from(raw_union, 0))
    elif code == "COLL":
        if header.packet_format == 2026:
            v1, v2, sev = _COLLISION_2026_STRUCT.unpack_from(raw_union, 0)
            details = CollisionDetails(vehicle1_idx=v1, vehicle2_idx=v2, severity=sev)
        else:
            v1, v2 = _COLLISION_2025_STRUCT.unpack_from(raw_union, 0)
            details = CollisionDetails(vehicle1_idx=v1, vehicle2_idx=v2, severity=None)

    return PacketEventData(header=header, event_string_code=code, details=details)


def pack_event_packet(packet: PacketEventData) -> bytes:
    """Kemas PacketEventData menjadi 45 byte little-endian."""
    code_bytes = packet.event_string_code.encode("ascii")
    if len(code_bytes) != EVENT_CODE_LEN:
        raise ValueError(f"Kode event harus 4 karakter ASCII: {packet.event_string_code!r}")

    d = packet.details
    raw_detail = b""
    if d is None:
        raw_detail = b""
    elif isinstance(d, FastestLapDetails):
        raw_detail = _FASTEST_LAP_STRUCT.pack(d.vehicle_idx, d.lap_time)
    elif isinstance(d, RetirementDetails):
        raw_detail = _RETIREMENT_STRUCT.pack(d.vehicle_idx, d.reason)
    elif isinstance(d, DRSDisabledDetails):
        raw_detail = _DRS_DISABLED_STRUCT.pack(d.reason)
    elif isinstance(d, TeamMateInPitsDetails):
        raw_detail = _VEHICLE_ONLY_STRUCT.pack(d.vehicle_idx)
    elif isinstance(d, RaceWinnerDetails):
        raw_detail = _VEHICLE_ONLY_STRUCT.pack(d.vehicle_idx)
    elif isinstance(d, PenaltyDetails):
        raw_detail = _PENALTY_STRUCT.pack(
            d.penalty_type,
            d.infringement_type,
            d.vehicle_idx,
            d.other_vehicle_idx,
            d.time,
            d.lap_num,
            d.places_gained,
        )
    elif isinstance(d, SpeedTrapDetails):
        raw_detail = _SPEED_TRAP_STRUCT.pack(
            d.vehicle_idx,
            d.speed,
            d.is_overall_fastest_in_session,
            d.is_driver_fastest_in_session,
            d.fastest_vehicle_idx_in_session,
            d.fastest_speed_in_session,
        )
    elif isinstance(d, StartLightsDetails):
        raw_detail = _START_LIGHTS_STRUCT.pack(d.num_lights)
    elif isinstance(d, DriveThroughServedDetails):
        raw_detail = _VEHICLE_ONLY_STRUCT.pack(d.vehicle_idx)
    elif isinstance(d, StopGoServedDetails):
        raw_detail = _STOP_GO_SERVED_STRUCT.pack(d.vehicle_idx, d.stop_time)
    elif isinstance(d, FlashbackDetails):
        raw_detail = _FLASHBACK_STRUCT.pack(
            d.flashback_frame_identifier, d.flashback_session_time
        )
    elif isinstance(d, ButtonsDetails):
        raw_detail = _BUTTONS_STRUCT.pack(d.button_status)
    elif isinstance(d, OvertakeDetails):
        raw_detail = _OVERTAKE_STRUCT.pack(
            d.overtaking_vehicle_idx, d.being_overtaken_vehicle_idx
        )
    elif isinstance(d, SafetyCarDetails):
        raw_detail = _SAFETY_CAR_STRUCT.pack(d.safety_car_type, d.event_type)
    elif isinstance(d, CollisionDetails):
        if packet.header.packet_format == 2026:
            raw_detail = _COLLISION_2026_STRUCT.pack(
                d.vehicle1_idx, d.vehicle2_idx, d.severity or 0
            )
        else:
            raw_detail = _COLLISION_2025_STRUCT.pack(d.vehicle1_idx, d.vehicle2_idx)
    else:
        raise TypeError(f"Tipe EventDetails tidak dikenal: {type(d)!r}")

    padded_union = raw_detail.ljust(EVENT_DETAILS_UNION_SIZE, b"\x00")
    return pack_header(packet.header) + PACKET_EVENT_BODY_STRUCT.pack(code_bytes, padded_union)
