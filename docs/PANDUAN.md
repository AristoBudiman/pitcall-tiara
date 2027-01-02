# Panduan PitCall

[Memasang](#memasang) · [Menyambungkan F1 25](#menyambungkan-f1-25) · [Memakai](#memakai) · [Radio](#radio) · [Panel tombol](#panel-tombol) · [PitCall Pro](#pitcall-pro) · [Masalah umum](#masalah-umum) · [Data dan privasi](#data-dan-privasi) · [Memperbarui dan mencopot](#memperbarui-dan-mencopot)

## Memasang

1. Unduh `PitCall-Setup` dari [halaman Releases](../../../releases).
2. Buka berkasnya. Pemasangan berjalan sendiri tanpa hak administrator, lalu PitCall terbuka.
3. Pilih bahasa, lalu pilih memakai PitCall tanpa AI atau dengan key Gemini milikmu. Keduanya bisa diganti nanti di Pengaturan.

Butuh Windows 11 64-bit, sekitar 1,2 GB ruang kosong, dan F1 25 versi PC di laptop yang sama.

### Peringatan Windows saat memasang

Installer PitCall belum ditandatangani dengan sertifikat berbayar, jadi Windows belum mengenal pembuatnya. Yang mungkin muncul:

- **"Windows protected your PC".** Bila kamu mengunduhnya dari halaman Releases resmi dan memercayainya, klik **More info**, lalu **Run anyway**.
- **Smart App Control memblokirnya.** Fitur ini tidak punya pengecualian per aplikasi, jadi PitCall belum bisa dipasang di laptop yang menyalakannya. Jangan mematikannya hanya untuk PitCall.
- **Antivirus memeriksa berkasnya lebih dulu.** Avast, misalnya, bisa menahan berkas yang belum banyak dikenal selama beberapa menit. Tunggu sampai selesai. Jangan mematikan antivirus. Bila berkasnya tetap ditolak, jangan dipaksa.

Kamu bisa memastikan berkasnya sama dengan yang diterbitkan: cocokkan SHA-256-nya dengan yang tertulis di halaman Releases.

## Menyambungkan F1 25

Cukup sekali. Di dalam game, buka **Settings**, lalu **Telemetry Settings**:

| Setelan | Nilai |
|---|---|
| UDP Telemetry | On |
| UDP Broadcast Mode | Off |
| UDP IP Address | 127.0.0.1 |
| UDP Port | 20777 |
| UDP Send Rate | 60Hz, atau 20Hz bila laptopnya berat |
| UDP Format | 2025 |
| Your Telemetry | Public |

Masuk ke lintasan, dan garasinya hidup sendiri.

## Memakai

- **Belum mau membuka game?** Pilih Simulasi untuk balapan contoh yang berjalan sendiri, atau Replay contoh dari menu di pojok kiri atas.
- **Klik apa saja.** Monitor, kru, mobil, dan angka membuka datanya. Baris di bawah selalu berisi semua fitur; yang butuh perhatian menyala.
- **Utama** di pojok kiri atas, atau tombol `H`, membawamu pulang dari keadaan apa pun. `Esc` kembali satu langkah.
- **Tombol cepat:** `1` sampai `9` dan `0` membuka data, `/` mencari, `F11` layar penuh.
- **Replay.** Balapanmu disimpan sendiri dan bisa diputar lagi.
- **Game terasa berat?** Nyalakan Mode hemat di Pengaturan.

## Radio

Buka **Pengaturan**, bagian **Bicara lewat radio**, klik **Pilih tombol setir**, lalu tekan tombol yang kamu mau. Saat balapan, tahan tombol itu, bertanya, lalu lepas. Tanpa setir, pakai `F8` di papan ketik.

Yang bisa ditanyakan tanpa AI antara lain: gap ke depan dan belakang, posisi, sisa lap, umur ban, bahan bakar, cuaca, kerusakan, dan kapan masuk pit.

Supaya kru bisa mendengarmu, pilih salah satu:

- **Unduh pengenal ucapan** di bagian yang sama, sekali saja, sekitar 148 MB. Suaramu dikenali di laptopmu.
- **Pasang key Gemini** milikmu di Pengaturan. Pertanyaannya bisa lebih bebas. Pemakaiannya mengikuti kuota dan ketentuan Google.

### Suara bahasa Indonesia

Suara Inggris sudah ikut di PitCall. Suara Indonesia memakai suara dari Windows, yang perlu ditambahkan sekali.

Menambah **bahasa** dan menambah **suara** adalah dua hal yang berbeda. Bahasa Indonesia di **Language & region** mengatur tampilan dan papan ketik, dan tidak selalu ikut memasang suaranya. Yang dibutuhkan PitCall adalah suaranya:

1. Di PitCall, buka **Pengaturan**, bagian **Bahasa**, lalu klik **Buka setelan suara Windows**. Jalan lainnya: **Settings** Windows, **Time & language**, lalu **Speech**.
2. Di bagian **Manage voices**, klik **Add voices**.
3. Pilih **Indonesian**, lalu **Add**, dan tunggu sampai selesai diunduh.
4. Kembali ke PitCall, klik **Periksa lagi**, lalu **Coba suara**.

Bila Indonesian tidak ada di daftar atau suaranya tetap tidak muncul, klik kanan tombol Start, pilih **Terminal (Admin)**, lalu jalankan:

```powershell
Add-WindowsCapability -Online -Name "Language.TextToSpeech~~~id-ID~0.0.1.0"
```

Bila sudah terpasang tetapi PitCall belum menemukannya, tutup PitCall lalu buka lagi. Tanpa suara itu, semua ucapan kru tetap tampil sebagai teks.

## Panel tombol

Semua fitur bisa dibuka dari DecKit atau stream deck lain tanpa keluar dari game. Di **Pengaturan**, bagian **Stream deck dan pintasan**, simpan halaman tombolnya, lalu masukkan ke DecKit lewat **Tambah tab, Dari berkas**. Stream deck lain cukup mengirim pintasan yang tertulis di sana.

## PitCall Pro

Semua yang sudah ada di PitCall tetap gratis. Pro menambah tren antarsesi dan laporan satu halaman di panel **Analisis**, serta empat suasana garasi di **Pengaturan**.

Buka **Pengaturan**, bagian **PitCall Pro**, lalu pilih berkas lisensi atau tempel kodenya. Langsung aktif, tanpa internet dan tanpa memulai ulang. Lisensi tetap ada setelah PitCall diperbarui, dan berlaku untuk semua versi 1. Di laptop baru, pasang lagi berkas yang sama.

Tren dan laporan dihitung dari lap yang sudah tersimpan di laptopmu, dan tidak ada yang dikirim ke mana pun.

## Masalah umum

**Tertulis "menunggu game" padahal sudah di lintasan.** Periksa lagi tabel di atas. Bila aplikasi telemetri lain sedang terbuka, tutup dulu, karena port 20777 hanya bisa dipakai satu aplikasi.

**Lawan tampil tanpa sebagian datanya.** Di balapan online, F1 25 menyembunyikan data pemain yang memilih **Your Telemetry: Restricted**.

**Tombol setir tidak terbaca.** Sambungkan setirnya sebelum membuka PitCall, lalu pilih tombolnya lagi di Pengaturan.

**Kru hanya tampil sebagai teks.** Untuk bahasa Indonesia, PitCall memakai suara Windows. Bila belum ada, lihat [Suara bahasa Indonesia](#suara-bahasa-indonesia).

**Kru berkata "Sebentar, kucek dulu."** Gemini butuh lebih dari 3 detik. Jawabannya ditunggu sampai 20 detik, dan peringatan genting tetap terdengar selama itu.

**Kru berkata tidak ada sesi yang berjalan.** PitCall tidak menerima data dari game selama 10 detik, misalnya karena gamenya dijeda. Lanjutkan sesinya, lalu tanya lagi.

**Kru berkata Gemini lambat, penuh, atau kuotanya habis.** Key-mu tidak bermasalah. Coba lagi sebentar lagi. Dengan pengenal ucapan terunduh, kru tetap bisa menjawab dari data di laptopmu.

**Pertama kali dibuka terasa lama.** Aplikasi baru bisa tertahan sekitar satu menit di pembukaan pertama. Bila belum juga muncul, tutup lewat Task Manager lalu buka lagi. Sesudah itu biasanya di bawah 30 detik.

**PitCall tidak terbuka atau berhenti.** Pilih **Coba lagi** atau **Buka log** di layar kesalahannya.

## Data dan privasi

- Setelan, riwayat lap, dan replay disimpan di folder data akun Windows-mu (`%APPDATA%\PitCall`), tidak dikirim ke mana pun.
- Key Gemini disimpan di Windows Credential Manager. Dengan key itu, pertanyaan dan ringkasan data balapan dikirim ke Google. Tanpa key, tidak ada yang dikirim ke Google.
- Suara kru dibuat di laptopmu. Teks yang diucapkan kru tidak dikirim ke mana pun.

## Memperbarui dan mencopot

**Memperbarui:** pasang versi baru di atasnya. Setelan dan riwayatmu tetap ada.

**Mencopot:** lewat **Settings, Apps, Installed apps** di Windows. PitCall bertanya apakah datamu ikut dihapus; bila ragu, pilih No.

## Tanpa installer

PitCall juga bisa dijalankan langsung dari kodenya dengan satu perintah. Lihat [Pengembangan](PENGEMBANGAN.md).
