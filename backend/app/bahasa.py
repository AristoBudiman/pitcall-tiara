"""Pintu bahasa untuk PitCall. Tanpa PitCall semuanya tidur: `u()` mengembalikan kalimat bawaannya persis.

Bila PitCall memasang penyusunnya (lihat pitwall/kru), kalimat disusun dari kunci dan nilai dalam bahasa kru, dan
hasilnya membawa kunci itu sehingga layar bisa menyusunnya lagi dalam bahasa layar.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Any


class Kalimat(str):
    """Teks biasa yang ingat asalnya: kunci dan nilainya (kosong untuk teks jadi) dan bahasanya."""

    pesan: dict[str, Any] | None
    bahasa: str

    def __new__(cls, teks: str = "", pesan: dict[str, Any] | None = None, bahasa: str = "") -> Kalimat:
        x = super().__new__(cls, teks)
        x.pesan, x.bahasa = pesan, bahasa
        return x


_kru: Callable[[], str] | None = None
_susun: Callable[[str, dict[str, Any]], str] | None = None
_beku: ContextVar[str | None] = ContextVar("bahasa_giliran", default=None)


def pasang(kru: Callable[[], str] | None, susun: Callable[[str, dict[str, Any]], str] | None) -> None:
    global _kru, _susun
    _kru, _susun = kru, susun


def aktif() -> str | None:
    """Bahasa kru untuk giliran ini, atau None bila PitCall tidak memasang apa pun."""
    return None if _kru is None else _beku.get() or _kru()


@contextmanager
def giliran(kode: str | None) -> Iterator[None]:
    """Bahasa satu giliran bicara tidak berubah di tengah jalan walau pilihannya diganti."""
    tanda = _beku.set(kode)
    try:
        yield
    finally:
        _beku.reset(tanda)


def u(kunci: str, bawaan: str, **nilai: Any) -> str:
    b = aktif()
    if b is None or _susun is None:
        return bawaan
    p: dict[str, Any] = {"k": kunci, "n": nilai} if nilai else {"k": kunci}
    return Kalimat(_susun(b, p), p, b)


def bawa(asal: str, baru: str) -> str:
    """Pindahkan ingatan `asal` ke teks yang sudah dirapikan. Teks tanpa ingatan dianggap berbahasa kru.

    Kalimat berkunci yang disusun sebelum bahasanya diganti (misalnya aba-aba dari lap lalu) disusun ulang.
    """
    b = aktif()
    p = getattr(asal, "pesan", None)
    if b is not None and p and _susun is not None and getattr(asal, "bahasa", b) != b:
        return Kalimat(_susun(b, p), p, b)
    return baru if b is None else Kalimat(baru, p, getattr(asal, "bahasa", "") or b)


def isi(teks: str) -> Any:
    """Untuk disisipkan ke kalimat lain: kuncinya bila ada, selain itu teksnya."""
    return getattr(teks, "pesan", None) or str(teks)


def asal(teks: str) -> dict[str, Any]:
    """Tambahan untuk to_dict(); kosong bila teksnya biasa."""
    if not isinstance(teks, Kalimat):
        return {}
    return {**({"pesan": teks.pesan} if teks.pesan else {}), "bahasa": teks.bahasa}


__all__ = ["Kalimat", "aktif", "asal", "bawa", "giliran", "isi", "pasang", "u"]
