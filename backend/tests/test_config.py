"""Pengujian pemuat konfigurasi aplikasi."""

from pathlib import Path

import pytest

from app.config import REPO_ROOT, UdpConfig, load_config


def test_load_config_copies_example_when_missing(tmp_path: Path) -> None:
    src_example = REPO_ROOT / "config.example.toml"
    target_cfg = tmp_path / "config.toml"
    env_file = tmp_path / ".env"
    env_file.write_text("GEMINI_API_KEY=test_secret_123\n", encoding="utf-8")

    assert not target_cfg.exists()
    cfg = load_config(config_path=target_cfg, example_path=src_example, env_path=env_file)

    assert target_cfg.exists()
    assert cfg.udp.listen_host == "127.0.0.1"
    assert cfg.udp.listen_port == 20777
    assert cfg.udp.format == 2025
    assert cfg.udp.lapdata_swap_status_grid == "auto"
    assert cfg.recorder.enabled is True
    assert cfg.recordings_dir() == tmp_path.resolve() / "recordings"
    assert cfg.gemini_api_key == "test_secret_123"


def test_udp_config_validation() -> None:
    with pytest.raises(ValueError):
        UdpConfig(format=2024)
    with pytest.raises(ValueError):
        UdpConfig(lapdata_swap_status_grid="invalid")  # type: ignore[arg-type]

    assert UdpConfig(lapdata_swap_status_grid=True).lapdata_swap_status_grid is True
    assert UdpConfig(lapdata_swap_status_grid=False).lapdata_swap_status_grid is False
    assert UdpConfig(format=2026).format == 2026


def test_engineer_timeout_default_and_min_10s_validation() -> None:
    """Reproduksi Bug 7: default engineer.timeout_s harus >= 10.0 dan validasi minimal 10s."""
    from app.config import EngineerConfig

    default_cfg = EngineerConfig()
    assert default_cfg.timeout_s >= 10.0

    with pytest.raises(ValueError):
        EngineerConfig(timeout_s=8.0)

    assert EngineerConfig(timeout_s=10.0).timeout_s == 10.0
    assert EngineerConfig(timeout_s=15.0).timeout_s == 15.0

