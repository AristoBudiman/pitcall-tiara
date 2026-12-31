"""Menyimpan key Gemini di Credential Manager Windows: terenkripsi untuk akun Windows ini, bukan berkas.

Key tidak pernah ditulis ke setelan, log, siaran, atau pesan galat. Yang boleh keluar dari modul ini hanya empat huruf terakhir.
"""
from __future__ import annotations

import ctypes
import os
import sys
from ctypes import wintypes

NAMA = "PitCall/Gemini"
TIDAK_ADA = 1168   # ERROR_NOT_FOUND


class _Isi(ctypes.Structure):
    _fields_ = [("Flags", wintypes.DWORD), ("Type", wintypes.DWORD), ("TargetName", wintypes.LPWSTR), ("Comment", wintypes.LPWSTR), ("LastWritten", wintypes.FILETIME), ("CredentialBlobSize", wintypes.DWORD),
                ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)), ("Persist", wintypes.DWORD), ("AttributeCount", wintypes.DWORD), ("Attributes", ctypes.c_void_p), ("TargetAlias", wintypes.LPWSTR), ("UserName", wintypes.LPWSTR)]


def _pustaka() -> ctypes.CDLL:
    a = ctypes.WinDLL("advapi32", use_last_error=True)   # type: ignore[attr-defined]
    a.CredWriteW.argtypes, a.CredWriteW.restype = [ctypes.POINTER(_Isi), wintypes.DWORD], wintypes.BOOL
    a.CredReadW.argtypes, a.CredReadW.restype = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.POINTER(_Isi))], wintypes.BOOL
    a.CredDeleteW.argtypes, a.CredDeleteW.restype = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD], wintypes.BOOL
    a.CredFree.argtypes = [ctypes.c_void_p]
    return a


def nama() -> str:
    """Uji memakai nama lain lewat PITWALL_BRANKAS supaya key asli tidak tersentuh; "mati" berarti tanpa brankas sama sekali."""
    return os.environ.get("PITWALL_BRANKAS") or NAMA


def bisa() -> bool:
    return sys.platform == "win32" and nama() != "mati"


def simpan(key: str) -> bool:
    if not bisa():
        return False
    b = key.encode("utf-8")
    isi = _Isi(Type=1, TargetName=nama(), CredentialBlobSize=len(b), CredentialBlob=(ctypes.c_ubyte * len(b))(*b), Persist=2, UserName="PitCall")   # generik, hanya di komputer ini
    return bool(_pustaka().CredWriteW(ctypes.byref(isi), 0))


def baca() -> str:
    """Kosong bila belum ada atau tidak bisa dibaca."""
    if not bisa():
        return ""
    a, p = _pustaka(), ctypes.POINTER(_Isi)()
    if not a.CredReadW(nama(), 1, 0, ctypes.byref(p)):
        return ""
    try:
        return bytes(p.contents.CredentialBlob[:p.contents.CredentialBlobSize]).decode("utf-8", "ignore")
    finally:
        a.CredFree(p)


def hapus() -> bool:
    if not bisa():
        return False
    return bool(_pustaka().CredDeleteW(nama(), 1, 0)) or ctypes.get_last_error() == TIDAK_ADA


def ekor(key: str) -> str:
    return key[-4:] if len(key) >= 12 else ""
