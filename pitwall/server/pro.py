"""PitCall Pro: memeriksa lisensi tanpa internet, lalu memuat modul tambahannya.

Modulnya (pitcall_pro) tidak ada di repo ini. Tanpa modul itu, atau tanpa lisensi, semua yang gratis tetap jalan seperti biasa.
Lisensi sama untuk semua pembeli dan tidak berisi data siapa pun. Hanya bisa dipasang dari laptop: pagar di aplikasi.py menolak tulisan dari jaringan.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import importlib
import json
import logging
import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

from .gemini import konfigurasi_lama
from .setelan import AKAR, REPO

logger = logging.getLogger(__name__)
KUNCI_PUBLIK = bytes.fromhex("19b37c860db2b701f6a4cac1159b5aaeda98c650ad54fb18f6df077f1bc2d2d6")
PRODUK, EDISI = "PitCall Pro", 1   # edisi: versi besar PitCall yang dicakup
SUMBER = (AKAR, REPO.parent / "tiara-pro" / "pitcall")


class LisensiSalah(ValueError):
    """Argumennya kunci kalimat di bahasa/*.json, bagian galat."""

    def __init__(self, kunci: str, **nilai: Any) -> None:
        super().__init__(kunci)
        self.kunci, self.nilai = kunci, nilai


# --- tanda tangan Ed25519 (RFC 8032), hanya memeriksa ---
_P, _L = 2**255 - 19, 2**252 + 27742317777372353535851937790883648493
_D = -121665 * pow(121666, -1, _P) % _P


def _point(data):
    y = int.from_bytes(data, "little")
    sign, y = y >> 255, y & (1 << 255) - 1
    square = (y * y - 1) * pow(_D * y * y + 1, -1, _P) % _P
    x = pow(square, (_P + 3) // 8, _P)
    if (x * x - square) % _P:
        x = x * pow(2, (_P - 1) // 4, _P) % _P
    if y >= _P or (x * x - square) % _P or (not x and sign):
        raise ValueError("titik tidak sah")
    x = _P - x if x & 1 != sign else x
    return x, y, 1, x * y % _P


def _add(a, b):
    p, q = (a[1] - a[0]) * (b[1] - b[0]) % _P, (a[1] + a[0]) * (b[1] + b[0]) % _P
    r, s = 2 * a[3] * b[3] * _D % _P, 2 * a[2] * b[2] % _P
    e, f, g, h = q - p, s - r, s + r, q + p
    return e * f % _P, g * h % _P, f * g % _P, e * h % _P


def _times(point, n):
    out = (0, 1, 1, 0)
    while n:
        if n & 1:
            out = _add(out, point)
        point, n = _add(point, point), n >> 1
    return out


def signed(key, message, signature):
    try:
        if len(signature) != 64 or (s := int.from_bytes(signature[32:], "little")) >= _L:
            return False
        base = _point((4 * pow(5, -1, _P) % _P).to_bytes(32, "little"))
        k = int.from_bytes(hashlib.sha512(signature[:32] + key + message).digest(), "little") % _L
        left, right = _times(base, s), _add(_point(signature[:32]), _times(_point(key), k))
        return not (left[0] * right[2] - right[0] * left[2]) % _P and not (left[1] * right[2] - right[1] * left[2]) % _P
    except ValueError:
        return False


# --- lisensi ---
def baca(teks: Any, kunci: bytes | None = None) -> dict[str, Any]:
    """Isi lisensi dari berkas atau kode yang ditempel. Spasi dan baris baru di tengahnya tidak masalah."""
    m = re.fullmatch(r"([A-Za-z0-9_-]{20,2000})\.([A-Za-z0-9_-]{86})", re.sub(r"\s+", "", teks if isinstance(teks, str) else ""))
    if not m:
        raise LisensiSalah("pro_bukan")
    isi, tanda = (base64.urlsafe_b64decode(p + "=" * (-len(p) % 4)) for p in m.groups())
    try:
        x = json.loads(isi)
        produk, edisi, terbit = x["produk"], x["edisi"], x["terbit"]
    except (ValueError, KeyError, TypeError):
        raise LisensiSalah("pro_rusak") from None
    if produk != PRODUK:
        raise LisensiSalah("pro_lain", nama=str(produk)[:40])
    if not signed(kunci or KUNCI_PUBLIK, isi, tanda):
        raise LisensiSalah("pro_rusak")
    if not isinstance(edisi, int) or edisi < EDISI:
        raise LisensiSalah("pro_lama", edisi=edisi)
    return {"edisi": edisi, "terbit": str(terbit)}


class Pro:
    def __init__(self, data: Path, config: Path) -> None:
        self.berkas, self.config, self.modul, self.lisensi = data / "PitCall-Pro.lisensi", config, self._muat(), None
        try:
            self.lisensi = baca(self.berkas.read_text(encoding="ascii"))
        except (OSError, UnicodeDecodeError):
            pass
        except LisensiSalah as e:
            logger.warning("Lisensi Pro tidak dipakai: %s", e.kunci)

    @staticmethod
    def _muat() -> Any | None:
        for f in SUMBER:
            if (f / "pitcall_pro" / "__init__.py").is_file():
                if str(f) not in sys.path:
                    sys.path.append(str(f))
                try:
                    return importlib.import_module("pitcall_pro")
                except Exception:  # noqa: BLE001  modul yang rusak tidak boleh menjatuhkan garasinya
                    logger.exception("Modul Pro tidak bisa dimuat")
        return None

    @property
    def aktif(self) -> bool:
        return self.modul is not None and self.lisensi is not None

    def pasang(self, teks: Any) -> None:
        x = baca(teks)
        self.berkas.parent.mkdir(parents=True, exist_ok=True)
        self.berkas.write_text(re.sub(r"\s+", "", teks) + "\n", encoding="ascii")
        self.lisensi = x

    def lepas(self) -> None:
        self.berkas.unlink(missing_ok=True)
        self.lisensi = None

    def ringkas(self) -> dict[str, Any]:
        return {"ada": self.modul is not None, "aktif": self.aktif, "edisi": self.lisensi and self.lisensi["edisi"]}

    def database(self) -> Path | None:
        cfg = konfigurasi_lama(self.config)
        f = Path(cfg.database_path()) if cfg else None
        return f if f and f.exists() else None


def pasang(app: FastAPI, data: Path, config: Path, galat: Callable[..., JSONResponse]) -> Pro:
    pro = app.state.pro = Pro(data, config)

    @app.get("/pitwall/pro")
    async def lihat() -> dict[str, Any]:
        return pro.ringkas()

    @app.post("/pitwall/pro")
    async def beri(req: Request) -> Response:
        try:
            await asyncio.to_thread(pro.pasang, (await req.json()).get("kode"))
        except LisensiSalah as e:
            return galat(e.kunci, 422, **e.nilai)
        except (ValueError, AttributeError):
            return galat("pro_bukan", 422)
        except OSError:
            return galat("pro_simpan", 500)
        return JSONResponse(pro.ringkas())

    @app.delete("/pitwall/pro")
    async def lepas() -> Response:
        pro.lepas()
        return JSONResponse(pro.ringkas())

    @app.get("/pitwall/pro/modul.js")
    async def modul() -> Response:
        """Bagian layar dari modul Pro. Hanya disajikan bila lisensinya terpasang."""
        if not pro.aktif:
            return galat("pro_terkunci", 404)
        return Response(pro.modul.layar(), media_type="text/javascript", headers={"cache-control": "no-cache"})

    @app.get("/pitwall/pro/data/{nama}")
    async def isi(nama: str, req: Request) -> Response:
        """Tren dan laporan dari lap yang sudah tersimpan. Databasenya dibuka hanya baca."""
        if not pro.aktif or nama not in pro.modul.DATA:
            return galat("pro_terkunci", 404)
        db = await asyncio.to_thread(pro.database)
        if db is None:
            return JSONResponse(None)
        try:
            return JSONResponse(await asyncio.to_thread(pro.modul.DATA[nama], db, dict(req.query_params)))
        except (LookupError, ValueError):
            return galat("pro_data", 404)

    return pro
