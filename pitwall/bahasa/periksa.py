"""Memeriksa kalimat jadi dari Gemini sebelum diucapkan: benar satu bahasa, dan tidak menyuruh dua hal sekaligus.

Istilah F1 berbahasa Inggris (box, push, gap, stay out) sah di kalimat Indonesia, jadi yang dicari adalah kata tugas: "Box is not needed, stay out"
ditolak karena "is" dan "not", bukan karena "box". Hanya pustaka bawaan, dipakai server dan kru.
"""
from __future__ import annotations

import re

# kata tugas dan kata sehari-hari yang tidak pernah menjadi istilah radio dalam bahasa lain
KHAS: dict[str, frozenset[str]] = {
    "en": frozenset("is are was were isn't aren't not needed need needs the you your you're we our we're they their he she it it's its with and or but for from this that there will would won't have has had can can't could should must been does don't doesn't "
                    "his her my then than still just only when where what which who how why into because while about keep going looks look want now please continue continuing close closed closing".split()),
    "id": frozenset("yang di ke dan kita kamu kami dengan tidak belum sudah jangan masih sekarang ini itu untuk dari lanjut lanjutkan tahan ban depan belakang detik mobil hujan bensin aman habis nanti lagi akan bisa ada atau saat setelah sebelum tetap karena kalau "
                    "bila seperti pakai masuk keluar jaga kurang lebih cukup tinggal sampai semua mereka dia saya aku siap hati".split()),
}
# istilah yang memuat kata tugas
ISTILAH = re.compile(r"\b(?:stop[- ]and[- ]go|lift[- ]and[- ]coast|hold position|box this lap|box now|push now|plan [ab]|in[- ]lap|out[- ]lap|p\d+)\b")
_BOX = re.compile(r"\bbox(?:ing)?\b")
_NANTI = re.compile(r"\b(?:lap \w+|window|jendela|rencana|plan|nanti|kalau|bila|if|when|sebelum|setelah|before|after|jangan|tidak|belum|tanpa|don't|do not|not|no need|siap|ready|later|until|sampai|perlu)\b")
_TAHAN = re.compile(r"\b(?:stay out|lanjut dengan|tetap di trek|jangan box|tahan dulu|don't box|do not box|lanjut sampai)\b")


def campur(teks: str, bahasa: str) -> str | None:
    """Kata pertama yang jelas berasal dari bahasa lain, atau None."""
    t = ISTILAH.sub(" ", teks.lower().replace("’", "'"))
    asing = {k for b, isi in KHAS.items() if b != bahasa for k in isi} - KHAS.get(bahasa, frozenset())
    return next((k for k in re.findall(r"[a-z']+", t) if k in asing), None)


def janggal(teks: str, aksi: str = "") -> str | None:
    """Kalimat yang tidak punya satu arti: menyebut box begitu saja padahal rencananya bukan box, atau menyuruh box sekaligus melarangnya."""
    for kalimat in re.split(r"[.!?;]+", teks.lower().replace("’", "'")):
        if not _BOX.search(kalimat):
            continue
        if _TAHAN.search(kalimat) and not re.search(r"\b(?:jangan|tidak|belum|don't|do not|not|no) (?:perlu |need to )?box", kalimat):
            return "box dan tidak box dalam satu kalimat"
        if aksi and aksi != "box" and not _NANTI.search(kalimat):
            return "menyebut box padahal rencananya tidak box sekarang"
    return None
