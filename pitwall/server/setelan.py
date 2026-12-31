"""Setelan server pit wall. Default di sini; tiap nilai bisa ditimpa variabel lingkungan PITWALL_<NAMA>."""
from __future__ import annotations

import os
from dataclasses import dataclass, field, fields
from pathlib import Path

AKAR = Path(__file__).resolve().parents[1]
REPO = AKAR.parent


@dataclass(slots=True)
class Setelan:
    host: str = "127.0.0.1"
    port: int = 8100
    hulu: str = "127.0.0.1:8000"          # aplikasi telemetri lama
    mode: str = "live"                    # live | simulasi
    laju_langsung: float = 10.0           # snapshot per detik ke browser
    data: Path = field(default_factory=lambda: AKAR / "server" / "data")
    web: Path = field(default_factory=lambda: AKAR / "web" / "dist")
    replay: Path = field(default_factory=lambda: AKAR / "server" / "data" / "replay")
    config_lama: Path = field(default_factory=lambda: REPO / "config.toml")
    gemini: str = "otomatis"              # otomatis | mati (mati = selalu dialog aturan)
    ucap: bool = False                    # kirim ucapan radio ke antrean suara aplikasi lama
    rekam: bool = True
    bahasa: str = ""                      # id, en, atau otomatis; kosong = pilihan yang tersimpan di data/bahasa.json
    pemasangan: str = ""                  # "terpasang" = dari installer; dikirim aplikasi desktop supaya dua pemasangan tidak saling meminjam server
    versi: str = ""
    model: str = ""                       # folder model pengenal ucapan yang boleh diunduh; kosong = tidak ada unduhan
    batas_menyala: float = 45.0           # detik menunggu aplikasi telemetri sebelum disebut gagal
    batas_balapan: int = 8
    batas_hari: int = 40
    kecepatan_simulasi: float = 1.0
    # ambang mesin kejadian
    batas_aus: float = 65.0               # persen; di atas ini ban dianggap habis
    aus_kritis: float = 60.0
    hujan_persen: float = 45.0
    gap_undercut: float = 2.5             # detik ke mobil depan
    jeda_rapat: float = 25.0              # detik minimum antar-rapat

    @classmethod
    def dari_lingkungan(cls) -> "Setelan":
        s = cls()
        for f in fields(cls):
            v = os.environ.get(f"PITWALL_{f.name.upper()}")
            if v is None:
                continue
            lama = getattr(s, f.name)
            setattr(s, f.name, v.lower() in ("1", "true", "ya") if isinstance(lama, bool) else type(lama)(v) if not isinstance(lama, Path) else Path(v))
        return s
