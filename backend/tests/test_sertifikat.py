"""Sertifikat Windows untuk Edge TTS dan Gemini, dan sebab kegagalan di push-to-talk. Tanpa internet, API key, atau bunyi."""

from __future__ import annotations

import datetime as dt
import socket
import ssl
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

import pytest

from app.config import AppConfig
from app.engineer.llm import RADIO_ERROR_REPLY, BaseEngineerLlm, EngineerReply, failure_cause
from app.sertifikat import pakai_sertifikat_windows
from app.voice import tts as tts_mod
from app.voice.tts import EdgeTtsEngine, MockTtsEngine, PiperTtsEngine

truststore = pytest.importorskip("truststore")
BACKEND = Path(__file__).resolve().parents[1]


@pytest.fixture
def terpasang() -> Any:
    sudah = issubclass(ssl.SSLContext, truststore.SSLContext)
    assert pakai_sertifikat_windows() is True
    yield
    if not sudah:
        truststore.extract_from_ssl()


def test_pemeriksaan_sertifikat_tetap_menyala(terpasang: None) -> None:
    ctx = ssl.create_default_context()
    assert isinstance(ctx, truststore.SSLContext)
    assert ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname is True
    assert pakai_sertifikat_windows() is True  # dipanggil dua kali tidak merusak apa pun
    assert ssl.create_default_context().verify_mode == ssl.CERT_REQUIRED


def test_sertifikat_tak_dikenal_tetap_ditolak(terpasang: None, tmp_path: Path) -> None:
    """Server lokal dengan sertifikat buatan sendiri, yang tidak ada di Windows, tidak boleh diterima."""
    x509 = pytest.importorskip("cryptography.x509")
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import NameOID

    kunci = ec.generate_private_key(ec.SECP256R1())
    nama = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    kini = dt.datetime.now(dt.timezone.utc)
    sert = (
        x509.CertificateBuilder().subject_name(nama).issuer_name(nama).public_key(kunci.public_key())
        .serial_number(x509.random_serial_number()).not_valid_before(kini - dt.timedelta(days=1)).not_valid_after(kini + dt.timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), critical=False).sign(kunci, hashes.SHA256())
    )
    berkas = tmp_path / "s.pem"
    berkas.write_bytes(
        kunci.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
        + sert.public_bytes(serialization.Encoding.PEM)
    )
    server = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    server.load_cert_chain(berkas)
    dengar = socket.create_server(("127.0.0.1", 0))

    def layani() -> None:
        try:
            s, _ = dengar.accept()
            with server.wrap_socket(s, server_side=True) as t:
                t.recv(1)
        except OSError:
            pass

    threading.Thread(target=layani, daemon=True).start()
    with pytest.raises(ssl.SSLCertVerificationError) as galat, socket.create_connection(dengar.getsockname(), timeout=5) as s:
        ssl.create_default_context().wrap_socket(s, server_hostname="localhost")
    dengar.close()
    assert failure_cause(galat.value) == "Sertifikat Gemini ditolak, cek antivirus."


def test_paket_hilang_tidak_menghentikan_aplikasi(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "truststore", None)
    assert pakai_sertifikat_windows() is False
    assert ssl.create_default_context().verify_mode == ssl.CERT_REQUIRED


def test_edge_tts_memakai_sertifikat_windows_saat_aplikasi_menyala() -> None:
    """edge_tts membuat konteksnya sekali saat diimpor, jadi urutannya penting. Diperiksa di proses baru."""
    pytest.importorskip("edge_tts", reason="edge-tts tidak ikut terpasang; pilihan tambahan")
    naskah = (
        "import sys, app.main as m\n"
        "assert 'edge_tts' not in sys.modules, 'edge_tts terimpor sebelum sertifikat dipasang'\n"
        "m.pakai_sertifikat_windows()\n"
        "import truststore, edge_tts.communicate as c, ssl\n"
        "assert isinstance(c._SSL_CTX, truststore.SSLContext) and c._SSL_CTX.verify_mode == ssl.CERT_REQUIRED\n"
    )
    r = subprocess.run([sys.executable, "-c", naskah], cwd=BACKEND, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr[-800:]


class _Berkode(Exception):
    def __init__(self, code: int, msg: str = "") -> None:
        super().__init__(msg)
        self.code = code


@pytest.mark.parametrize(
    ("exc", "sebab"),
    [
        (ssl.SSLCertVerificationError(1, "[SSL: CERTIFICATE_VERIFY_FAILED] unable to get local issuer certificate"), "Sertifikat Gemini ditolak, cek antivirus."),
        (OSError(11001, "getaddrinfo failed"), "Internet putus."),
        (ConnectionRefusedError("connection refused"), "Internet putus."),
        (TimeoutError("Gemini timeout (> 10.0s)"), "Gemini terlalu lama menjawab."),
        (_Berkode(429, "RESOURCE_EXHAUSTED"), "Kuota Gemini habis."),
        (_Berkode(400, "API key not valid"), "Kunci Gemini ditolak."),
        (_Berkode(503, "UNAVAILABLE"), "Gemini sedang penuh."),
        (ValueError("lain-lain"), ""),
    ],
)
def test_sebab_yang_diucapkan(exc: Exception, sebab: str) -> None:
    assert failure_cause(exc) == sebab
    bungkus = RuntimeError("permintaan gagal")
    bungkus.__cause__ = exc
    assert failure_cause(bungkus) == sebab


@pytest.mark.parametrize("sebab", ["Internet putus.", "Kuota Gemini habis."])
def test_push_to_talk_menyebut_sebab(sebab: str, tmp_path: Path) -> None:
    from app.engineer.tools import EngineerToolbox
    from app.state.live_state import LiveState
    from app.voice.ptt import MockPttController
    from app.voice.queue import VoiceQueue
    from app.voice.service import VoiceEngineerService
    from app.voice.stt import MockAudioRecorder, MockSttEngine

    putus = sebab == "Internet putus."

    class _Gagal(BaseEngineerLlm):
        def ask(self, question: str, *, on_sentence: Any = None) -> EngineerReply:
            return EngineerReply(question=question, answer=RADIO_ERROR_REPLY, network_error=putus, cause=sebab)

        def ask_audio(self, wav_bytes: bytes, *, on_sentence: Any = None) -> EngineerReply:
            return self.ask("(audio Gemini)")

    cfg = AppConfig(root_dir=tmp_path)
    cfg.voice.stt_engine = "gemini"
    antre = VoiceQueue()
    svc = VoiceEngineerService(
        config=cfg, toolbox=EngineerToolbox(state=LiveState()), voice_queue=antre, ptt=MockPttController(),
        recorder=MockAudioRecorder(), stt=MockSttEngine(["Kondisi ban?"]), llm=_Gagal(), tts=MockTtsEngine(), start_tts_worker=False,
    )
    jawab = svc.process_ptt_release().answer
    if putus:  # data lokal tetap menjawab, didahului sebabnya
        assert jawab.startswith("Internet putus. ") and RADIO_ERROR_REPLY not in jawab
    else:
        assert jawab == f"{RADIO_ERROR_REPLY}. {sebab}"


def test_suara_pindah_ke_piper_saat_sertifikat_ditolak(monkeypatch: pytest.MonkeyPatch) -> None:
    def tolak(*_: Any) -> Any:
        raise ssl.SSLCertVerificationError(1, "[SSL: CERTIFICATE_VERIFY_FAILED]")

    monkeypatch.setattr(tts_mod, "_play_wav_bytes", lambda *a, **k: pytest.fail("tidak boleh berbunyi"))
    piper = MockTtsEngine()
    mesin = EdgeTtsEngine(fallback_engine=piper, communicate_factory=tolak)
    mesin.speak("Gap ke depan 1,2.")
    assert piper.spoken_texts == ["Gap ke depan 1,2."]
    st = mesin.tts_status()
    assert st["failover_active"] is True and "CERTIFICATE_VERIFY_FAILED" in st["last_failover_reason"]


def test_piper_asli_bekerja_tanpa_internet() -> None:
    """Suara cadangan yang sebenarnya, bila modelnya ada. Hanya dibuat menjadi WAV, tidak diputar."""
    akar = BACKEND.parent
    model, exe = next(iter((akar / "voices").glob("*.onnx")), None), akar / ".venv" / "Scripts" / "piper.exe"
    if model is None or not exe.is_file():
        pytest.skip("model atau program Piper tidak ada")
    wav = PiperTtsEngine(model_path=model, executable=str(exe)).synthesize("Internet putus. Ban masih oke.")
    assert wav[:4] == b"RIFF" and tts_mod.wav_duration_seconds(wav) > 0.8
