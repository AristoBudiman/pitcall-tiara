"""Menilai pengenal maksud: benar, menolak dengan jujur, dan salah. Pakai: python kru/uji/nilai.py [awalan berkas]"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

SINI = Path(__file__).resolve().parent
_s = importlib.util.spec_from_file_location("kru_maksud", SINI.parent / "maksud.py")
assert _s and _s.loader
maksud = sys.modules.setdefault("kru_maksud", importlib.util.module_from_spec(_s))
_s.loader.exec_module(maksud)

NAMA = ["Max VERSTAPPEN", "Lando NORRIS", "Oscar PIASTRI", "Charles LECLERC", "Lewis HAMILTON", "George RUSSELL", "Kimi ANTONELLI", "Yuki TSUNODA", "Isack HADJAR", "Liam LAWSON", "Alexander ALBON", "Carlos SAINZ",
        "Fernando ALONSO", "Lance STROLL", "Pierre GASLY", "Franco COLAPINTO", "Esteban OCON", "Oliver BEARMAN", "Nico HULKENBERG"]
EJAAN = {"HADJAR": "Hajar", "TSUNODA": "Sunoda/Tsunoda", "ANTONELLI": "Antoneli", "VERSTAPPEN": "Ferstapen/Verstapen", "LECLERC": "Lekler/Leklerk", "RUSSELL": "Rasel", "HAMILTON": "Hemilton", "NORRIS": "Noris", "SAINZ": "Sains/Science", "STROLL": "Strol",
         "LAWSON": "Losen/Lawson", "BEARMAN": "Berman/Birmen", "COLAPINTO": "Kolapinto", "GASLY": "Gasli", "OCON": "Okon"}


def kasus(berkas: Path) -> list[tuple[str, str]]:
    out = []
    for b in berkas.read_text(encoding="utf-8").splitlines():
        if b.strip() and not b.startswith("#"):
            harap, _, kalimat = b.partition(" | ")
            out.append((harap.strip(), kalimat.strip()))
    return out


def satu(harap: str, kalimat: str) -> tuple[str, str]:
    m = maksud.kenali(kalimat, NAMA, EJAAN)
    dapat = "-" if m is None or m.kunci in ("nama_asing", "nama_ragu") else m.kunci if m.kunci in ("sc", "klasemen") else str(m)
    if ":" in dapat and " " in dapat:
        dapat = dapat.split(":")[0] + ":" + dapat.split()[-1]
    return ("benar" if dapat == harap else "ditolak" if dapat == "-" else "salah"), dapat


def nilai(berkas: Path) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {"benar": [], "ditolak": [], "salah": []}
    for harap, kalimat in kasus(berkas):
        h, dapat = satu(harap, kalimat)
        out[h].append(f"{kalimat!r}: harap {harap}, dapat {dapat}")
    return out


if __name__ == "__main__":
    for f in sorted(SINI.glob(f"{sys.argv[1] if len(sys.argv) > 1 else 'tanya'}*.txt")):
        r = nilai(f)
        luar = sum(h == "-" for h, _ in kasus(f))
        print(f"{f.name}: {len(kasus(f))} kalimat ({luar} di luar jangkauan) | benar {len(r['benar'])}, ditolak padahal bisa {len(r['ditolak'])}, salah {len(r['salah'])}")
        for j in ("salah", "ditolak"):
            for x in r[j]:
                print("  ", j, x)
