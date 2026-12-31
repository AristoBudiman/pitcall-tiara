"""Membuat docs/stream-deck.json, docs/STREAM-DECK.md, docs/DECKIT.md, dan tab DecKit di aksi/deckit/ dari pitwall/aksi/daftar.json dan halaman.json. Pakai: python skrip/dokumen_aksi.py [--periksa]"""
import json
import sys
from pathlib import Path

PW = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(PW / "bahasa")]
from susun import KATALOG, penyusun  # noqa: E402

D = json.loads((PW / "aksi" / "daftar.json").read_text(encoding="utf-8"))
H = json.loads((PW / "aksi" / "halaman.json").read_text(encoding="utf-8"))
ID = penyusun("id")


def lengkap(x: dict, b: str) -> dict:
    """Aksi dengan nama dan penjelasan satu bahasa, sama dengan jawaban GET /pitwall/aksi."""
    T, k = penyusun(b), f"aksi.{x['id']}"
    return {"id": x["id"], "nama": T(f"{k}.nama"), "kelompok": T(f"aksi_kelompok.{x['kelompok']}"), **{a: v for a, v in x.items() if a not in ("id", "kelompok")}, "penjelasan": T(f"{k}.penjelasan") if f"{k}.penjelasan" in KATALOG[b] else T("aksi.buka_panel", nama=T(f"{k}.nama"))}


A = [lengkap(x, "id") for x in D]
HALAMAN = [(ID(f"halaman.{h['id']}.nama"), [t[0] for t in h["tombol"]]) for h in H]


def isi_json() -> str:
    d = {"versi": 1, "alamat": "http://127.0.0.1:8100", "tekan": "POST /pitwall/aksi/{id}", "daftar": "GET /pitwall/aksi", "siaran": "ws://127.0.0.1:8100/ws/aksi", "aksi": A, "nama_lain": {b: {x["id"]: {a: lengkap(x, b)[a] for a in ("nama", "kelompok", "penjelasan")} for x in D} for b in KATALOG if b != "id"}, "halaman": [{"nama": n, "aksi": x} for n, x in HALAMAN]}
    return json.dumps(d, ensure_ascii=False, indent=1) + "\n"


def isi_deckit(h: dict, bahasa: str) -> str:
    """Satu tab DecKit: urutan tombol dari kiri ke kanan, `keys` hanya cadangan bila HTTP tidak sampai."""
    T, pintas = penyusun(bahasa), {x["id"]: x["pintasan"].lower() for x in A}
    b = [json.dumps({"label": T(f"aksi.{i}.label"), "icon": ikon, "action": {"type": "hotkey", "keys": pintas[i]}}, ensure_ascii=False) for i, ikon in h["tombol"]]
    kepala = json.dumps({"name": T(f"halaman.{h['id']}.nama"), "icon": h["ikon"], "columns": 5}, ensure_ascii=False)[:-1]
    return '{"deckit": "tab", "page": ' + kepala + ', "buttons": [\n  ' + ",\n  ".join(b) + "\n]}}\n"


def isi_md() -> str:
    nama = {x["id"]: x["nama"] for x in A}
    t = ["| id | Nama | Kelompok | Pintasan | Jenis | Warna | Ikon | Yang terjadi |", "|---|---|---|---|---|---|---|---|"]
    t += [f"| `{x['id']}` | {x['nama']} | {x['kelompok']} | {x['pintasan']} | {x['jenis']} | `{x['warna']}` | {x['ikon']} | {x['penjelasan']} |" for x in A]
    h = [f"**{n}**\n\n" + "\n".join("| " + " | ".join(nama[i] for i in x[b:b + 5]) + " |" + ("\n|" + "---|" * 5 if b == 0 else "") for b in range(0, 15, 5)) for n, x in HALAMAN]
    return f"""# Stream deck untuk PitCall

Daftar semua yang bisa diperintah dari luar. **Dibuat otomatis** oleh `pitwall/skrip/dokumen_aksi.py` dari `pitwall/aksi/daftar.json` dan `pitwall/bahasa/`; jangan diubah dengan tangan. Daftar yang sama untuk program ada di [stream-deck.json](stream-deck.json).

Ada {len(A)} aksi. Semuanya bekerja saat game yang aktif dan tidak pernah mengambil fokus dari game.

Untuk DecKit, bacalah [DECKIT.md](DECKIT.md): cukup pintasan biasa, tanpa kode atau tampilan khusus. PitCall sendiri yang menjawab di layarnya setiap kali tombol ditekan. HTTP di bawah ini hanya pilihan untuk program lain, misalnya skrip sendiri.

## Lewat HTTP

```
POST http://127.0.0.1:8100/pitwall/aksi/cuaca
```

Tanpa isi dan tanpa kunci. Balasannya datang di bawah 100 ms:

```json
{{"ok": true, "id": "cuaca", "selesai": true, "keadaan": {{"aktif": true, "tersedia": true, "teks": "hujan 5 mnt", "tingkat": 1}}}}
```

`selesai` false berarti perintahnya sudah dikirim tetapi layar belum sempat menjawab; jangan dikirim ulang.

| Kode | Artinya | Yang sebaiknya ditampilkan |
|---|---|---|
| 200 | Dijalankan | Keadaan baru dari balasan |
| 403 | Bukan dari komputer ini, atau dikirim dari halaman web lain | Kirim tanpa header `Origin`, ke 127.0.0.1 |
| 404 | id tidak dikenal | Ambil ulang daftarnya |
| 409 | Server menyala tetapi garasi belum terbuka | "Garasi tertutup" |
| tidak tersambung | Aplikasi mati | "PitCall mati", tombol redup |

Port 8100 bisa bergeser sampai 8109 bila dipakai program lain. Garasi yang benar menjawab `GET /pitwall/status` dengan kolom `mode`.

## Keadaan tombol

`GET /pitwall/aksi` memberi `{{"hidup": true, "aksi": [...]}}`. Tiap aksi membawa semua kolom di tabel bawah ditambah `keadaan`. `nama`, `kelompok`, `penjelasan`, dan `teks` mengikuti bahasa yang aktif, disebut di `bahasa` ("id" atau "en"); `id` tidak pernah berubah, jadi jangan mengenali tombol dari namanya.

| Kolom | Isi |
|---|---|
| `aktif` | Sedang menyala: panelnya terbuka, kameranya terpilih, atau suaranya bisu |
| `tersedia` | Bisa ditekan sekarang. Redupkan tombolnya bila false |
| `teks` | Teks pendek untuk tombol, misalnya "hujan 5 mnt" atau "MAH 0,8 dtk". Boleh kosong |
| `tingkat` | 0 aman, 1 perhatikan (kuning `#f4c04e`), 2 bertindak (merah `#ff6a55`) |
| `bisaNaik`, `bisaTurun` | Hanya pada kedua aksi gulir: masih ada isi di arah itu |

`hidup` false berarti server menyala tetapi tidak ada layar garasi yang terbuka.

Supaya tidak perlu bertanya terus, buka `ws://127.0.0.1:8100/ws/aksi`. Pesan pertama `{{"jenis": "utuh", "hidup": ..., "aksi": [...]}}`, lalu setiap ada perubahan `{{"jenis": "keadaan", "hidup": true, "isi": {{"cuaca": {{...}}}}}}` berisi yang berubah saja. Pesan `utuh` dikirim lagi saat bahasa diganti. Kanal yang sama menerima tekanan: `{{"aksi": "ban"}}`, dibalas `{{"jenis": "balasan", "id": "ban", "ok": true}}`. Bila kanalnya putus, anggap aplikasi mati dan coba sambung lagi tiap 2 detik.

## Gulir

`gulir-naik` dan `gulir-turun` menggulir bagian yang sedang dibuka tanpa perlu diklik. Sekali tekan bergeser tiga perempat tinggi yang terlihat. Tekanan cepat terkumpul, jadi kirim semuanya.

Untuk menahan: kirim `POST /pitwall/aksi/gulir-turun?fase=tahan` saat tombol sudah ditahan sekitar 350 ms, lalu `?fase=lepas` saat dilepas. Bila tanda lepasnya hilang, gulirnya berhenti sendiri setelah 6 detik.

## Menekan dua kali

| Jenis | Ditekan lagi |
|---|---|
| `saklar` | Menutup atau membatalkan dirinya. Dipakai panel dan hal lain yang keadaannya terlihat di layar |
| `pilihan` | Tidak berubah: kamera, panggung, dan susunan tetap pada pilihan itu. Pulangnya lewat Utama |
| `sekali` | Tidak berubah |
| `gulir` | Selalu maju |

Setiap tekanan dijawab dengan tulisan besar di layar dalam 100 ms, termasuk yang tidak berpengaruh ("Tidak ada panel untuk digulir"). Suara yang bisu, susunan atau panggung yang terkunci, dan obrolan yang mati selalu tertulis di pojok kiri atas beserta cara melepasnya.

## Utama

`beranda` membawa layar pulang dari keadaan apa pun dengan satu tekanan: semua panel tertutup, dan susunan, panggung, kamera, spion, serta grafik otomatis lagi. Suara, bahasa, dan mode hemat tidak ikut berubah. Yang tampil sesudahnya mengikuti keadaan:

| Keadaan | Tampilan utama |
|---|---|
| Balapan | Lintasan dengan kamera sutradara: seluruh trek, mendekat saat ada duel atau mobil yang di-lap. Spion muncul saat ada ancaman |
| Latihan dan kualifikasi | Lintasan seluruh trek dengan grafik lap di bawahnya |
| Time trial | Lintasan mengikuti mobilku, dengan grafik lap di bawahnya |
| Di pit | Mobilku besar: ban, kerusakan, dan yang sedang diganti |
| Di luar sesi | Garasi |

## Pintasan

Pintasan global hanya ada di aplikasi desktop ("PitCall.exe") dan memakai F13 sampai F24, sendiri atau dengan Shift dan Ctrl. Tombol itu tidak ada di papan ketik biasa dan tidak dipakai F1 25. Tidak ada yang memakai F8, tombol push-to-talk bawaan. Pemilik bisa mengubah atau mematikannya di Pengaturan, dan yang gagal didaftarkan disebut di sana.

## Daftar aksi

{chr(10).join(t)}

`ikon` adalah nama gambar yang disarankan. Bentuk SVG aslinya ada di `pitwall/web/src/panggung/gambar.tsx` untuk ke-14 fitur. `warna` adalah warna kru yang mengurusnya; pakai untuk garis atau gambar, bukan seluruh tombol, supaya kuning dan merah tetap berarti.

## Susunan halaman yang disarankan

Lima kolom, tiga baris. Gulir selalu di kolom paling kanan dan Utama selalu di pojok kanan bawah, supaya jari hafal tempatnya.

Untuk DecKit ketiganya sudah jadi berkas tab: {", ".join(f"[{ID(f'halaman.{h["id"]}.berkas')}](../aksi/deckit/{ID(f'halaman.{h["id"]}.berkas')})" for h in H)}. Versi Inggrisnya, dengan id dan pintasan yang sama, ada di [aksi/deckit/en/](../aksi/deckit/en/). Tab yang sudah terpasang tetap bekerja dalam bahasa apa pun; yang berbeda hanya labelnya. Di aplikasi ada di Pengaturan, "Simpan tab untuk DecKit"; yang disimpan dari sana mengikuti bahasa yang aktif dan pintasan yang sudah diubah pemakai. Masukkan di editor DecKit lewat Tambah tab, Dari berkas. Urutan, label, dan ikonnya dari `pitwall/aksi/halaman.json`.

{(chr(10) * 2).join(h)}
"""


def isi_deckit_md() -> str:
    """Prompt siap kirim untuk agent DecKit."""
    pintas = {x["id"]: x["pintasan"] for x in A}
    T = ID
    bagian = []
    for h in H:
        baris = "\n".join(f"| {n // 5 + 1} | {n % 5 + 1} | {T(f'aksi.{i}.label')} | `{ikon}` | `{pintas[i].lower()}` |" for n, (i, ikon) in enumerate(h["tombol"]))
        bagian.append(f"### {T(f'halaman.{h["id"]}.nama')} (ikon tab `{h['ikon']}`)\n\n| Baris | Kolom | Nama | Ikon | Pintasan |\n|---|---|---|---|---|\n{baris}")
    return f"""# Prompt untuk DecKit

Salin semua di bawah garis ini ke agent yang mengerjakan DecKit. **Dibuat otomatis** oleh `pitwall/skrip/dokumen_aksi.py`.

---

Atur tiga tab di preset **F1** milik pemakai supaya memakai tombol di bawah ini. Pekerjaannya hanya mengisi setelan (`data/config.json` atau lewat editornya).

- Semua tombol berjenis `hotkey` biasa: satu tombol mengirim satu pintasan. **Jangan menambah kode, jenis aksi, tampilan, lampu, atau integrasi khusus PitCall.** PitCall sendiri yang menjawab di layarnya setiap kali tombol ditekan.
- Tiap tab 5 kolom x 3 baris. Urutannya persis seperti tabel, dan **Utama** selalu di pojok kanan bawah.
- Hapus tombol PitCall lama di preset itu yang tidak ada di tabel, termasuk **Sematkan** dan **Kembali**. Tab dan preset lain jangan disentuh.
- Cadangkan setelannya dulu. Sesudahnya, buka tiap tab dan pastikan 15 tombolnya terbaca.
- Pintasannya F13 sampai F24 dengan Shift dan Ctrl. Tidak ada di papan ketik biasa dan tidak dipakai F1 25. Bila game itu terdaftar di `game_guard`, `hotkey` akan diblokir selama balapan; keluarkan dari daftar itu.

{(chr(10) * 2).join(bagian)}

Tiga tab ini juga tersedia sebagai berkas siap masuk lewat Tambah tab, Dari berkas: {", ".join(f"`{ID(f'halaman.{h["id"]}.berkas')}`" for h in H)} di `pitwall/aksi/deckit/`.
"""


def semua() -> dict[Path, str]:
    D = PW / "docs"
    dokumen = {D / "DECKIT.md": isi_deckit_md(), D / "stream-deck.json": isi_json(), D / "STREAM-DECK.md": isi_md()} if D.is_dir() else {}
    return {**dokumen, **{PW / "aksi" / "deckit" / penyusun(b)(f"halaman.{h['id']}.berkas"): isi_deckit(h, b) for h in H for b in KATALOG}}


if __name__ == "__main__":
    beda = {f: isi for f, isi in semua().items() if not f.exists() or f.read_text(encoding="utf-8") != isi}
    nama = ", ".join(f.name for f in beda)
    if "--periksa" in sys.argv:
        print("ketinggalan: " + nama if beda else "sama dengan kode")
        sys.exit(bool(beda))
    for f, isi in beda.items():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(isi, encoding="utf-8", newline="\n")
    print("ditulis:", nama or "tidak ada perubahan")
