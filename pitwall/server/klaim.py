"""Apa yang diklaim sebuah ucapan tentang keadaan balapan. Pesan berkunci dibaca dari tabel; teks bebas (Gemini, jawaban lisan, rekaman lama) dikenali dari polanya dalam kedua bahasa.

Bentuk klaim: posisi, sc, vsc, sc_penuh, hijau, hujan_akan, hujan_kini, suruh_box, larang_box, di_trek, box, inters, gap, bbm, rusak, ban_habis, lap_akhir, lintas.
"""
from __future__ import annotations

import re
from typing import Any

from .bahasa import KATALOG, adalah_pesan

Klaim = dict[str, Any]
_X = r"(\d+(?:[.,]\d+)?)"

# kunci pesan -> klaimnya; huruf besar di depan berarti nilainya diambil dari pesan
TABEL: dict[str, Klaim] = {
    "rapat.hujan.radio_tetap": {"hujan_akan": True, "rencana": True}, "rapat.hujan.radio": {"hujan_akan": True, "larang_box": True, "di_trek": True},
    "rapat.hujan_turun.radio_box": {"hujan_kini": True, "suruh_box": True, "box": True, "inters": True, "di_trek": True}, "rapat.hujan_turun.radio": {"hujan_kini": True},
    "rapat.safety_car.radio_box": {"sc": True, "suruh_box": True, "box": True, "di_trek": True}, "rapat.safety_car.radio_hujan": {"sc": True, "larang_box": True, "di_trek": True}, "rapat.safety_car.radio": {"sc": True, "larang_box": True, "di_trek": True},
    "rapat.jendela_pit.radio_tahan": {"rencana": True}, "rapat.jendela_pit.radio_lanjut": {"rencana": True}, "rapat.jendela_pit.radio_box": {"suruh_box": True, "box": True, "di_trek": True}, "rapat.jendela_pit.radio_nanti": {"di_trek": True},
    "rapat.undercut.radio": {"suruh_box": True, "box": True, "di_trek": True},
    "rapat.ban_kritis.radio": {"suruh_box": True, "box": True, "di_trek": True, "ban_habis": True}, "rapat.ban_kritis.radio_tahan": {"ban_habis": True, "rencana": True},
    "rapat.kerusakan.radio_box": {"rusak": True, "di_trek": True}, "rapat.kerusakan.radio": {"rusak": True},
    "rapat.bbm.radio": {"bbm": True},
    "lintas.depan": {"lintas": "depan", "di_trek": True}, "lintas.rombongan": {"lintas": "depan", "di_trek": True}, "lintas.akan_dilap": {"lintas": "belakang", "di_trek": True}, "lintas.cepat": {"lintas": "belakang", "di_trek": True}, "lintas.sudah_lewat": {"di_trek": True},
    # peringatan otomatis: nilainya dari aplikasi telemetri atau simulasi
    "peringatan.sc": {"sc": True, "sc_penuh": True}, "peringatan.vsc": {"sc": True, "vsc": True}, "peringatan.sc_jaga": {"sc": True}, "peringatan.vsc_jaga": {"sc": True, "vsc": True},
    "peringatan.sc_masuk": {"hijau": True}, "peringatan.hijau": {"hijau": True}, "peringatan.hujan": {"hujan_akan": True}, "peringatan.aus": {"di_trek": True},
    "peringatan.rusak": {"rusak": True}, "peringatan.rusak_ringan": {"rusak": True}, "peringatan.bbm_kurang": {"bbm": True}, "peringatan.bbm_tangki": {"di_trek": True}, "peringatan.drive_through": {"di_trek": True},
    "peringatan.drs_depan": {"gap": "depan"}, "peringatan.drs_belakang": {"gap": "belakang"}, "peringatan.naik": {"posisi": True}, "peringatan.turun": {"posisi": True},
    "peringatan.lap_akhir": {"posisi": True, "lap_akhir": True}, "peringatan.kabar_lap": {"posisi": True},
}


def _angka(x: str) -> float:
    return float(x.replace(",", "."))


def klaim(x: Any) -> Klaim:
    return _pesan(x) if adalah_pesan(x) else _teks(str(x or ""))


def _pesan(x: dict[str, Any]) -> Klaim:
    n, out = x.get("n") or {}, dict(TABEL.get(x["k"], {}))
    if out.pop("rencana", False):
        jenis = n["rencana"]["k"].split(".")[-1]
        if jenis.startswith("box_") and jenis != "box_lap":
            out |= {"suruh_box": True, "box": True, "di_trek": True}
        elif jenis == "box_lap":
            out["di_trek"] = True
        elif jenis in ("tahan_hujan", "tahan_finis", "lanjut_finis", "lanjut_ban"):
            out |= {"larang_box": True, "di_trek": True}
    if out.get("sc") and n.get("tipe") == "VSC":
        out["vsc"] = True
    if out.get("rusak"):
        out["rusak"] = (n["bagian"], n.get("pct"))
    if out.get("lintas"):
        out["lintas"] = (out["lintas"], n.get("car"))
    if out.get("gap"):
        out["gap"] = (n.get("arah") or out["gap"], n["gap"])
    if out.get("posisi"):
        out["posisi"] = [n["posisi"]]
    return out


def _teks(teks: str) -> Klaim:
    t, out = " ".join(teks.lower().split()), Klaim()
    # "keluar di P11" adalah perkiraan, bukan posisi sekarang
    if p := [int(m[1]) for m in re.finditer(r"\bp(\d{1,2})\b", t) if not re.search(r"(keluar(?: pit)?(?: di)?|sampai|target|kejar|rejoin(?: in)?|out in|catch|chase|for)\s*$", t[:m.start()])]:
        out["posisi"] = p
    if re.search(r"(safety car|vsc)( aktif| keluar|,? (?:jaga|patuhi)| (?:is )?(?:out|deployed|active)|,? (?:stay on|hold|respect|mind) )", t):
        out["sc"] = True
    if re.search(r"\bvsc\b", t):
        out["vsc"] = True
    if "full safety car" in t:
        out["sc_penuh"] = True
    if re.search(r"lintasan hijau|siap restart|safety car masuk|\bgreen flag|back to green|track is green|ready for the restart|safety car (?:is )?(?:in this lap|coming in|ending)", t):
        out["hijau"] = True
    if re.search(r"hujan (?:sekitar|diperkirakan) \d+ menit|\brain (?:is )?(?:expected )?in (?:about |roughly )?\d+ min", t):
        out["hujan_akan"] = True
    if re.search(r"hujan turun|\bit'?s raining|\brain (?:is here|has started)", t):
        out["hujan_kini"] = True
    b = f" {t.replace(',', ' ').replace('.', ' ')} "
    b = " ".join(b.split()).join("  ")
    if re.search(r" (?:box lap ini|box sekarang|box box|masuk pit sekarang|box this lap|box now|ayo box|pit now|pit this lap) ", b) and not re.search(r" (?:jangan box|tidak box|belum box|tahan |don't box|do not box|not box|stay out|hold )", b):
        out["suruh_box"] = True
    if re.search(r" (?:jangan box|tahan dulu|tahan hujan|tahan sampai|lanjut sampai finis|lanjut dengan|tetap di trek |stay out |don't box|do not box)", b):
        out["larang_box"] = True
    if re.search(r"\bbox(?:ing)?\b|serang|tetap di trek|tahan dulu|\btahan,? (?:hujan|sampai)\b|\blanjut (?:sampai finis|dengan)\b|\battack|\bstay out\b|tertinggal \S+ lap\b|tertinggal lap\b|unggul satu lap|sudah lewat|mendekat cepat|(?:a lap|laps) (?:down|up)\b|all lapped|is through\b|closing fast", t):
        out["di_trek"] = True
    if re.search(r"box lap ini|\bbox, box\b|box this lap|\bbox now\b", t):
        out["box"] = True
    if out.get("box") and "inters" in t:
        out["inters"] = True
    if m := re.search(rf"\bgap (?:(?:to|ke) \w+,? |(?:is|now|of|behind|ahead|belakang|depan|about|sekitar),? )*{_X}", t):
        out["gap"] = ("belakang" if re.search(r"belakang|behind", t) else "depan", _angka(m[1]))
    if re.search(rf"(?:fuel|bensin) (?:kurang|defisit)[^\d]*{_X}|\bfuel (?:is )?(?:about )?(?:short|down|{_X} laps? (?:short|down))", t):
        out["bbm"] = True
    if re.search(r"rusak|damage", t):
        for b_, nama in _BAGIAN:
            if nama in t:
                m = re.search(r"(\d+) ?(?:persen|percent|%)", t)
                out["rusak"] = (b_, int(m[1]) if m else None)
                break
    if "ban" in t and re.search(r"\bhabis\b", t) or re.search(r"\btyres? (?:are |is )?(?:gone|finished|dead)\b", t):
        out["ban_habis"] = True
    if "last lap" in t:
        out["lap_akhir"] = True
    return out


_BAGIAN = [(k.split(".")[1], v.lower()) for isi in KATALOG.values() for k, v in isi.items() if k.startswith(("bagian.", "bagian_radio."))]


def berlawanan(x: Any, aksi: str) -> bool:
    """Ucapan yang menyuruh box padahal rencananya tidak, atau sebaliknya."""
    k = klaim(x)
    return bool(k.get("suruh_box")) if aksi in ("tahan", "lanjut", "jadwal", "pantau") else bool(k.get("larang_box")) if aksi == "box" else False
