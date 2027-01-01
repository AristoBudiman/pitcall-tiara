# Pengembangan

Butuh Windows 11, [Python 3.13](https://www.python.org/downloads/), dan [Node.js 22](https://nodejs.org/) atau lebih baru.

## Menyiapkan

Dari folder repo, satu perintah menyiapkan semuanya: paket Python dan Node, suara Inggris dari sumber resminya, halaman web, dan aplikasi desktop dengan pintasannya.

```powershell
powershell -ExecutionPolicy Bypass -File pitwall\siapkan.ps1
```

Jalankan lagi setelah foldernya diganti nama atau dipindah. Tambahkan `-TanpaPintasan` bila tidak mau pintasan di Desktop.

## Menjalankan

Buka **PitCall** dari Desktop, atau tanpa aplikasi desktop:

```powershell
powershell -ExecutionPolicy Bypass -File pitwall\mulai.ps1
```

Tambahkan `-Mode simulasi` atau `-Mode replay` untuk mencoba tanpa game. Setelan ada di `config.toml`, dibuat otomatis saat menyiapkan; semua pilihannya dijelaskan di `config.example.toml`.

Suara kru diatur di bagian `[voice]`. Bawaannya suara Windows untuk bahasa Indonesia dan Piper untuk bahasa Inggris. `tts_engine = "edge"` hanya berfungsi bila kamu memasang sendiri paket `edge-tts`; layanannya tidak resmi, jadi tidak ikut di installer.

## Menguji

Sekali di awal, bangun dulu halaman telemetri lama, karena salah satu test memeriksanya:

```powershell
npm --prefix frontend ci; npm --prefix frontend run build
```

```powershell
.venv\Scripts\python.exe pitwall\skrip\uji_lama.py
```

```powershell
.venv\Scripts\python.exe -m pytest -q pitwall/kru/uji
```

```powershell
python pitwall\skrip\uji_server.py
```

Data game untuk test dibuat sendiri oleh `tools/synth_session.py`. Uji aplikasi desktop yang utuh, termasuk radio dan data game tiruan, ada di `pitwall/desktop/uji/utuh.mjs`.

## Membuat installer

```powershell
npm --prefix pitwall/desktop run installer
```

Hasilnya di `pitwall/rilis/`. Modul Pro diambil dari `../tiara-pro` bila folder itu ada; tanpa folder itu, atau dengan `PITCALL_GRATIS=1`, hasilnya versi gratis. Tautan dukungan dan toko ada di `pitwall/tautan.json`. Pertama kali, Python dan suara Inggrisnya diunduh dari sumber resmi.

## Susunan folder

| Folder | Isi |
|---|---|
| `backend/` | Penerima telemetri UDP, penyimpanan lap, strategi, pelatih, dan radio |
| `frontend/` | Dashboard awal; sebagian grafiknya dipakai halaman garasi |
| `pitwall/server/` | Server garasi: rapat kru, simulasi, replay, dan aksi tombol |
| `pitwall/kru/` | Jawaban tanpa AI, suara dua bahasa, dan tombol setir |
| `pitwall/piper/` | Program suara terpisah, GPL-3.0 |
| `pitwall/web/` | Halaman garasi 3D |
| `pitwall/desktop/` | Aplikasi desktop dan installer |
| `pitwall/pemasangan/` | Bahan dan perakit isi installer |
| `pitwall/bahasa/` | Semua teks, Indonesia dan Inggris |
| `pitwall/aksi/` | Daftar aksi dan halaman tombol DecKit |
| `tools/` | Pembuat data game tiruan dan alat bantu |

Format data gamenya mengikuti [spesifikasi UDP resmi dari EA](https://forums.ea.com/blog/f1-games-game-info-hub-en/f1%C2%AE-25-udp-specification/12187347), yang tidak disertakan di sini.
