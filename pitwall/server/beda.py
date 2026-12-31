"""Selisih dua snapshot JSON, dipakai kanal langsung dan berkas replay. Pasangannya di web: src/sumber/beda.ts."""
from __future__ import annotations

from typing import Any

SAMA = object()


def beda(a: Any, b: Any) -> Any:
    """Yang berubah dari a ke b, atau SAMA. Kunci khusus: "~" = kunci dihapus, "#" = isi daftar per indeks, "=" = ganti utuh."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = {k: d for k, v in b.items() if (d := beda(a[k], v) if k in a else _utuh(v)) is not SAMA}
        if hilang := [k for k in a if k not in b]:
            out["~"] = hilang
        return out or SAMA
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b) and b and all(isinstance(x, dict) for x in b) and all(isinstance(x, dict) for x in a):
        isi = {str(i): d for i, (x, y) in enumerate(zip(a, b)) if (d := beda(x, y)) is not SAMA}
        return {"#": isi} if isi else SAMA
    if type(a) is type(b) and a == b or a == b and isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        return SAMA
    return _utuh(b)


def _utuh(v: Any) -> Any:
    return {"=": v} if isinstance(v, dict) else v


def terapkan(a: Any, d: Any) -> Any:
    if not isinstance(d, dict):
        return d
    if "=" in d:
        return d["="]
    if "#" in d:
        return [terapkan(x, d["#"][str(i)]) if str(i) in d["#"] else x for i, x in enumerate(a)]
    out = {k: v for k, v in a.items() if k not in d.get("~", ())}
    for k, v in d.items():
        if k != "~":
            out[k] = terapkan(out.get(k), v)
    return out
