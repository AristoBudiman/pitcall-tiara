"""Penyusun kalimat dari kunci dan nilai. Hanya pustaka bawaan, karena dipakai server pit wall dan aplikasi lama sekaligus.

Pesan berbentuk {"k": "arti.ban.habis", "n": {"roda": "bk"}}. Polanya di <kode>.json, bagian kecil dari ICU MessageFormat:

  {x}                        nilai apa adanya; pesan di dalam pesan ikut disusun, daftar digabung dengan koma
  {x, n1}                    satu angka di belakang koma, pembulatan sama dengan toFixed. Tambahan: + bertanda, | tanpa tanda, ~ nol di belakang koma dibuang
  {x, lap} atau {x, lap1}    waktu lap dari milidetik, tiga atau satu angka di belakang koma
  {x, daftar}                a, b dan c
  {x, @roda}                 isi kunci "roda.<nilai x>"
  {x, ^} atau {x, _}         huruf pertama besar atau kecil; boleh setelah bentuk lain: {x, @roda, ^}
  {x, plural, =0 {..} one {# lap} other {# laps}}
  {x, select, slick {..} other {..}}     nilai kosong atau tidak ada memakai "kosong" bila ditulis, lalu other

Penyusun yang sama ada di web/src/bahasa/susun.ts; keduanya diuji dengan contoh yang sama (bahasa/contoh.json).
"""
from __future__ import annotations

import json
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any

FOLDER = Path(__file__).resolve().parent
UTAMA = "id"
Pesan = dict[str, Any]


def _ratakan(x: dict[str, Any], awal: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in x.items():
        if isinstance(v, dict):
            out |= _ratakan(v, f"{awal}{k}.")
        else:
            out[awal + k] = v
    return out


def muat(folder: Path = FOLDER) -> dict[str, dict[str, str]]:
    """Semua katalog: satu berkas berkode dua huruf untuk satu bahasa."""
    return {f.stem: _ratakan(json.loads(f.read_text(encoding="utf-8"))) for f in sorted(folder.glob("??.json"))}


KATALOG = muat()


def pesan(k: str, **n: Any) -> Pesan:
    return {"k": k, "n": n} if n else {"k": k}


def adalah_pesan(x: Any) -> bool:
    return isinstance(x, dict) and isinstance(x.get("k"), str)


# ---------- pola ----------
def _pecah(s: str) -> list[str]:
    """Pisahkan pada koma, paling banyak dua kali, tanpa masuk ke kurung."""
    out, d, a = [], 0, 0
    for i, c in enumerate(s):
        d += (c == "{") - (c == "}")
        if c == "," and not d and len(out) < 2:
            out.append(s[a:i].strip())
            a = i + 1
    return [*out, s[a:].strip()]


def _cabang(s: str) -> dict[str, list[Any]]:
    out, i = {}, 0
    while i < len(s):
        j = s.find("{", i)
        if j < 0:
            break
        d, q = 1, j + 1
        while d and q < len(s):
            d += (s[q] == "{") - (s[q] == "}")
            q += 1
        out[s[i:j].strip()] = urai(s[j + 1:q - 1])
        i = q
    return out


@lru_cache(maxsize=None)
def _urai(s: str) -> tuple[Any, ...]:
    out: list[Any] = []
    i = 0
    while i < len(s):
        j = s.find("{", i)
        if j < 0:
            out.append(s[i:])
            break
        if j > i:
            out.append(s[i:j])
        d, q = 1, j + 1
        while d and q < len(s):
            d += (s[q] == "{") - (s[q] == "}")
            q += 1
        if d:
            raise ValueError(f"kurung tidak ditutup: {s}")
        b = _pecah(s[j + 1:q - 1])
        out.append((b[0], b[1], _cabang(b[2])) if len(b) > 1 and b[1] in ("plural", "select") else (b[0], *b[1:]))
        i = q
    return tuple(out)


def urai(s: str) -> list[Any]:
    return list(_urai(s))


def nama_nilai(pola: str) -> set[str]:
    """Nama semua nilai yang dipakai sebuah pola, untuk membandingkan dua bahasa."""
    out: set[str] = set()

    def jalan(b: Any) -> None:
        for x in b:
            if isinstance(x, tuple):
                out.add(x[0])
                if len(x) > 2 and isinstance(x[2], dict):
                    for c in x[2].values():
                        jalan(c)
    jalan(urai(pola))
    return out


# ---------- nilai ----------
def _huruf(s: str, cara: str) -> str:
    return s[:1].upper() + s[1:] if cara == "^" else s[:1].lower() + s[1:]


def angka(x: float, gaya: str, desimal: str) -> str:
    d, tanda = int(gaya[1]), gaya[2:]
    a = f"{Decimal(abs(x)).quantize(Decimal(1).scaleb(-d), ROUND_HALF_UP)}"
    if "~" in tanda and "." in a:
        a = a.rstrip("0").rstrip(".")
    nol = not a.strip("0.")
    depan = "" if "|" in tanda else "−" if x < 0 and not nol else "+" if "+" in tanda else ""
    return depan + a.replace(".", desimal)


def waktu_lap(ms: float, desimal: str, ringkas: bool = False) -> str:
    n = (round(ms) + 50) // 100 * 100 if ringkas else round(ms)
    m, s = divmod(n, 60000)
    r = f"{s % 1000:03d}"[:1 if ringkas else 3]
    return f"{m}:{s // 1000:02d}{desimal}{r}" if m else f"{s // 1000}{desimal}{r}"


class Penyusun:
    """Satu bahasa. `ucap` memilih kalimat berakhiran #ucap bila ada, untuk dibacakan."""

    def __init__(self, bahasa: str, ucap: bool = False) -> None:
        self.kode = bahasa if bahasa in KATALOG else UTAMA
        self.isi, self.ucap = KATALOG[self.kode], ucap
        self.desimal, self.jamak = self.isi["bahasa.desimal"], self.isi["bahasa.jamak"]

    def __call__(self, x: Any, /, **n: Any) -> str:
        if isinstance(x, str):
            x = {"k": x, "n": n}
        k, nilai = x["k"], x.get("n") or {}
        pola = (self.isi.get(k + "#ucap") if self.ucap else None) or self.isi.get(k)
        if pola is None:
            return KATALOG[UTAMA].get(k, f"[{k}]")
        return self._bagian(_urai(pola), nilai, None)

    def teks(self, x: Any) -> str:
        """Pesan disusun, kalimat jadi dibiarkan, angka memakai koma atau titik bahasa ini."""
        if x is None:
            return ""
        if adalah_pesan(x):
            return self(x)
        if isinstance(x, (list, tuple)):
            return ", ".join(self.teks(y) for y in x)
        if isinstance(x, (int, float)) and not isinstance(x, bool):
            return (str(int(x)) if x == int(x) else repr(x)).replace(".", self.desimal).replace("-", "−")
        return str(x)

    def _bagian(self, b: Any, n: Pesan, pagar: str | None) -> str:
        return "".join((x if pagar is None else x.replace("#", pagar)) if isinstance(x, str) else self._isi(x, n) for x in b)

    def _isi(self, x: tuple[Any, ...], n: Pesan) -> str:
        v, bentuk = n.get(x[0]), x[1] if len(x) > 1 else ""
        if bentuk == "plural":
            t = self.teks(v)
            c = x[2].get(f"={t}") or x[2].get("one" if self.jamak == "satu" and v == 1 else "other") or x[2]["other"]
            return self._bagian(c, n, t)
        if bentuk == "select":
            c = x[2].get("ya" if v is True else "tidak" if v is False else str(v)) if v not in (None, "") else x[2].get("kosong")
            return self._bagian(x[2]["other"] if c is None else c, n, None)
        if v is None:
            return ""
        if bentuk in ("^", "_"):
            return _huruf(self.teks(v), bentuk)
        if bentuk.startswith("@"):
            s = self(f"{bentuk[1:]}.{v}")
        elif bentuk in ("lap", "lap1"):
            s = waktu_lap(v, self.desimal, bentuk == "lap1")
        elif bentuk == "daftar":
            y = [self.teks(z) for z in v]
            s = y[0] if len(y) == 1 else f"{', '.join(y[:-1])} {self.isi['bahasa.dan']} {y[-1]}" if y else ""
        elif bentuk[:1] == "n" and bentuk[1:2].isdigit():
            s = angka(v, bentuk, self.desimal)
        else:
            s = self.teks(v)
        return _huruf(s, x[2]) if len(x) > 2 else s


@lru_cache(maxsize=None)
def penyusun(bahasa: str, ucap: bool = False) -> Penyusun:
    return Penyusun(bahasa, ucap)


def daftar_bahasa() -> dict[str, str]:
    return {k: v["bahasa.nama"] for k, v in KATALOG.items()}
