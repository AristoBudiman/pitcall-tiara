"""Parser dan packer Packet 7 — Car Status Data (format 2025: 1239 byte, 2026: 1445 byte)."""

from __future__ import annotations

import struct
from dataclasses import dataclass

from app.parser.header import (
    HEADER_SIZE,
    MAX_CARS_2025,
    MAX_CARS_2026,
    PacketHeader,
    PacketId,
    pack_header,
    parse_header,
)

CAR_STATUS_FORMAT_2025 = "<BBBBBfffHHBBHBBBbfffBfffB"
CAR_STATUS_STRUCT_2025 = struct.Struct(CAR_STATUS_FORMAT_2025)
CAR_STATUS_SIZE_2025: int = 55

# Format 2026 menambahkan float m_ersHarvestLimitPerLap sebelum m_ersDeployedThisLap
CAR_STATUS_FORMAT_2026 = "<BBBBBfffHHBBHBBBbfffBffffB"
CAR_STATUS_STRUCT_2026 = struct.Struct(CAR_STATUS_FORMAT_2026)
CAR_STATUS_SIZE_2026: int = 59

PACKET_CAR_STATUS_SIZE_2025: int = 1239
PACKET_CAR_STATUS_SIZE_2026: int = 1445


@dataclass(slots=True, frozen=True)
class CarStatusData:
    traction_control: int
    anti_lock_brakes: int
    fuel_mix: int
    front_brake_bias: int
    pit_limiter_status: int
    fuel_in_tank: float
    fuel_capacity: float
    fuel_remaining_laps: float
    max_rpm: int
    idle_rpm: int
    max_gears: int
    drs_allowed: int
    drs_activation_distance: int
    actual_tyre_compound: int
    visual_tyre_compound: int
    tyres_age_laps: int
    vehicle_fia_flags: int
    engine_power_ice: float
    engine_power_mguk: float
    ers_store_energy: float
    ers_deploy_mode: int
    ers_harvested_this_lap_mguk: float
    ers_harvested_this_lap_mguh: float
    ers_deployed_this_lap: float
    network_paused: int
    ers_harvest_limit_per_lap: float = 0.0  # Khusus format 2026


@dataclass(slots=True, frozen=True)
class PacketCarStatusData:
    header: PacketHeader
    car_status_data: tuple[CarStatusData, ...]


def parse_car_status_packet(data: bytes | memoryview) -> PacketCarStatusData:
    """Urai PacketCarStatusData (ID 7) untuk format 2025 atau 2026."""
    header = parse_header(data)
    if header.packet_id != PacketId.CAR_STATUS:
        raise ValueError(f"Bukan paket CarStatus: packet_id={header.packet_id}")

    if header.packet_format == 2025:
        if len(data) < PACKET_CAR_STATUS_SIZE_2025:
            raise ValueError(
                f"Ukuran PacketCarStatusData 2025 tidak valid: {len(data)} < {PACKET_CAR_STATUS_SIZE_2025}"
            )
        cars: list[CarStatusData] = []
        offset = HEADER_SIZE
        for _ in range(MAX_CARS_2025):
            v = CAR_STATUS_STRUCT_2025.unpack_from(data, offset)
            cars.append(
                CarStatusData(
                    traction_control=int(v[0]),
                    anti_lock_brakes=int(v[1]),
                    fuel_mix=int(v[2]),
                    front_brake_bias=int(v[3]),
                    pit_limiter_status=int(v[4]),
                    fuel_in_tank=float(v[5]),
                    fuel_capacity=float(v[6]),
                    fuel_remaining_laps=float(v[7]),
                    max_rpm=int(v[8]),
                    idle_rpm=int(v[9]),
                    max_gears=int(v[10]),
                    drs_allowed=int(v[11]),
                    drs_activation_distance=int(v[12]),
                    actual_tyre_compound=int(v[13]),
                    visual_tyre_compound=int(v[14]),
                    tyres_age_laps=int(v[15]),
                    vehicle_fia_flags=int(v[16]),
                    engine_power_ice=float(v[17]),
                    engine_power_mguk=float(v[18]),
                    ers_store_energy=float(v[19]),
                    ers_deploy_mode=int(v[20]),
                    ers_harvested_this_lap_mguk=float(v[21]),
                    ers_harvested_this_lap_mguh=float(v[22]),
                    ers_deployed_this_lap=float(v[23]),
                    network_paused=int(v[24]),
                )
            )
            offset += CAR_STATUS_SIZE_2025
        return PacketCarStatusData(header=header, car_status_data=tuple(cars))

    if header.packet_format == 2026:
        if len(data) < PACKET_CAR_STATUS_SIZE_2026:
            raise ValueError(
                f"Ukuran PacketCarStatusData 2026 tidak valid: {len(data)} < {PACKET_CAR_STATUS_SIZE_2026}"
            )
        cars = []
        offset = HEADER_SIZE
        for _ in range(MAX_CARS_2026):
            v = CAR_STATUS_STRUCT_2026.unpack_from(data, offset)
            cars.append(
                CarStatusData(
                    traction_control=int(v[0]),
                    anti_lock_brakes=int(v[1]),
                    fuel_mix=int(v[2]),
                    front_brake_bias=int(v[3]),
                    pit_limiter_status=int(v[4]),
                    fuel_in_tank=float(v[5]),
                    fuel_capacity=float(v[6]),
                    fuel_remaining_laps=float(v[7]),
                    max_rpm=int(v[8]),
                    idle_rpm=int(v[9]),
                    max_gears=int(v[10]),
                    drs_allowed=int(v[11]),
                    drs_activation_distance=int(v[12]),
                    actual_tyre_compound=int(v[13]),
                    visual_tyre_compound=int(v[14]),
                    tyres_age_laps=int(v[15]),
                    vehicle_fia_flags=int(v[16]),
                    engine_power_ice=float(v[17]),
                    engine_power_mguk=float(v[18]),
                    ers_store_energy=float(v[19]),
                    ers_deploy_mode=int(v[20]),
                    ers_harvested_this_lap_mguk=float(v[21]),
                    ers_harvested_this_lap_mguh=float(v[22]),
                    ers_harvest_limit_per_lap=float(v[23]),
                    ers_deployed_this_lap=float(v[24]),
                    network_paused=int(v[25]),
                )
            )
            offset += CAR_STATUS_SIZE_2026
        return PacketCarStatusData(header=header, car_status_data=tuple(cars))

    raise ValueError(f"Format tidak didukung untuk CarStatus: {header.packet_format}")


def pack_car_status_packet(packet: PacketCarStatusData) -> bytes:
    """Kemas PacketCarStatusData menjadi bytes little-endian."""
    fmt = packet.header.packet_format
    parts = [pack_header(packet.header)]

    if fmt == 2025:
        if len(packet.car_status_data) != MAX_CARS_2025:
            raise ValueError(f"Format 2025 membutuhkan {MAX_CARS_2025} mobil")
        for c in packet.car_status_data:
            parts.append(
                CAR_STATUS_STRUCT_2025.pack(
                    c.traction_control,
                    c.anti_lock_brakes,
                    c.fuel_mix,
                    c.front_brake_bias,
                    c.pit_limiter_status,
                    c.fuel_in_tank,
                    c.fuel_capacity,
                    c.fuel_remaining_laps,
                    c.max_rpm,
                    c.idle_rpm,
                    c.max_gears,
                    c.drs_allowed,
                    c.drs_activation_distance,
                    c.actual_tyre_compound,
                    c.visual_tyre_compound,
                    c.tyres_age_laps,
                    c.vehicle_fia_flags,
                    c.engine_power_ice,
                    c.engine_power_mguk,
                    c.ers_store_energy,
                    c.ers_deploy_mode,
                    c.ers_harvested_this_lap_mguk,
                    c.ers_harvested_this_lap_mguh,
                    c.ers_deployed_this_lap,
                    c.network_paused,
                )
            )
        return b"".join(parts)

    if fmt == 2026:
        if len(packet.car_status_data) != MAX_CARS_2026:
            raise ValueError(f"Format 2026 membutuhkan {MAX_CARS_2026} mobil")
        for c in packet.car_status_data:
            parts.append(
                CAR_STATUS_STRUCT_2026.pack(
                    c.traction_control,
                    c.anti_lock_brakes,
                    c.fuel_mix,
                    c.front_brake_bias,
                    c.pit_limiter_status,
                    c.fuel_in_tank,
                    c.fuel_capacity,
                    c.fuel_remaining_laps,
                    c.max_rpm,
                    c.idle_rpm,
                    c.max_gears,
                    c.drs_allowed,
                    c.drs_activation_distance,
                    c.actual_tyre_compound,
                    c.visual_tyre_compound,
                    c.tyres_age_laps,
                    c.vehicle_fia_flags,
                    c.engine_power_ice,
                    c.engine_power_mguk,
                    c.ers_store_energy,
                    c.ers_deploy_mode,
                    c.ers_harvested_this_lap_mguk,
                    c.ers_harvested_this_lap_mguh,
                    c.ers_harvest_limit_per_lap,
                    c.ers_deployed_this_lap,
                    c.network_paused,
                )
            )
        return b"".join(parts)

    raise ValueError(f"Format tidak didukung: {fmt}")
