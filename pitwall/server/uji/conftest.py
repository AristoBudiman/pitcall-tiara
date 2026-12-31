"""Test tidak bergantung pada bahasa Windows komputer yang menjalankannya."""
import pytest


@pytest.fixture(autouse=True)
def windows_indonesia(monkeypatch):
    from server import bahasa
    monkeypatch.setattr(bahasa, "bahasa_windows", lambda: "id")


@pytest.fixture(autouse=True)
def tanpa_key_asli(monkeypatch):
    """Tidak ada test yang membaca atau menulis key pemakai di Credential Manager."""
    monkeypatch.setenv("PITWALL_BRANKAS", "mati")
