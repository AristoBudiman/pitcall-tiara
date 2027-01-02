"""Pintu kecil untuk PitCall: memasukkan ucapan Race Engineer ke antrean suara yang sudah ada, dan
membaca daftar setir tanpa membuat SDL crash.

Hanya dipasang bila variabel lingkungan PITWALL_UCAP=1 (lihat app/main.py), dan hanya menerima dari komputer ini.
"""

from __future__ import annotations

import importlib.util
import ipaddress
import logging
import sys
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as Habis
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.bahasa import Kalimat
from app.voice.queue import VoicePriority

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/pitwall")


def daftar_setir_aman(baca: Callable[[], list[str]], umur_s: float = 10.0, batas_s: float = 4.0) -> Callable[[], list[str]]:
    """Bungkus `list_detected_joysticks`: semua panggilan SDL di satu thread, dan hasilnya diingat sebentar.

    Endpoint status suara berjalan di thread HTTP yang berganti-ganti. Dua permintaan bersamaan membuat yang satu
    memanggil `pygame.quit()` saat yang lain masih membaca, lalu SDL2.dll macet atau crash (0xC0000005).
    """
    satu, kunci = ThreadPoolExecutor(1, thread_name_prefix="daftar-setir"), threading.Lock()
    ingat: dict[str, Any] = {"t": -1e9, "nama": [], "tugas": None}

    def kerja() -> None:   # hasilnya dicatat sebelum tugasnya dianggap selesai, supaya tidak ada yang meminta dua kali
        ingat["nama"] = list(baca())
        ingat["t"] = time.monotonic()

    def aman() -> list[str]:
        with kunci:
            tugas = ingat["tugas"]
            if time.monotonic() - ingat["t"] >= umur_s and (tugas is None or tugas.done()):
                tugas = ingat["tugas"] = satu.submit(kerja)
        if tugas is not None:
            try:
                tugas.result(batas_s)
            except Habis:
                pass
        return list(ingat["nama"])

    return aman


def pasang_setir_aman() -> None:
    from app.voice import service

    if not getattr(service.list_detected_joysticks, "aman", False):
        aman = daftar_setir_aman(service.list_detected_joysticks)
        aman.aman = True  # type: ignore[attr-defined]
        service.list_detected_joysticks = aman  # type: ignore[assignment]


def pasang_kru(app: Any) -> None:
    """Pasang jawaban lokal, suara dua bahasa, dan Gemini dua bahasa dari pitwall/kru. Bila gagal, aplikasi ini tetap jalan seperti biasa."""
    f = Path(__file__).resolve().parents[3] / "pitwall" / "kru" / "__init__.py"
    try:
        if "pitwall_kru" not in sys.modules:
            spec = importlib.util.spec_from_file_location("pitwall_kru", f, submodule_search_locations=[str(f.parent)])
            assert spec is not None and spec.loader is not None
            sys.modules["pitwall_kru"] = modul = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(modul)
        importlib.import_module("pitwall_kru.pasang").pasang(app)
    except Exception:
        from app import bahasa

        bahasa.pasang(None, None)
        logger.exception("Bagian PitCall tidak terpasang; aplikasi telemetri tetap berjalan seperti biasa")


def _kru(request: Request) -> Any:
    kru = getattr(request.app.state, "pitwall_kru", None)
    if kru is None:
        raise HTTPException(status_code=503, detail="Bagian PitCall tidak terpasang")
    return kru


class UcapanPayload(BaseModel):
    teks: str = Field(min_length=1, max_length=200)
    kunci: str = Field(default="rapat", max_length=40)
    bahasa: str = Field(default="", max_length=5)
    pesan: dict[str, Any] | None = None
    genting: bool = False


class BahasaPayload(BaseModel):
    bahasa: str = Field(min_length=2, max_length=5)
    suara: str = Field(default="", max_length=60)


class RencanaPayload(BaseModel):
    uid: str = Field(default="", max_length=40)
    rencana: dict[str, Any]
    alasan: dict[str, Any] | None = None
    ban: str = Field(default="", max_length=12)


class LintasPayload(BaseModel):
    uid: str = Field(default="", max_length=40)
    isi: dict[str, Any] | None = None


class BisuPayload(BaseModel):
    bisu: bool


def _pastikan_lokal(request: Request) -> None:
    try:
        lokal = ipaddress.ip_address(request.client.host if request.client else "").is_loopback
    except ValueError:
        lokal = False
    if not lokal or request.headers.get("origin"):
        raise HTTPException(status_code=403, detail="Hanya untuk proses di komputer ini")


@router.post("/bisu")
def bisukan(request: Request, body: BisuPayload) -> dict[str, Any]:
    """Volume antrean suara menjadi nol selama bisu, lalu kembali. Setelan tersimpan tidak diubah."""
    _pastikan_lokal(request)
    q, st = request.app.state.voice_queue, request.app.state
    lama = getattr(st, "pitwall_volume", None)
    if body.bisu and lama is None:
        st.pitwall_volume = q.volume
        q.set_volume(0.0)
    elif not body.bisu and lama is not None:
        st.pitwall_volume = None
        q.set_volume(lama)
    return {"bisu": body.bisu, "volume": q.volume}


@router.post("/ucap")
def ucapkan(request: Request, body: UcapanPayload) -> dict[str, Any]:
    """Prioritas UPDATE: di bawah jawaban push-to-talk dan peringatan kritis; basi dan dobel dibuang oleh antrean. Genting (akan dilewati mobil yang unggul satu lap): CRITICAL."""
    _pastikan_lokal(request)
    msg = request.app.state.voice_queue.enqueue(
        VoicePriority.CRITICAL if body.genting else VoicePriority.UPDATE, "pitwall", Kalimat(body.teks, body.pesan, body.bahasa), metadata={"dedup_key": f"pitwall:{body.kunci}"}
    )
    return {"id": msg.id}


@router.post("/bahasa")
def bahasa_kru(request: Request, body: BahasaPayload) -> dict[str, Any]:
    """Bahasa kru dan suaranya, berlaku mulai kalimat berikutnya. config.toml tidak disentuh."""
    _pastikan_lokal(request)
    kru = _kru(request)
    kru.pakai_bahasa(body.bahasa, body.suara)
    return {"bahasa": kru.keadaan.bahasa, "cadangan": kru.suara.cadangan_terpasang()}


@router.post("/rencana")
def rencana(request: Request, body: RencanaPayload) -> dict[str, Any]:
    """Rencana strategi yang sedang tampil di layar, supaya jawaban push-to-talk tidak pernah berbeda darinya."""
    _pastikan_lokal(request)
    _kru(request).keadaan.terima_rencana(body.model_dump())
    return {"diterima": True}


@router.post("/lintas")
def lintas(request: Request, body: LintasPayload) -> dict[str, Any]:
    """Mobil di sekitar pemain di lintasan (yang di-lap dan yang akan melewati), untuk jawaban push-to-talk."""
    _pastikan_lokal(request)
    _kru(request).keadaan.terima_lintas(body.model_dump())
    return {"diterima": True}


@router.post("/kunci")
def kunci_berganti(request: Request) -> dict[str, Any]:
    """Key Gemini dipasang, diganti, atau dihapus. Key-nya sendiri tidak pernah lewat sini; dibaca dari brankas Windows."""
    _pastikan_lokal(request)
    return {"gemini": _kru(request).key_berganti()}


@router.get("/suara")
def suara_windows(request: Request, periksa: bool = False) -> dict[str, Any]:
    """Apakah Windows punya suara untuk bahasa kru."""
    _pastikan_lokal(request)
    return _kru(request).suara.suara_windows(periksa)


@router.post("/suara")
def coba_suara(request: Request) -> dict[str, Any]:
    """Satu kalimat contoh lewat antrean yang sama dengan radio, atas permintaan pemakai."""
    _pastikan_lokal(request)
    kru = _kru(request)
    x = kru.suara.suara_windows(True)
    if x["ada"] is not False:
        pesan = {"k": "ucap.coba_suara"}
        kalimat = Kalimat(kru.ucapkan(pesan), pesan, x["bahasa"])
        request.app.state.voice_queue.enqueue(VoicePriority.ENGINEER, "pitwall", kalimat, metadata={"dedup_key": "pitwall:coba"})
    return x


@router.post("/setir")
def cari_setir(request: Request) -> dict[str, Any]:
    """Menunggu satu tombol setir ditekan lalu memakainya untuk radio."""
    _pastikan_lokal(request)
    return _kru(request).cari_setir()


@router.post("/dengar")
def siapkan_dengar(request: Request) -> dict[str, Any]:
    """Pengenal ucapan baru selesai diunduh: muat sekarang, supaya pertanyaan pertama tidak menunggu."""
    _pastikan_lokal(request)
    kru = _kru(request)
    threading.Thread(target=kru.otak.dengar.warmup, name="kru-dengar", daemon=True).start()
    return {"bisa": kru.otak.dengar.bisa}


@router.get("/kunci")
def keadaan_kunci(request: Request) -> dict[str, Any]:
    """Apakah Gemini sedang dipakai, dan bila tidak, sebabnya. Key-nya tidak pernah ikut."""
    _pastikan_lokal(request)
    otak = _kru(request).otak
    return {"gemini": otak.ada_gemini, "halangan": otak.halangan}
