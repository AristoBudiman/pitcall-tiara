"""Satu-satunya penentu strategi pit. Rencana, ucapan agent, dan tampilan semuanya mengambil keputusan dari sini.

Hujan, umur ban, pit loss, dan jumlah stop ditimbang sekaligus. Aturan pokoknya: satu stop selalu lebih murah daripada dua,
jadi stop ke slick ditahan bila hujan diperkirakan memaksa stop lagi dan ban masih sanggup sampai ke sana.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import floor
from typing import Any

from .bahasa import pesan

HUJAN_YAKIN, HUJAN_MUNGKIN = 45.0, 25.0


@dataclass(slots=True)
class Keadaan:
    lap: float                     # lap yang sudah ditempuh, dengan pecahan (lap 7 separuh jalan = 6,5)
    total: int
    ban: str                       # Soft, Medium, Hard, Inters, Wet
    aus: float | None              # persen roda terparah
    batas_aus: float
    sisa: float | None             # perkiraan lap sebelum ban melewati batas
    n_pit: int
    loss: float | None = None
    ideal: int = 0
    akhir: int = 0
    basah: bool = False
    hujan_lap: float | None = None  # lap (dengan pecahan) saat peluang hujan melewati batas yakin
    hujan_persen: float = 0.0       # puncak peluang sebelum finis
    sc: int = 0
    undercut: dict[str, Any] | None = None
    rusak: tuple[str, int] | None = None   # kode bagian terparah yang bisa diganti dan persennya
    slick: str = ""                 # kompon kering berikutnya


def tentukan(k: Keadaan) -> dict[str, Any]:
    """aksi: box (masuk lap ini), jadwal (box di lap tertentu nanti), tahan (sengaja menunda), lanjut (tidak perlu pit), pantau (data belum cukup)."""
    kini, kanan = floor(k.lap) + 1, k.total - k.lap
    basah_ban = k.ban in ("Inters", "Wet")

    def hasil(aksi: str, rencana: Any, alasan: Any, sebab: str, lap: int | None = None, ban: str = "") -> dict[str, Any]:
        rencana, alasan = (x if isinstance(x, dict) else pesan(f"{n}.{x}") for n, x in (("rencana", rencana), ("alasan", alasan)))
        return {"aksi": aksi, "rencana": rencana, "alasan": alasan, "sebab": sebab, "lap": lap, "ban": ban, "lap_hujan": None if k.hujan_lap is None or k.hujan_lap >= k.total else floor(k.hujan_lap) + 1}

    if k.basah:
        if basah_ban:
            return hasil("lanjut", pesan("rencana.lanjut_ban", ban=k.ban), "basah_cocok", "hujan")
        if kanan < 1:
            return hasil("tahan", "tahan_finis", "basah_selesai", "hujan")
        return hasil("box", pesan("rencana.box_ganti", ban="Inters"), "basah_slick", "hujan", kini, "Inters")

    # ---- hujan yang diperkirakan datang sebelum finis ----
    menuju = None if k.hujan_lap is None or k.hujan_lap >= k.total or basah_ban else max(0.0, k.hujan_lap - k.lap)
    kuat = k.sisa is None or menuju is None or k.sisa >= menuju - .5
    habis = k.aus is not None and k.aus >= k.batas_aus
    if menuju is not None:
        lap_h = floor(k.hujan_lap or 0) + 1
        if k.total - (k.hujan_lap or 0) < 1.5:
            if k.sisa is None or k.sisa >= kanan - .5:
                return hasil("tahan", "tahan_finis", pesan("alasan.hujan_telat", lap=lap_h), "hujan")
        elif not habis and kuat:
            if k.rusak and k.rusak[1] >= 40 and menuju > 1.5:
                return hasil("box", "box_sayap", pesan("alasan.sayap_hujan", bagian=k.rusak[0], lap=lap_h), "rusak", kini, k.slick)
            return hasil("tahan", pesan("rencana.tahan_hujan", lap=lap_h), pesan("alasan.dua_kali", terbaca=k.sisa is not None), "hujan", lap_h, "Inters")
        elif habis and menuju <= 1:
            return hasil("tahan", pesan("rencana.tahan_hujan", lap=lap_h), "habis_hujan", "hujan", lap_h, "Inters")
        else:
            sampai = kini if habis else max(kini, floor(k.lap + max(0.0, k.sisa or 0)))
            aksi = "box" if sampai <= kini else "jadwal"
            return hasil(aksi, pesan("rencana.box_lap", lap=sampai), pesan("alasan.tak_sampai_hujan", lap=lap_h), "ban", sampai, k.slick)

    # ---- kering sampai finis, atau hujan hanya mungkin ----
    ragu = HUJAN_MUNGKIN <= k.hujan_persen < HUJAN_YAKIN and not basah_ban
    sampai_finis = k.sisa is not None and k.sisa >= kanan - .5
    # selama game masih memberi jendela pit dan belum ada stop, stop itu wajib (dua kompon di balapan kering) walau ban kuat
    wajib = bool(k.ideal) and not k.n_pit and kini <= max(k.ideal, k.akhir)
    perlu = wajib or (k.sisa is not None and not sampai_finis)
    if basah_ban and kanan > 2:
        return hasil("box", pesan("rencana.box_ganti", ban=k.slick or None), "kering", "kering", kini, k.slick)
    if habis and kanan >= 1:
        return hasil("box", "box_kini", "habis", "ban", kini, k.slick)
    if k.rusak and k.rusak[1] >= 40 and kanan >= 3:
        return hasil("box", "box_sayap", pesan("alasan.sayap", bagian=k.rusak[0]), "rusak", kini, k.slick)
    if k.rusak and k.rusak[1] >= 40 and not perlu:
        return hasil("lanjut", "lanjut_finis", pesan("alasan.sayap_lanjut", bagian=k.rusak[0]), "rusak")
    if k.sc in (1, 2) and kanan >= 2 and (perlu or (k.aus or 0) >= 30) and not (k.n_pit and sampai_finis):
        return hasil("box", "box_sekarang", "sc", "safety_car", kini, k.slick)
    if perlu:
        target = max(kini, k.ideal) if k.ideal and kini <= max(k.ideal, k.akhir) else max(kini, floor(k.lap + max(0.0, k.sisa or 0)))
        if k.sisa is not None:
            target = max(kini, min(target, floor(k.lap + k.sisa)))
        if ragu:
            tunda = max(target, min(k.akhir or target, floor(k.lap + (k.sisa if k.sisa is not None else 0))))
            if tunda > kini:
                return hasil("tahan", pesan("rencana.tunda", lap=tunda), pesan("alasan.mungkin", persen=round(k.hujan_persen)), "hujan", tunda, k.slick)
        elif k.undercut and k.undercut["untung"] >= .3 and kanan >= 3:
            return hasil("box", pesan("rencana.box_undercut", kode=k.undercut["kode"]), pesan("alasan.undercut", kode=k.undercut["kode"]), "undercut", kini, k.slick)
        if target <= kini:
            return hasil("box", "box_kini", "jendela_kini" if k.ideal and k.ideal <= kini <= max(k.ideal, k.akhir) else "tak_finis", "jendela", kini, k.slick)
        return hasil("jadwal", pesan("rencana.box_lap", lap=target), "jendela" if target == k.ideal else "habis_setelah", "jendela", target, k.slick)
    if sampai_finis or k.n_pit:
        return hasil("lanjut", "lanjut_finis", "kuat_finis" if sampai_finis else "sudah_pit", "ban")
    return hasil("pantau", "belum", "belum", "data")
