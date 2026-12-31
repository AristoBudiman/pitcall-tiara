"""Pengujian Fase 4: FastAPI REST, WebSocket /ws/live, dan end-to-end replay sesi sintetis."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import AlertsConfig, AppConfig, ForwarderConfig, RecorderConfig, UdpConfig
from app.main import create_app


def test_api_rest_and_websocket_basic(tmp_path) -> None:
    cfg = AppConfig(
        udp=UdpConfig(listen_host="127.0.0.1", listen_port=0, format=2025),
        forwarder=ForwarderConfig(enabled=False),
        recorder=RecorderConfig(enabled=False, folder=str(tmp_path / "rec")),
        alerts=AlertsConfig(tyre_wear_pct=65.0, tyre_temp_high_c=112.0),
        root_dir=tmp_path,
    )
    app = create_app(cfg, enable_udp=False, db_path=tmp_path / "api_basic.db", ws_hz=40.0)

    with TestClient(app) as client:
        r_health = client.get("/api/health")
        assert r_health.status_code == 200
        assert r_health.json()["status"] == "ok"

        r_thresh = client.get("/api/config/thresholds")
        assert r_thresh.status_code == 200
        assert r_thresh.json()["tyre_wear_pct"] == 65.0
        assert r_thresh.json()["tyre_temp_high_c"] == 112.0

        r_live = client.get("/api/live")
        assert r_live.status_code == 200
        assert r_live.json()["connected"] is False

        assert client.get("/api/sessions").json() == []
        assert client.get("/api/sessions/999").status_code == 404
        assert client.get("/api/laps/999").status_code == 404
        assert client.get("/api/laps/999/trace").status_code == 404
        assert client.get("/api/laps/best", params={"track_id": 3}).status_code == 404

        with client.websocket_connect("/ws/live") as ws:
            snap = ws.receive_json()
            assert "session" in snap
            assert "player" in snap
            assert "cars" in snap
            assert "events" in snap
            assert snap["player"]["wheels"]["order"] == ["RL", "RR", "FL", "FR"]


def test_end_to_end_replay_synth_session_ws_and_rest(tmp_path) -> None:
    import asyncio
    import time

    from tools.replay import replay_recording
    from tools.synth_session import write_synth_session

    bin_path = tmp_path / "e2e_session.bin"
    sim = write_synth_session(
        bin_path,
        target_player_laps=2,
        tick_hz=20.0,
        packet_format=2025,
        num_active_cars=22,
        enable_safety_car=True,
        safety_car_lap=2,
        enable_pit_stop=True,
        pit_lap=2,
        session_uid=0xE2E0202500000001,
    )

    cfg = AppConfig(
        udp=UdpConfig(listen_host="127.0.0.1", listen_port=0, format=2025),
        forwarder=ForwarderConfig(enabled=False),
        recorder=RecorderConfig(enabled=False, folder=str(tmp_path / "rec")),
        root_dir=tmp_path,
    )
    app = create_app(cfg, enable_udp=True, db_path=tmp_path / "e2e.db", ws_hz=50.0)

    with TestClient(app) as client:
        receiver = app.state.receiver
        assert receiver is not None
        port = receiver.bound_port
        assert port > 0

        sent = asyncio.run(
            replay_recording(
                bin_path,
                host="127.0.0.1",
                port=port,
                speed="max",
                batch_yield=4,
            )
        )
        assert sent == len(sim.packets)

        # Tunggu sebentar sampai semua datagram di-ingest ke state & SQLite
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            laps_now = client.get("/api/laps").json()
            if (
                app.state.live_state.packets_processed >= len(sim.packets)
                and len(laps_now) == len(sim.player_completed_laps_ms)
            ):
                break
            time.sleep(0.05)

        assert app.state.live_state.packets_processed >= int(len(sim.packets) * 0.98)

        with client.websocket_connect("/ws/live") as ws:
            snap = ws.receive_json()

        assert snap["connected"] is True
        assert snap["packets_processed"] > 0

        # 1. Panel Live Driving
        player = snap["player"]
        assert player["speed"] > 0
        assert 1 <= player["gear"] <= 8
        assert player["rpm"] > 0
        assert 0 <= player["rev_lights_percent"] <= 100
        assert 0.0 <= player["throttle"] <= 1.0
        assert 0.0 <= player["brake"] <= 1.0
        assert player["ers_store_energy"] > 0
        assert player["fuel_in_tank"] > 0
        wheels = player["wheels"]
        assert wheels["order"] == ["RL", "RR", "FL", "FR"]
        assert len(wheels["surface_temp"]) == 4
        assert len(wheels["inner_temp"]) == 4
        assert len(wheels["pressure"]) == 4
        assert len(wheels["wear"]) == 4
        assert len(wheels["brake_temp"]) == 4

        # 2. Panel Race / Timing
        cars = snap["cars"]
        assert len(cars) == 22
        assert [c["position"] for c in cars] == list(range(1, 23))
        assert any(c["x"] != 0.0 or c["z"] != 0.0 for c in cars)
        assert len(snap["track_outline"]) >= 20
        assert len(snap["events"]) >= 3

        # 3. Panel Strategi
        sess = snap["session"]
        assert len(sess["weather_forecast"]) > 0
        assert sess["track_temperature"] > 0
        assert sess["air_temperature"] > 0
        assert sess["num_safety_car_periods"] == 1
        assert sess["pit_stop_window_ideal_lap"] > 0
        assert sess["pit_stop_window_latest_lap"] >= sess["pit_stop_window_ideal_lap"]
        assert sess["pit_stop_rejoin_position"] > 0

        # 4. Panel Kerusakan
        dmg = player["damage"]
        for key in (
            "front_left_wing",
            "front_right_wing",
            "rear_wing",
            "floor",
            "diffuser",
            "sidepod",
            "gearbox",
            "engine",
            "engine_mguh_wear",
            "engine_es_wear",
            "engine_ce_wear",
            "engine_ice_wear",
            "engine_mguk_wear",
            "engine_tc_wear",
            "drs_fault",
            "ers_fault",
            "engine_blown",
            "engine_seized",
        ):
            assert key in dmg
        assert len(wheels["tyre_damage"]) == 4
        assert len(wheels["brake_damage"]) == 4

        # Verifikasi REST API
        sessions = client.get("/api/sessions").json()
        assert len(sessions) == 1
        uid = sessions[0]["session_uid"]

        detail = client.get(f"/api/sessions/{uid}")
        assert detail.status_code == 200
        detail_json = detail.json()
        assert len(detail_json["laps"]) == len(sim.player_completed_laps_ms)
        assert [l["lap_time_ms"] for l in detail_json["laps"]] == list(sim.player_completed_laps_ms)

        best_resp = client.get("/api/laps/best", params={"track_id": sess["track_id"]})
        assert best_resp.status_code == 200
        assert best_resp.json()["lap_time_ms"] == min(sim.player_completed_laps_ms)

        lap_id = detail_json["laps"][0]["id"]
        trace_resp = client.get(f"/api/laps/{lap_id}/trace")
        assert trace_resp.status_code == 200
        trace_json = trace_resp.json()
        assert trace_json["step_m"] == 2.0
        assert len(trace_json["distances"]) > 500

        events_resp = client.get(f"/api/events/{uid}")
        assert events_resp.status_code == 200
        assert len(events_resp.json()) >= 3


def test_frontend_dist_build_smoke() -> None:
    from pathlib import Path

    dist_dir = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    index_html = dist_dir / "index.html"
    assert index_html.exists(), "frontend/dist/index.html belum dibangun (jalankan npm run build)"
    html_text = index_html.read_text(encoding="utf-8")
    assert '<div id="root"></div>' in html_text
    assets_dir = dist_dir / "assets"
    assert assets_dir.exists()
    assert any(assets_dir.glob("*.js"))
    assert any(assets_dir.glob("*.css"))
