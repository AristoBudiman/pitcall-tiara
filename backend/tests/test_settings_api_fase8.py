"""Tes Fase 8.2: save_config, GET/PUT /api/settings, dan validasi pengaturan."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.config import AppConfig, load_config, save_config
from app.main import create_app


def test_save_config_round_trip_without_leaking_secret(tmp_path: Path) -> None:
    cfg_path = tmp_path / "config.toml"
    env_path = tmp_path / ".env"
    env_path.write_text("GEMINI_API_KEY=secret_do_not_save\n", encoding="utf-8")

    cfg = AppConfig(root_dir=tmp_path, gemini_api_key="secret_do_not_save")
    cfg.udp.listen_port = 20888
    cfg.udp.format = 2026
    cfg.forwarder.enabled = True
    cfg.forwarder.targets = ["127.0.0.1:20778", "127.0.0.1:20779"]
    cfg.voice.volume = 0.65
    cfg.ptt.device = "keyboard"
    cfg.ptt.keyboard_key = "f9"
    cfg.coach.min_time_loss_s = 0.25

    saved = save_config(cfg, config_path=cfg_path)
    assert saved == cfg_path
    raw_text = cfg_path.read_text(encoding="utf-8")
    assert "secret_do_not_save" not in raw_text

    reloaded = load_config(config_path=cfg_path, env_path=env_path)
    assert reloaded.udp.listen_port == 20888
    assert reloaded.udp.format == 2026
    assert reloaded.forwarder.enabled is True
    assert reloaded.forwarder.targets == ["127.0.0.1:20778", "127.0.0.1:20779"]
    assert reloaded.voice.volume == 0.65
    assert reloaded.ptt.keyboard_key == "f9"
    assert reloaded.coach.min_time_loss_s == 0.25
    assert reloaded.gemini_api_key == "secret_do_not_save"


def test_settings_rest_api_get_put_and_validation(tmp_path: Path) -> None:
    cfg_path = tmp_path / "settings.toml"
    app = create_app(
        AppConfig(root_dir=tmp_path),
        enable_udp=False,
        db_path=tmp_path / "settings.db",
        config_path=cfg_path,
    )

    with TestClient(app) as client:
        res_get = client.get("/api/settings")
        assert res_get.status_code == 200
        initial = res_get.json()
        assert initial["udp"]["format"] == 2025
        assert "gemini_api_key" not in initial

        # 1. Ubah cerewet pelatih & volume saja -> restart_required = False
        res_soft = client.put(
            "/api/settings",
            json={
                "coach": {
                    "enabled": True,
                    "min_time_loss_s": 0.25,
                    "cue_lead_m": 220.0,
                    "quiet_gap_s": 1.2,
                    "reference": "ideal",
                },
                "voice": {
                    "stt_model": initial["voice"]["stt_model"],
                    "stt_language": initial["voice"]["stt_language"],
                    "tts_engine": initial["voice"]["tts_engine"],
                    "piper_voice": initial["voice"]["piper_voice"],
                    "piper_executable": initial["voice"]["piper_executable"],
                    "volume": 0.55,
                    "latency_target_s": 2.5,
                },
            },
        )
        assert res_soft.status_code == 200
        assert res_soft.json()["restart_required"] is False
        assert app.state.coach.config.min_time_loss_s == 0.25
        assert app.state.coach.config.reference == "ideal"
        assert app.state.voice_queue.volume == 0.55

        # 2. Ubah port, format 2026, forwarder, PTT -> restart_required = True & tersimpan ke TOML
        res_udp = client.put(
            "/api/settings",
            json={
                "udp": {
                    "listen_host": "127.0.0.1",
                    "listen_port": 20999,
                    "format": 2026,
                    "lapdata_swap_status_grid": "auto",
                },
                "forwarder": {
                    "enabled": True,
                    "targets": ["127.0.0.1:20778"],
                },
                "ptt": {
                    "device": "joystick",
                    "joystick_name_contains": "Fantech",
                    "joystick_button": 5,
                    "keyboard_key": "f8",
                },
            },
        )
        assert res_udp.status_code == 200
        body = res_udp.json()
        assert body["restart_required"] is True
        assert body["settings"]["udp"]["listen_port"] == 20999
        assert body["settings"]["udp"]["format"] == 2026
        assert body["settings"]["forwarder"]["enabled"] is True
        assert body["settings"]["ptt"]["joystick_button"] == 5

        reloaded = load_config(config_path=cfg_path)
        assert reloaded.udp.listen_port == 20999
        assert reloaded.udp.format == 2026
        assert reloaded.forwarder.enabled is True
        assert reloaded.ptt.joystick_button == 5
        assert reloaded.voice.volume == 0.55

        # 3. Validasi format UDP tidak valid -> 422
        bad = client.put(
            "/api/settings",
            json={
                "udp": {
                    "listen_host": "127.0.0.1",
                    "listen_port": 20777,
                    "format": 2024,
                    "lapdata_swap_status_grid": "auto",
                }
            },
        )
        assert bad.status_code == 422

        # 4. Update dashboard.steering_lock_deg -> tersimpan & muncul di /api/config/thresholds
        dash_res = client.put("/api/settings", json={"dashboard": {"steering_lock_deg": 400}})
        assert dash_res.status_code == 200
        assert dash_res.json()["settings"]["dashboard"]["steering_lock_deg"] == 400
        assert dash_res.json()["restart_required"] is False
        thresh = client.get("/api/config/thresholds").json()
        assert thresh["steering_lock_deg"] == 400
        assert load_config(config_path=cfg_path).dashboard.steering_lock_deg == 400
