"""Pemuat konfigurasi aplikasi dari config.toml dan .env."""

from __future__ import annotations

import json
import logging
import os
import shutil
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[2]
SwapMode = Literal["auto"] | bool


def resolve_repo_path(raw: str | Path, root_dir: Path | None = None) -> Path:
    """Resolve path relatif terhadap root repo (atau root_dir); path absolut dikembalikan apa adanya."""
    p = Path(raw)
    if p.is_absolute():
        return p
    base = root_dir if root_dir is not None else REPO_ROOT
    return (base / p).resolve()


def _normalize_swap_mode(val: Any) -> SwapMode:
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        lowered = val.strip().lower()
        if lowered == "auto":
            return "auto"
        if lowered == "true":
            return True
        if lowered == "false":
            return False
    raise ValueError(
        f"Invalid lapdata_swap_status_grid={val!r}; expected 'auto', true, or false"
    )


@dataclass(slots=True)
class UdpConfig:
    listen_host: str = "127.0.0.1"
    listen_port: int = 20777
    format: int = 2025
    lapdata_swap_status_grid: SwapMode = "auto"

    def __post_init__(self) -> None:
        if self.format not in (2025, 2026):
            raise ValueError(f"Unsupported UDP format: {self.format}; expected 2025 or 2026")
        self.lapdata_swap_status_grid = _normalize_swap_mode(self.lapdata_swap_status_grid)


@dataclass(slots=True)
class ForwarderConfig:
    enabled: bool = False
    targets: list[str] = field(default_factory=lambda: ["127.0.0.1:20778"])


@dataclass(slots=True)
class RecorderConfig:
    enabled: bool = True
    folder: str = "recordings"


@dataclass(slots=True)
class ApiConfig:
    host: str = "127.0.0.1"
    port: int = 8000


@dataclass(slots=True)
class TraceConfig:
    resample_m: float = 2.0


@dataclass(slots=True)
class StoreConfig:
    db_path: str = "telemetry.db"


@dataclass(slots=True)
class CoachConfig:
    enabled: bool = True
    min_time_loss_s: float = 0.12
    cue_lead_m: float = 250.0
    quiet_gap_s: float = 1.0
    reference: str = "best"
    lockup_slip_threshold: float = 0.28
    wheelspin_slip_threshold: float = 0.25
    min_consistent_laps: int = 2
    exclude_race_lap1_reference: bool = True


@dataclass(slots=True)
class EngineerConfig:
    model: str = "gemini-3.5-flash-lite"
    fallback_models: list[str] = field(
        default_factory=lambda: ["gemini-3.8-flash", "gemini-4-hydrogen"]
    )
    max_words: int = 20
    max_output_tokens: int = 80
    thinking_level: str = "minimal"
    timeout_s: float = 10.0
    radio_chatter: str = "normal"

    def __post_init__(self) -> None:
        self.timeout_s = float(self.timeout_s)
        if self.timeout_s < 10.0:
            raise ValueError(
                f"engineer.timeout_s={self.timeout_s} terlalu kecil; minimal 10.0 detik (batas minimum Gemini API)."
            )
        self.max_output_tokens = max(16, int(self.max_output_tokens))
        self.thinking_level = (str(self.thinking_level).strip().lower() or "minimal")
        self.fallback_models = [str(m).strip() for m in self.fallback_models if str(m).strip()]
        chatter = str(self.radio_chatter).strip().lower() or "normal"
        if chatter not in ("off", "minimal", "normal", "full"):
            raise ValueError(
                f"Invalid engineer.radio_chatter={self.radio_chatter!r}; expected 'off', 'minimal', 'normal', or 'full'"
            )
        self.radio_chatter = chatter


@dataclass(slots=True)
class VoiceConfig:
    stt_engine: str = "gemini"
    stt_model: str = "base"
    stt_language: str = "id"
    stt_device: str = "cpu"
    stt_compute_type: str = "int8"
    stt_cpu_threads: int = 2
    tts_engine: str = "windows"
    edge_voice: str = "id-ID-ArdiNeural"
    edge_rate: str = "+15%"
    edge_timeout_s: float = 3.0
    piper_voice: str = ""
    piper_executable: str = "piper"
    volume: float = 1.0
    latency_target_s: float = 3.0
    min_ptt_duration_s: float = 0.3

    def __post_init__(self) -> None:
        raw_stt_eng = str(self.stt_engine).strip().lower() or "gemini"
        if raw_stt_eng not in ("gemini", "whisper", "mock"):
            raise ValueError(
                f"Invalid voice.stt_engine={self.stt_engine!r}; expected 'gemini', 'whisper', or 'mock'"
            )
        self.stt_engine = raw_stt_eng
        self.stt_device = (str(self.stt_device).strip().lower() or "cpu")
        self.stt_compute_type = (str(self.stt_compute_type).strip().lower() or "int8")
        self.stt_cpu_threads = max(1, min(8, int(self.stt_cpu_threads)))
        self.tts_engine = (str(self.tts_engine).strip().lower() or "edge")
        self.edge_voice = (str(self.edge_voice).strip() or "id-ID-ArdiNeural")
        self.edge_rate = (str(self.edge_rate).strip() or "+15%")
        self.edge_timeout_s = max(0.2, float(self.edge_timeout_s))
        self.min_ptt_duration_s = max(0.0, float(self.min_ptt_duration_s))


@dataclass(slots=True)
class PttConfig:
    device: str = "joystick"
    joystick_name_contains: str = "Fantech"
    joystick_fallback_names: list[str] = field(
        default_factory=lambda: ["XBOX 360", "XInput", "Wheel"]
    )
    joystick_button: int = 0
    keyboard_key: str = "f8"


@dataclass(slots=True)
class AlertsConfig:
    enabled: bool = True
    tyre_wear_pct: float = 60.0
    tyre_temp_high_c: float = 110.0
    tyre_temp_hysteresis_c: float = 5.0
    tyre_temp_sustain_s: float = 5.0
    tyre_temp_cooldown_s: float = 90.0
    brake_temp_high_c: float = 1000.0
    brake_temp_hysteresis_c: float = 100.0
    brake_temp_sustain_s: float = 2.0
    brake_temp_cooldown_s: float = 45.0
    fuel_laps_margin: float = 0.3
    fuel_low_cooldown_s: float = 90.0
    drs_gap_s: float = 1.0
    drs_sustain_s: float = 1.5
    drs_cooldown_s: float = 30.0
    rain_warning_min: int = 5


@dataclass(slots=True)
class DashboardConfig:
    steering_lock_deg: int = 360

    def __post_init__(self) -> None:
        self.steering_lock_deg = max(90, min(1080, int(self.steering_lock_deg)))


@dataclass(slots=True)
class AppConfig:
    udp: UdpConfig = field(default_factory=UdpConfig)
    forwarder: ForwarderConfig = field(default_factory=ForwarderConfig)
    recorder: RecorderConfig = field(default_factory=RecorderConfig)
    api: ApiConfig = field(default_factory=ApiConfig)
    trace: TraceConfig = field(default_factory=TraceConfig)
    store: StoreConfig = field(default_factory=StoreConfig)
    coach: CoachConfig = field(default_factory=CoachConfig)
    engineer: EngineerConfig = field(default_factory=EngineerConfig)
    voice: VoiceConfig = field(default_factory=VoiceConfig)
    ptt: PttConfig = field(default_factory=PttConfig)
    alerts: AlertsConfig = field(default_factory=AlertsConfig)
    dashboard: DashboardConfig = field(default_factory=DashboardConfig)
    gemini_api_key: str = ""
    root_dir: Path = field(default_factory=lambda: REPO_ROOT)

    def resolve_path(self, raw: str | Path) -> Path:
        return resolve_repo_path(raw, root_dir=self.root_dir)

    def recordings_dir(self) -> Path:
        return self.resolve_path(self.recorder.folder)

    def database_path(self) -> Path:
        return self.resolve_path(self.store.db_path)

    def piper_voice_path(self) -> Path | None:
        raw = self.voice.piper_voice.strip()
        if not raw:
            return None
        return self.resolve_path(raw)

    def voices_cache_dir(self) -> Path:
        return self.resolve_path("voices/cache")


def _load_dotenv_value(env_path: Path, key: str) -> str:
    env_val = os.environ.get(key)
    if env_val:
        return env_val
    if not env_path.exists():
        return ""
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k.strip() == key:
            return v.strip().strip("\"'")
    return ""


def load_config(
    config_path: Path | None = None,
    example_path: Path | None = None,
    env_path: Path | None = None,
) -> AppConfig:
    """Muat konfigurasi dari config.toml; salin dari config.example.toml jika belum ada."""
    target_config = config_path or (REPO_ROOT / "config.toml")
    source_example = example_path or (REPO_ROOT / "config.example.toml")
    target_env = env_path or (target_config.parent / ".env")

    if not target_config.exists():
        if source_example.exists():
            target_config.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source_example, target_config)
            logger.info("Menyalin %s ke %s", source_example, target_config)
        else:
            raise FileNotFoundError(
                f"File konfigurasi tidak ditemukan: {target_config} maupun {source_example}"
            )

    raw = tomllib.loads(target_config.read_text(encoding="utf-8"))

    return AppConfig(
        udp=UdpConfig(**raw.get("udp", {})),
        forwarder=ForwarderConfig(**raw.get("forwarder", {})),
        recorder=RecorderConfig(**raw.get("recorder", {})),
        api=ApiConfig(**raw.get("api", {})),
        trace=TraceConfig(**raw.get("trace", {})),
        store=StoreConfig(**raw.get("store", {})),
        coach=CoachConfig(**raw.get("coach", {})),
        engineer=EngineerConfig(**raw.get("engineer", {})),
        voice=VoiceConfig(**raw.get("voice", {})),
        ptt=PttConfig(**raw.get("ptt", {})),
        alerts=AlertsConfig(**raw.get("alerts", {})),
        dashboard=DashboardConfig(**raw.get("dashboard", {})),
        gemini_api_key=_load_dotenv_value(target_env, "GEMINI_API_KEY"),
        root_dir=target_config.parent.resolve(),
    )


def _toml_val(val: Any) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, (int, float)):
        return str(val)
    if isinstance(val, str):
        return json.dumps(val, ensure_ascii=False)
    if isinstance(val, list):
        return "[" + ", ".join(_toml_val(item) for item in val) + "]"
    return json.dumps(str(val), ensure_ascii=False)


def save_config(cfg: AppConfig, config_path: Path | None = None) -> Path:
    """Simpan konfigurasi aplikasi ke config.toml tanpa menulis rahasia API key."""
    target = config_path or (cfg.root_dir / "config.toml")
    target.parent.mkdir(parents=True, exist_ok=True)

    sections: list[tuple[str, list[tuple[str, Any]]]] = [
        (
            "udp",
            [
                ("listen_host", cfg.udp.listen_host),
                ("listen_port", cfg.udp.listen_port),
                ("format", cfg.udp.format),
                ("lapdata_swap_status_grid", cfg.udp.lapdata_swap_status_grid),
            ],
        ),
        (
            "forwarder",
            [
                ("enabled", cfg.forwarder.enabled),
                ("targets", list(cfg.forwarder.targets)),
            ],
        ),
        (
            "recorder",
            [
                ("enabled", cfg.recorder.enabled),
                ("folder", cfg.recorder.folder),
            ],
        ),
        (
            "api",
            [
                ("host", cfg.api.host),
                ("port", cfg.api.port),
            ],
        ),
        ("trace", [("resample_m", cfg.trace.resample_m)]),
        ("store", [("db_path", cfg.store.db_path)]),
        (
            "coach",
            [
                ("enabled", cfg.coach.enabled),
                ("min_time_loss_s", cfg.coach.min_time_loss_s),
                ("cue_lead_m", cfg.coach.cue_lead_m),
                ("quiet_gap_s", cfg.coach.quiet_gap_s),
                ("reference", cfg.coach.reference),
                ("lockup_slip_threshold", cfg.coach.lockup_slip_threshold),
                ("wheelspin_slip_threshold", cfg.coach.wheelspin_slip_threshold),
                ("min_consistent_laps", int(cfg.coach.min_consistent_laps)),
                ("exclude_race_lap1_reference", bool(cfg.coach.exclude_race_lap1_reference)),
            ],
        ),
        (
            "engineer",
            [
                ("model", cfg.engineer.model),
                ("fallback_models", list(cfg.engineer.fallback_models)),
                ("max_words", cfg.engineer.max_words),
                ("max_output_tokens", cfg.engineer.max_output_tokens),
                ("thinking_level", cfg.engineer.thinking_level),
                ("timeout_s", cfg.engineer.timeout_s),
                ("radio_chatter", cfg.engineer.radio_chatter),
            ],
        ),
        (
            "voice",
            [
                ("stt_engine", cfg.voice.stt_engine),
                ("stt_model", cfg.voice.stt_model),
                ("stt_language", cfg.voice.stt_language),
                ("stt_device", cfg.voice.stt_device),
                ("stt_compute_type", cfg.voice.stt_compute_type),
                ("stt_cpu_threads", int(cfg.voice.stt_cpu_threads)),
                ("tts_engine", cfg.voice.tts_engine),
                ("edge_voice", cfg.voice.edge_voice),
                ("edge_rate", cfg.voice.edge_rate),
                ("edge_timeout_s", float(cfg.voice.edge_timeout_s)),
                ("piper_voice", cfg.voice.piper_voice),
                ("piper_executable", cfg.voice.piper_executable),
                ("volume", round(float(cfg.voice.volume), 3)),
                ("latency_target_s", cfg.voice.latency_target_s),
                ("min_ptt_duration_s", float(cfg.voice.min_ptt_duration_s)),
            ],
        ),
        (
            "ptt",
            [
                ("device", cfg.ptt.device),
                ("joystick_name_contains", cfg.ptt.joystick_name_contains),
                ("joystick_fallback_names", list(cfg.ptt.joystick_fallback_names)),
                ("joystick_button", cfg.ptt.joystick_button),
                ("keyboard_key", cfg.ptt.keyboard_key),
            ],
        ),
            (
                "alerts",
                [
                    ("enabled", cfg.alerts.enabled),
                    ("tyre_wear_pct", cfg.alerts.tyre_wear_pct),
                    ("tyre_temp_high_c", cfg.alerts.tyre_temp_high_c),
                    ("tyre_temp_hysteresis_c", cfg.alerts.tyre_temp_hysteresis_c),
                    ("tyre_temp_sustain_s", cfg.alerts.tyre_temp_sustain_s),
                    ("tyre_temp_cooldown_s", cfg.alerts.tyre_temp_cooldown_s),
                    ("brake_temp_high_c", cfg.alerts.brake_temp_high_c),
                    ("brake_temp_hysteresis_c", cfg.alerts.brake_temp_hysteresis_c),
                    ("brake_temp_sustain_s", cfg.alerts.brake_temp_sustain_s),
                    ("brake_temp_cooldown_s", cfg.alerts.brake_temp_cooldown_s),
                    ("fuel_laps_margin", cfg.alerts.fuel_laps_margin),
                    ("fuel_low_cooldown_s", cfg.alerts.fuel_low_cooldown_s),
                    ("drs_gap_s", cfg.alerts.drs_gap_s),
                    ("drs_sustain_s", cfg.alerts.drs_sustain_s),
                    ("drs_cooldown_s", cfg.alerts.drs_cooldown_s),
                    ("rain_warning_min", cfg.alerts.rain_warning_min),
                ],
            ),
        (
            "dashboard",
            [
                ("steering_lock_deg", int(cfg.dashboard.steering_lock_deg)),
            ],
        ),
    ]

    lines = ["# Konfigurasi F1 25 Race Engineer (disimpan otomatis)."]
    for sec_name, items in sections:
        lines.append("")
        lines.append(f"[{sec_name}]")
        for key, val in items:
            lines.append(f"{key} = {_toml_val(val)}")
    lines.append("")

    target.write_text("\n".join(lines), encoding="utf-8")
    return target
