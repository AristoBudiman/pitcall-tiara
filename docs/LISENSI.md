# Lisensi dan kredit

*Licenses and credits. The names, sources, and licenses below are the same in every language.*

PitCall proyek penggemar yang tidak resmi. PitCall tidak berafiliasi dengan, tidak disponsori, dan tidak disetujui oleh Formula 1, FIA, EA, Codemasters, tim mana pun, atau pembuat komponen di bawah. Semua merek milik pemiliknya masing-masing.

*PitCall is an unofficial fan project. It is not affiliated with, sponsored, or endorsed by Formula 1, the FIA, EA, Codemasters, any team, or the makers of the components below. All trademarks belong to their owners.*

## Kode PitCall

Hak cipta kode dan gambar buatan PitCall ada pada pembuatnya. Kodenya bisa dibaca, tetapi belum ada izin untuk menyalin, mengubah, atau menyebarkannya.

*Copyright in PitCall's own code and artwork stays with its author. The code can be read, but no permission is granted yet to copy, modify, or redistribute it.*

## Model 3D, animasi, dan huruf

| Yang dipakai | Pembuat dan sumber | Lisensi | Perubahan |
|---|---|---|---|
| "F1 2026 concept (polygon model)" | [Qvist_designs](https://sketchfab.com/Qvist_Designs) di [Sketchfab](https://sketchfab.com/3d-models/f1-2026-concept-polygon-model-ea3bde709b1e4dc9b0ec8557d106ed42) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Dimodifikasi: disederhanakan, bagian dalam dibuang, roda dibuat ulang supaya bisa berputar, livery fiktif, dan dijadikan gambar 2D tampak atas dan samping |
| Tubuh, rambut, dan tekstur kulit kru | [Quaternius](https://quaternius.com), Universal Base Characters | [CC0](https://creativecommons.org/publicdomain/zero/1.0/) | Seragam, sepatu, headset, dan kacamata buatan sendiri |
| Animasi kru | [Quaternius](https://quaternius.com), Universal Animation Library 1 dan 2 | CC0 | Sebagian gerakan buatan sendiri |
| Benda kecil di garasi | [Kenney](https://kenney.nl), Furniture Kit dan Racing Kit | CC0 | Diwarnai ulang |
| Ruangan, perabot, dan bahan | Buatan sendiri | | |
| Alegreya Sans, Lexend, Barlow | Paket [Fontsource](https://fontsource.org) | SIL OFL 1.1 | |

## Suara

| Yang dipakai | Sumber | Lisensi | Catatan |
|---|---|---|---|
| Suara bahasa Indonesia `news_tts` | [Suara Piper](https://huggingface.co/rhasspy/piper-voices), dilatih dari [data_indsp_news_tts](https://github.com/s-sakti/data_indsp_news_tts) | [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) | **Tidak untuk tujuan komersial** |
| Suara bahasa Inggris `northern_english_male` | [Suara Piper](https://huggingface.co/rhasspy/piper-voices), dilatih dari [OpenSLR 83](https://www.openslr.org/83/) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) | |
| Pengenal ucapan Whisper base, diunduh bila dipilih | [Systran/faster-whisper-base](https://huggingface.co/Systran/faster-whisper-base), dari [Whisper](https://github.com/openai/whisper) buatan OpenAI | MIT | |

Kedua suara dipakai tanpa diubah.

## Piper: program terpisah berlisensi GPL

Suara tanpa internet dibuat oleh [Piper](https://github.com/OHF-Voice/piper1-gpl) (`piper-tts`), yang memuat [eSpeak NG](https://github.com/espeak-ng/espeak-ng). Keduanya berlisensi **GPL-3.0**.

Piper berjalan sebagai program sendiri. PitCall mengirim teks dan menerima suara, tanpa memuat kodenya. Program penghubungnya, `pitwall/piper/pekerja.py`, ikut dilisensikan GPL-3.0. Teks lengkap lisensinya ada di `pitwall/piper/COPYING`, dan di folder `lisensi/piper-GPL-3.0` pada aplikasi yang terpasang. Kode sumber versi yang dipakai tersedia di tautan di atas dan di [PyPI](https://pypi.org/project/piper-tts/#files).

## Paket yang ikut di installer

Teks lisensi setiap paket ada di folder `lisensi` pada aplikasi yang terpasang. Buka lewat Pengaturan, Tentang, Lisensi.

| Lisensi | Paket |
|---|---|
| MIT | Electron, React, Three.js, react-three-fiber, drei, uPlot, FastAPI, faster-whisper, CTranslate2, ONNX Runtime, miniaudio, sounddevice dan PortAudio |
| BSD | NumPy, Starlette, uvicorn, httpx, websockets, Chromium di dalam Electron |
| Apache 2.0 | google-genai, tokenizers, huggingface_hub, aiohttp, requests, cryptography |
| LGPL | pygame dan SDL (LGPL 2.1 dan zlib), edge-tts (LGPL 3.0), FFmpeg di dalam Electron (LGPL 2.1) |
| MPL 2.0 | certifi, tqdm (bersama MIT) |
| PSF | Python |

Paket LGPL dipasang sebagai berkas terpisah di folder `resources/python/site-packages`, jadi bisa diganti dengan versi lain.

## Layanan dari internet

- **Suara natural** memakai layanan suara daring Microsoft Edge lewat `edge-tts`. Itu bukan layanan resmi untuk aplikasi lain, jadi bisa berubah atau berhenti kapan saja. Bila tidak bisa dihubungi, PitCall memakai Piper.
- **Gemini** hanya dipakai bila kamu memasang key milikmu sendiri, dan tunduk pada ketentuan Google.
