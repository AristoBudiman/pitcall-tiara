"""Satu kebenaran untuk semua tempat: menilai apakah sebuah ucapan masih cocok dengan data sekarang, dan apakah jawaban-jawaban saling bertentangan.

Yang dibandingkan adalah arti (kunci pesan), bukan kalimatnya, jadi hasilnya sama untuk semua bahasa. Lihat klaim.py.
"""
from __future__ import annotations

from typing import Any

from .bahasa import UTAMA, penyusun
from .klaim import klaim
from .tulis import dibulatkan

Data = dict[str, Any]
SEGAR = 20.0   # detik; setelah itu ucapan bukan lagi keadaan sekarang


def salah_sekarang(x: Any, s: Data, h: Data) -> str | None:
    """Alasan pertama ucapan ini (pesan atau teks) tidak lagi benar, atau None. Alasannya untuk catatan, bukan untuk layar."""
    k, se, p = klaim(x), s["session"], s["player"]
    sc, basah, pit = se["safety_car_status"], se["weather"] >= 3, h.get("pit")
    if any(q != p["position"] for q in k.get("posisi", ())):
        return f"posisi sekarang P{p['position']}"
    if k.get("sc") and sc not in (1, 2):
        return "Safety Car sudah selesai"
    if k.get("vsc") and sc == 1 or k.get("sc_penuh") and sc == 2:
        return "jenis Safety Car sudah berganti"
    if k.get("hijau") and sc in (1, 2):
        return "Safety Car di trek"
    if k.get("hujan_akan") and basah:
        return "hujan sudah turun"
    if k.get("hujan_kini") and not basah:
        return "trek sudah kering"
    if pit and (k.get("suruh_box") if pit["aksi"] != "box" else k.get("larang_box")):
        return f"rencana sekarang: {penyusun(UTAMA)(pit['rencana'])}"
    if p["pit_status"] and k.get("di_trek"):
        return "sedang di pit"
    if k.get("box") and k.get("inters") and p["tyre_compound_name"] in ("Inters", "Wet"):
        return "inters sudah terpasang"
    if g := k.get("gap"):   # selisih kecil wajar, tetapi lawan yang sudah jauh atau berganti tidak
        c = h["gap"][g[0]]
        if not c or not c["ms"] or abs(c["ms"]["v"] / 1000 - g[1]) > .6:
            return "jaraknya sudah berubah"
    if g := k.get("lintas"):   # mobil itu sudah dilewati atau sudah lewat
        c = (h.get("lintas") or {}).get(g[0])
        if not c or c["car_index"] != g[1]:
            return "mobil itu tidak lagi di sana"
    if k.get("bbm") and h.get("bbm") and h["bbm"]["lebih"]["v"] >= 0:
        return "bensin sudah cukup"
    if r := k.get("rusak"):
        pct = next((q["pct"] for q in h["rusak"] if q["bagian"] == r[0]), 0)
        if not pct or r[1] is not None and abs(pct - r[1]) > 8:
            return "kerusakannya sudah berubah"
    if k.get("ban_habis") and h.get("ban") and h["ban"]["aus"]["v"] < 40:
        return "ban sudah diganti"
    if k.get("lap_akhir") and se["total_laps"] and p["lap_num"] < se["total_laps"]:
        return "belum lap terakhir"
    return None


def pertentangan(s: Data, h: Data) -> list[str]:
    """Semua pasangan yang tidak mungkin benar bersamaan di layar. Kosong berarti layar sepakat."""
    a, out, se, p, pit = h.get("arti"), [], s["session"], s["player"], h.get("pit")
    if not a:
        return out
    J, T = {x["kunci"]: x for x in a["jawab"]}, penyusun(UTAMA)
    tampil = [a["utama"], *a.get("dukung", [])]
    tampak = [J[k] for k in tampil]
    K = {x["jawab"]["k"] for x in tampak}
    sc, di_pit = se["safety_car_status"] in (1, 2), bool(p["pit_status"])
    serang = bool(K & {"arti.keadaan.terjepit", "arti.keadaan.menempel", "arti.keadaan.mengejar", "arti.ancaman.menyerang", "arti.ancaman.mendekat"})
    box = any(k.startswith(("arti.pit.box_", "rencana.box_")) for k in K)

    def salah(syarat: Any, kata: str) -> None:
        if syarat:
            out.append(f"{kata}: {' | '.join(T(x['jawab']) for x in tampak)}")

    salah(sc and serang, "menyerang saat Safety Car")
    salah(di_pit and (serang or box), "perintah di trek saat sedang di pit")
    salah("arti.keadaan.memimpin" in K and p["position"] != 1, "memimpin tetapi bukan P1")
    salah("arti.pit.lanjut_finis" in K and pit and pit["aksi"] in ("box", "jadwal"), "lanjut tetapi rencananya pit")
    salah(box and pit and pit["aksi"] != "box", "disuruh box tetapi rencananya tidak")
    salah("arti.mobil.utuh" in K and h["rusak"], "utuh tetapi rusak")
    salah("arti.ban.basah" in K and p["tyre_compound_name"] in ("Inters", "Wet"), "salah ban padahal ban hujan")
    salah(K & {"arti.ban.aman", "arti.ban.aman_finis"} and h["ban"]["aus"]["v"] >= 65, "ban aman padahal habis")
    salah(J["keadaan"]["jawab"]["k"] == "arti.keadaan.terjepit" and {"ancaman", "keadaan"} <= set(tampil), "ancaman yang sama ditulis dua kali")
    for x in tampak if not K & {"arti.keadaan.lap_depan", "arti.ancaman.melap", "arti.ancaman.cepat"} else ():   # angka gap di kalimat sama dengan angka yang dipakai garis duel dan monitor
        for b in x["bukti"]:
            if b["nama"]["k"] == "bukti.gap":
                g = h["gap"]["belakang" if x["kunci"] == "ancaman" else "depan"]
                salah(g and g["ms"] and b["nilai"]["n"]["v"] != dibulatkan(g["ms"]["v"] / 1000), "gap berbeda antara kalimat dan data")
    u = h.get("ucapan")
    if u and u["benar"] and u.get("teks"):
        why = salah_sekarang(u["teks"], s, h)
        salah(why, f"radio '{T.teks(u['teks'])}' ({why})")
    return out
