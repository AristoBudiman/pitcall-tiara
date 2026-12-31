"""Cara angka ditulis, sama persis dengan web (toFixed dan Math.round). Bawaan Python membulatkan 0,25 menjadi 0,2 dan 22,5 menjadi 22, sedangkan web menjadi 0,3 dan 23."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from math import floor


def dibulatkan(x: float, d: int = 1) -> float:
    return float(Decimal(x).quantize(Decimal(1).scaleb(-d), ROUND_HALF_UP))


def koma(x: float, d: int = 1) -> str:
    return f"{Decimal(x).quantize(Decimal(1).scaleb(-d), ROUND_HALF_UP)}".replace(".", ",")


def bulat(x: float) -> int:
    return floor(x + .5)
