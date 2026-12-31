"""Endpoint ucapan PitCall: mati secara default, lokal saja, dan prioritasnya di bawah engineer dan peringatan."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import AppConfig
from app.main import create_app
from app.voice.queue import VoicePriority


@pytest.fixture(autouse=True)
def terpisah(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Key pemakai di brankas Windows tidak dibaca, dan kait bahasa dilepas lagi sesudahnya."""
    from app import bahasa

    monkeypatch.setenv("PITWALL_BRANKAS", "mati")
    monkeypatch.setenv("PITWALL_DATA", str(tmp_path / "data"))
    yield
    bahasa.pasang(None, None)


def _app(tmp_path: Path):
    return create_app(AppConfig(root_dir=tmp_path), enable_udp=False, db_path=tmp_path / "t.db")


def test_mati_secara_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PITWALL_UCAP", raising=False)
    with TestClient(_app(tmp_path), client=("127.0.0.1", 5000)) as c:
        assert c.post("/api/pitwall/ucap", json={"teks": "Box lap ini."}).status_code == 404


def test_masuk_antrean_dengan_prioritas_update_dan_dedup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PITWALL_UCAP", "1")
    app = _app(tmp_path)
    with TestClient(app, client=("127.0.0.1", 5000)) as c:
        app.state.voice_queue.stop_worker()
        a = c.post("/api/pitwall/ucap", json={"teks": "Box lap ini.", "kunci": "jendela_pit"})
        b = c.post("/api/pitwall/ucap", json={"teks": "Box lap depan.", "kunci": "jendela_pit"})
        assert a.status_code == b.status_code == 200 and a.json()["id"] == b.json()["id"]
        msg = app.state.voice_queue.pop_next()
        assert msg is not None and msg.text == "Box lap depan." and msg.source == "pitwall"
        assert msg.priority == VoicePriority.UPDATE > VoicePriority.CRITICAL > VoicePriority.ENGINEER
        assert c.post("/api/pitwall/ucap", json={"teks": ""}).status_code == 422
        assert c.post("/api/pitwall/ucap", json={"teks": "x"}, headers={"origin": "http://localhost:5180"}).status_code == 403


def test_ditolak_dari_perangkat_lain(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PITWALL_UCAP", "1")
    with TestClient(_app(tmp_path), client=("192.168.1.9", 5000)) as c:
        assert c.post("/api/pitwall/ucap", json={"teks": "Box."}).status_code == 403


def test_daftar_setir_satu_thread_dan_diingat() -> None:
    """Permintaan bersamaan tidak boleh menyentuh SDL dari dua thread sekaligus."""
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor

    from app.api.pitwall import daftar_setir_aman

    thread: set[int] = set()
    bersamaan, terbanyak, panggil = 0, 0, 0

    def baca() -> list[str]:
        nonlocal bersamaan, terbanyak, panggil
        thread.add(threading.get_ident())
        bersamaan += 1
        panggil += 1
        terbanyak = max(terbanyak, bersamaan)
        time.sleep(0.05)
        bersamaan -= 1
        return ["Fantech"]

    aman = daftar_setir_aman(baca, umur_s=0.2)
    with ThreadPoolExecutor(8) as p:
        assert list(p.map(lambda _: aman(), range(24))) == [["Fantech"]] * 24
    assert terbanyak == 1 and len(thread) == 1 and panggil <= 3
    time.sleep(0.25)
    aman()
    assert len(thread) == 1


def test_daftar_setir_macet_tidak_menahan_permintaan() -> None:
    import threading

    from app.api.pitwall import daftar_setir_aman

    buka = threading.Event()
    aman = daftar_setir_aman(lambda: [str(buka.wait(5))], batas_s=0.05)
    assert aman() == [] and aman() == []
    buka.set()


def test_bisu_sementara_lalu_volume_kembali(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PITWALL_UCAP", "1")
    app = _app(tmp_path)
    with TestClient(app, client=("127.0.0.1", 5000)) as c:
        q = app.state.voice_queue
        awal = q.volume
        assert awal > 0
        for _ in range(2):
            assert c.post("/api/pitwall/bisu", json={"bisu": True}).json()["volume"] == 0
        for _ in range(2):
            assert c.post("/api/pitwall/bisu", json={"bisu": False}).json()["volume"] == awal
        assert c.post("/api/pitwall/bisu", json={"bisu": True}, headers={"origin": "https://jahat.example"}).status_code == 403
