"""Alamat penuh Piper di config.toml tetap terpakai setelah folder repo diganti nama atau dipindah."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.config import VoiceConfig
from app.voice import tts


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "voices").mkdir()
    (tmp_path / ".venv" / "Scripts").mkdir(parents=True)
    (tmp_path / "voices" / "suara.onnx").write_bytes(b"x")
    (tmp_path / ".venv" / "Scripts" / "piper.exe").write_bytes(b"x")
    monkeypatch.setattr(tts, "REPO_ROOT", tmp_path)
    return tmp_path


def test_alamat_lama_dicari_di_repo_sendiri(repo: Path, tmp_path: Path) -> None:
    lama = tmp_path / "nama-lama"
    cfg = VoiceConfig(tts_engine="piper", piper_voice=str(lama / "voices/suara.onnx"), piper_executable=str(lama / ".venv/Scripts/piper.exe"))
    m = tts._create_piper_or_mock(cfg)
    assert isinstance(m, tts.PiperTtsEngine)
    assert m.model_path == repo / "voices" / "suara.onnx"
    assert Path(m.executable) == repo / ".venv" / "Scripts" / "piper.exe"


def test_alamat_yang_masih_ada_tidak_diganti(repo: Path, tmp_path: Path) -> None:
    lain = tmp_path / "lain"
    lain.mkdir()
    for n in ("suara.onnx", "piper.exe"):
        (lain / n).write_bytes(b"x")
    m = tts._create_piper_or_mock(VoiceConfig(piper_voice=str(lain / "suara.onnx"), piper_executable=str(lain / "piper.exe")))
    assert isinstance(m, tts.PiperTtsEngine)
    assert (m.model_path, Path(m.executable)) == (lain / "suara.onnx", lain / "piper.exe")


def test_suara_yang_tidak_ada_di_mana_pun_tetap_diam(repo: Path, tmp_path: Path) -> None:
    m = tts._create_piper_or_mock(VoiceConfig(piper_voice=str(tmp_path / "x/tidak-ada.onnx")))
    assert m.is_mock
