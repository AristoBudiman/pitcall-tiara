"""Naskah rapat: dialog berbasis aturan, prompt dan validasi untuk Gemini.

Dialog aturan berisi pesan (kunci dan nilai), jadi bisa ditampilkan dalam bahasa mana pun. Naskah Gemini berupa teks jadi dalam bahasa kru.
Aturan kerasnya: angka apa pun di ucapan harus ada di fakta. Naskah yang melanggar ditolak dan diganti dialog aturan.
"""
from __future__ import annotations

import random
import re
from typing import Any

from .bahasa import KATALOG, UTAMA, adalah_pesan, penyusun, periksa, pesan
from .klaim import berlawanan
from .tulis import bulat, dibulatkan

AGENT = ("engineer", "strategi", "ban", "cuaca", "performa")
MAKS_RADIO = 15
Fakta = dict[str, Any]


def _v(a: dict[str, Any] | None) -> float | None:
    return None if a is None else a["v"]


def fakta(k: dict[str, Any], s: dict[str, Any], h: dict[str, Any]) -> Fakta:
    """Semua data yang boleh disebut dalam rapat ini, sudah dibulatkan seperti akan diucapkan."""
    se, p = s["session"], s["player"]
    f: Fakta = {"kejadian": k["judul"], "lap": p["lap_num"], "posisi": p["position"], "ban": p["tyre_compound_name"], "umur_ban": p["tyre_age_laps"], "suhu_trek": se["track_temperature"], "cuaca": se["weather_name"]}
    if se["total_laps"]:
        f |= {"total_lap": se["total_laps"], "lap_tersisa": max(0, se["total_laps"] - p["lap_num"] + 1)}
    for nama, x, d in (("aus_ban", (h["ban"] or {}).get("aus"), 0), ("laju_aus_per_lap", (h["ban"] or {}).get("laju"), 1), ("sisa_umur_ban", (h["ban"] or {}).get("sisa"), 0),
                       ("pit_loss", (h["pit"] or {}).get("loss"), 0), ("keluar_pit_di_posisi", (h["pit"] or {}).get("keluar"), 0), ("lap_box", (h["pit"] or {}).get("lap"), 0), ("fuel_lebih_lap", (h["bbm"] or {}).get("lebih"), 1), ("ers_persen", (h["ers"] or {}).get("pct"), 0)):
        v = _v(x)
        if v is not None:
            f[nama] = dibulatkan(v, d) if d else bulat(v)
    for arah in ("depan", "belakang"):
        g = h["gap"][arah]
        if g and g["ms"]:
            f |= {f"gap_{arah}": dibulatkan(g["ms"]["v"] / 1000, 1), f"mobil_{arah}": g["kode"], f"ban_{arah}": g["ban"], f"umur_ban_{arah}": g["umur"]}
            if g["tren"]:
                f[f"tren_gap_{arah}_per_lap"] = dibulatkan(g["tren"]["v"], 1)
    if h["pit"]:
        # keputusan sudah diambil penentu strategi; rapat menjelaskannya, bukan membuat keputusan lain
        f |= {"rencana_tim": h["pit"]["rencana"], "rencana_aksi": h["pit"]["aksi"], "rencana_alasan": h["pit"]["alasan"], "rencana_sebab": h["pit"]["sebab"]}
        if h["pit"]["lap_hujan"]:
            f["lap_hujan"] = bulat(h["pit"]["lap_hujan"]["v"])
        if h["pit"]["ban"]:
            f["ban_berikutnya"] = h["pit"]["ban"]
    if h["hujan"] and h["hujan"]["menit"] is not None and h["hujan"]["tingkat"] != "hujan":
        f |= {"hujan_menit": bulat(h["hujan"]["menit"]["v"]), "hujan_persen": bulat(h["hujan"]["persen"]["v"])}
    for n, v in k["data"].items():
        if v is not None and n not in ("car_index",):
            f[f"kejadian_{n}"] = dibulatkan(v, 1) if isinstance(v, float) else pesan(f"bagian.{v}") if n == "bagian" else v
    return f


# ---------- dialog aturan ----------
Baris = dict[str, Any]


def naskah_aturan(k: dict[str, Any], f: Fakta, acak: random.Random | None = None) -> dict[str, Any]:
    """Dialog tetap enak dibaca tanpa LLM. Kalimat yang datanya tidak ada dilewati, bukan diisi tebakan."""
    r, d, j = acak or random.Random(k["id"]), k["data"], k["jenis"]

    def satu(pilihan: str) -> str:
        """"awan" menjadi "awan1" atau "awan2"."""
        return pilihan + r.choice("12")

    def baris(agent: str, u: str, a: str | dict[str, Any], *data: str, **n: Any) -> Baris:
        return {"agent": agent, "ucapan": pesan(f"rapat.{u}.u", **n), "alasan": a if isinstance(a, dict) else pesan(f"rapat.{a or u}.a"), "data": list(data)}

    def p(kunci: str, **n: Any) -> dict[str, Any]:
        return pesan(f"rapat.{kunci}", **n)

    b: list[Baris] = []
    sisa, aus, box, loss, keluar = f.get("sisa_umur_ban") or None, f.get("aus_ban"), f.get("lap_box"), f.get("pit_loss") or None, f.get("keluar_pit_di_posisi") or None
    kondisi_ban = baris("ban", "ban.kondisi", "", "aus_ban", *(["sisa_umur_ban"] if sisa else []), ban=f["ban"], aus=aus, sisa=sisa) if aus is not None else baris("ban", "ban.kosong", "")
    biaya: Baris = {"agent": "strategi", "ucapan": p("biaya.u", loss=loss, keluar=keluar), "alasan": p("biaya.a", loss=loss), "data": [*(["pit_loss"] if loss else []), *(["keluar_pit_di_posisi"] if keluar else [])]}
    aksi, rencana, alasan, lap_hujan = f.get("rencana_aksi", ""), f.get("rencana_tim"), f.get("rencana_alasan"), f.get("lap_hujan")
    if j == "hujan":
        w = {"menit": f.get("hujan_menit"), "persen": f.get("hujan_persen")}
        b = [baris("cuaca", satu("hujan.awan"), "hujan.awan", "hujan_menit", "hujan_persen", **w), kondisi_ban]
        if aksi in ("box", "jadwal"):
            b += [{"agent": "strategi", "ucapan": p("rencana", rencana=rencana), "alasan": alasan, "data": ["rencana_tim"]}, baris("ban", "hujan.setuju", "") if f.get("rencana_sebab") == "ban" else baris("cuaca", "hujan.maju", "")]
            putus, radio = p("rencana", rencana=rencana), p("hujan.radio_tetap", menit=w["menit"], rencana=rencana)
        else:
            b += [baris("strategi", satu("hujan.rugi"), alasan or "hujan.rugi"), baris("cuaca", "hujan.radar", "hujan.maju")]
            putus, radio = p("hujan.putus"), p("hujan.radio", menit=w["menit"])
    elif j == "hujan_turun":
        b = [baris("cuaca", "hujan_turun.turun", "", "cuaca"), baris("ban", "hujan_turun.grip", "", "ban", ban=f["ban"]), baris("strategi", satu("hujan_turun.siap"), "hujan_turun.siap"), biaya]
        putus, radio = (p("hujan_turun.putus_box"), p("hujan_turun.radio_box")) if aksi == "box" else (p("hujan_turun.putus"), p("hujan_turun.radio"))
    elif j == "safety_car":
        t = d.get("tipe", "Safety Car")
        b = [baris("strategi", "safety_car.murah", "", tipe=t), kondisi_ban]
        if aksi == "box":
            b += [baris("strategi", satu("safety_car.ambil"), "safety_car.ambil", "aus_ban"), baris("engineer", "safety_car.oke", "")]
            putus, radio = p("safety_car.putus_box"), p("safety_car.radio_box", tipe=t)
        elif aksi == "tahan" and lap_hujan:
            b += [baris("cuaca", "safety_car.tunggu", "", "lap_hujan", lap=lap_hujan), baris("strategi", "safety_car.hangus", alasan or "hujan.rugi")]
            putus, radio = p("safety_car.putus_hujan"), p("safety_car.radio_hujan", tipe=t, lap=lap_hujan)
        else:
            b += [baris("strategi", "safety_car.segar", ""), baris("engineer", "safety_car.suhu", "")]
            putus, radio = p("safety_car.putus"), p("safety_car.radio", tipe=t)
    elif j == "jendela_pit":
        i, akhir = d.get("ideal"), d.get("terakhir")
        b = [baris("strategi", "jendela_pit.buka", "", "kejadian_ideal", ideal=i, akhir=akhir if akhir != i else None), kondisi_ban, biaya, baris("performa", satu("jendela_pit.bersih"), "jendela_pit.bersih")]
        if aksi == "tahan":
            b = [b[0], baris("cuaca", "jendela_pit.hujan", "hujan.awan", *(["lap_hujan"] if lap_hujan else []), lap=lap_hujan), kondisi_ban, baris("strategi", "jendela_pit.satu_stop", alasan or "hujan.rugi", "rencana_tim", rencana=rencana)]
            putus, radio = p("rencana", rencana=rencana), p("jendela_pit.radio_tahan", rencana=rencana)
        elif aksi in ("lanjut", "pantau"):
            putus, radio = p("rencana", rencana=rencana), p("jendela_pit.radio_lanjut", rencana=rencana)
        else:
            putus = p("rencana", rencana=rencana or pesan("rencana.box_lap", lap=box or i))
            radio = p("jendela_pit.radio_box") if aksi == "box" else p("jendela_pit.radio_nanti", lap=box or i)
    elif j == "undercut":
        x = d["lawan"]
        b = [baris("strategi", "undercut.dekat", "", "gap_depan", kode=x, gap=dibulatkan(d["gap"])), baris("ban", "undercut.umur", "", "umur_ban_depan", kode=x, umur=f.get("umur_ban_depan")), baris("strategi", "undercut.untung", "", "kejadian_untung", untung=dibulatkan(d["untung"])), biaya]
        putus, radio = p("undercut.putus", kode=x), p("undercut.radio", kode=x)
    elif j == "ban_kritis":
        b = [baris("ban", "ban_kritis.batas", "", "aus_ban", aus=f.get("kejadian_aus", aus) if aus is None else aus), baris("performa", satu("ban_kritis.geser"), "ban_kritis.geser"), biaya,
             baris("strategi", "ban_kritis.box", "") if aksi != "tahan" else baris("strategi", "ban_kritis.inters", alasan or "ban_kritis.box", "rencana_tim", rencana=rencana)]
        putus, radio = (p("ban_kritis.putus"), p("ban_kritis.radio")) if aksi != "tahan" else (p("rencana", rencana=rencana), p("ban_kritis.radio_tahan", rencana=rencana))
    elif j == "kerusakan":
        x, n = d["bagian"], d["pct"]
        berat = n >= 40 and aksi in ("box", "")
        b = [baris("performa", "kerusakan.rusak", "", "kejadian_pct", bagian=x, pct=n), baris("ban", "kerusakan.depan" if x.startswith("front") else "kerusakan.belakang", "kerusakan.imbang"), baris("strategi", "kerusakan.masuk" if berat else "kerusakan.nanti", "kerusakan.ganti")]
        if n >= 40 and not berat:
            b[-1] = baris("strategi", "kerusakan.sekalian", alasan or "kerusakan.ganti", "rencana_tim", rencana=rencana)
        putus, radio = (p("kerusakan.putus_box"), p("kerusakan.radio_box", bagian=x)) if berat else (p("kerusakan.putus"), p("kerusakan.radio", bagian=x, pct=n, berat=n >= 40))
    elif j == "penalti":
        n, g = d["total"], f.get("gap_belakang")
        b = [baris("engineer", "penalti.kena", "", "kejadian_total", total=n), baris("strategi", "penalti.gap", "", *(["gap_belakang"] if g is not None else []), gap=g, aman=g is not None and g > n)]
        putus, radio = p("penalti.putus", total=n), p("penalti.radio", total=n)
    elif j == "bbm":
        n = dibulatkan(abs(d["lebih"]))
        b = [baris("performa", "bbm.kurang", "", "fuel_lebih_lap", lap=n), baris("performa", "bbm.hemat", ""), baris("engineer", "bbm.pelan", "")]
        putus, radio = p("bbm.putus"), p("bbm.radio", lap=n)
    else:
        b, putus, radio = [baris("engineer", "lain", "", judul=k["judul"])], p("lain.putus"), p("lain.radio", judul=k["judul"])
    for x in b:
        x["data"] = [n for n in x["data"] if n in f]
    return {"baris": b[:5], "keputusan": putus, "radio": radio}


# ---------- validasi ----------
# kata bilangan tiap bahasa, lalu kata yang lazim dipakai tanpa menyebut data
_ANGKA = re.compile(r"\d+(?:[.,]\d+)?")
_ID = {"nol": 0, "satu": 1, "dua": 2, "tiga": 3, "empat": 4, "lima": 5, "enam": 6, "tujuh": 7, "delapan": 8, "sembilan": 9, "sepuluh": 10, "sebelas": 11, "seratus": 100}
_EN = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_PULUH = {w: i * 10 for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
_s = "|".join
_KATA_ID = re.compile(rf"\b({_s(_ID)})(?:\s+(belas|puluh)(?:\s+({_s(list(_ID)[1:10])}))?)?(?:\s+koma\s+({_s(list(_ID)[:10])}))?\b", re.I)
_KATA_EN = re.compile(rf"\b(?:({_s(_PULUH)})(?:[\s-]({_s(list(_EN)[1:10])}))?|({_s(sorted(_EN, key=len, reverse=True))}))(?:\s+point\s+({_s(list(_EN)[:10])}))?\b", re.I)
_BIASA = {"id": re.compile(r"\b(satu[- ]satu|dua kali|dua-duanya|salah satu|satu pit stop|satu per satu|kedua|satu lagi)\b", re.I),
          "en": re.compile(r"\b(one by one|one more|one of|no one|one[- ](?:pit )?stop(?:per)?|two[- ](?:pit )?stops?|this one|that one|the one|last one|next one|one last|one thing|one another|one go|one lap away)\b", re.I)}


def angka_di(teks: str, bahasa: str = UTAMA) -> set[float]:
    """Semua bilangan di teks, termasuk yang ditulis dengan kata."""
    t = _BIASA[bahasa].sub(" ", teks) if bahasa in _BIASA else teks
    # kode ban, tikungan (T7), dan posisi (P4) tetap dihitung sebagai angka
    out = {float(x.replace(",", ".")) for x in _ANGKA.findall(t)}
    if bahasa == "id":
        for m in _KATA_ID.finditer(t):
            a = _ID[m[1].lower()]
            if m[2]:
                a = a + 10 if m[2].lower() == "belas" else a * 10 + (_ID[m[3].lower()] if m[3] else 0)
            out.add(a + _ID[m[4].lower()] / 10 if m[4] else float(a))
    elif bahasa == "en":
        for m in _KATA_EN.finditer(t):
            a = _PULUH[m[1].lower()] + (_EN[m[2].lower()] if m[2] else 0) if m[1] else _EN[m[3].lower()]
            out.add(a + _EN[m[4].lower()] / 10 if m[4] else float(a))
    return out


def angka_boleh(f: Fakta, bahasa: str = UTAMA) -> set[float]:
    out: set[float] = set()
    for v in f.values():
        if isinstance(v, bool):
            continue
        if isinstance(v, (int, float)):
            out |= {dibulatkan(abs(float(v)), 1), float(bulat(abs(v)))}
        else:
            out |= angka_di(penyusun(bahasa).teks(v), bahasa)
    return out


def jadi(n: Any, bahasa: str) -> Any:
    """Naskah dengan semua pesannya sudah menjadi kalimat."""
    if adalah_pesan(n):
        return penyusun(bahasa, True)(n)
    return {k: jadi(v, bahasa) for k, v in n.items()} if isinstance(n, dict) else [jadi(v, bahasa) for v in n] if isinstance(n, list) else n


def periksa_naskah(n: Any, f: Fakta, bahasa: str = UTAMA) -> list[str]:
    """Daftar pelanggaran; kosong berarti naskah layak dipakai. Naskah berisi pesan disusun dulu dalam bahasa yang diperiksa."""
    n = jadi(n, bahasa)
    if not isinstance(n, dict) or not isinstance(n.get("baris"), list) or not isinstance(n.get("radio"), str) or not isinstance(n.get("keputusan"), str):
        return ["bentuk JSON salah"]
    salah: list[str] = []
    if not 2 <= len(n["baris"]) <= 6:
        salah.append("jumlah baris harus 2 sampai 6")
    boleh = angka_boleh(f, bahasa)
    for b in n["baris"]:
        if not isinstance(b, dict) or b.get("agent") not in AGENT or not isinstance(b.get("ucapan"), str) or not b["ucapan"].strip() or not isinstance(b.get("alasan", ""), str) or not isinstance(b.get("data", []), list):
            salah.append("baris tidak lengkap")
            continue
        if len(b["ucapan"].split()) > 22:
            salah.append("ucapan terlalu panjang")
        if any(x not in f for x in b.get("data", [])):
            salah.append("menyebut data yang tidak diberikan")
    if len(n["radio"].split()) > MAKS_RADIO or not n["radio"].strip():
        salah.append("radio kosong atau lebih dari 15 kata")
    teks = " ".join([n["radio"], n["keputusan"], *(f"{b.get('ucapan', '')} {b.get('alasan', '')}" for b in n["baris"] if isinstance(b, dict))])
    if berlawanan(f"{n['keputusan']} {n['radio']}", str(f.get("rencana_aksi", ""))):
        salah.append("keputusan berlawanan dengan rencana tim")
    if kata := periksa.campur(teks, bahasa):
        salah.append(f"bahasa campur: '{kata}'")
    if sebab := periksa.janggal(n["radio"], str(f.get("rencana_aksi", ""))) or periksa.janggal(n["keputusan"], str(f.get("rencana_aksi", ""))):
        salah.append(sebab)
    asing = {x for x in angka_di(teks, bahasa) if not any(abs(x - y) < .051 for y in boleh)}
    if asing:
        salah.append(f"angka tidak ada di data: {sorted(asing)}")
    return salah


SKEMA = {"type": "OBJECT", "required": ["baris", "keputusan", "radio"], "properties": {
    "baris": {"type": "ARRAY", "items": {"type": "OBJECT", "required": ["agent", "ucapan", "alasan", "data"], "properties": {"agent": {"type": "STRING", "enum": list(AGENT)}, "ucapan": {"type": "STRING"}, "alasan": {"type": "STRING"}, "data": {"type": "ARRAY", "items": {"type": "STRING"}}}}},
    "keputusan": {"type": "STRING"}, "radio": {"type": "STRING"}}}


def perintah(k: dict[str, Any], f: Fakta, bahasa: str = UTAMA) -> str:
    """Perintah untuk Gemini dalam bahasa kru. Nama data tetap sama di semua bahasa; artinya ditulis di sebelahnya bila bahasanya bukan Indonesia."""
    T = penyusun(bahasa)
    baris = "\n".join(f"- {n}{'' if bahasa == UTAMA else ' (' + T('fakta.' + n) + ')' if 'fakta.' + n in KATALOG[bahasa] else ''}: {T.teks(v)}" for n, v in f.items())
    return T("perintah.rapat", judul=k["judul"], utama=", ".join(k["agent"]), data=baris, rencana=f.get("rencana_tim") or pesan("perintah.tanpa_rencana"), alasan=f.get("rencana_alasan") or pesan("perintah.tanpa_alasan"))
