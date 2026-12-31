# SPDX-License-Identifier: GPL-3.0-or-later
"""Program suara terpisah: memuat satu suara Piper dan membacakan kalimat yang dikirim lewat stdin.

Berkas ini satu-satunya yang mengimpor `piper` (GPL-3.0-or-later), jadi berkas ini juga GPL-3.0-or-later (lihat COPYING).
PitCall menjalankannya sebagai proses lain dan hanya bertukar teks dan WAV, tidak memuat Piper ke dalam prosesnya.

Pakai:  python pekerja.py <suara.onnx> [utas=4]
Masuk:  satu JSON per baris, {"teks": "..."}
Keluar: 4 byte panjang (little-endian) lalu WAV sepanjang itu. Panjang 0 berarti kalimat itu gagal; sebabnya di stderr.
        Balasan pertama, sebelum kalimat apa pun, adalah panjang 0 sebagai tanda suaranya siap.
Berhenti sendiri saat stdin ditutup, jadi tidak pernah tertinggal bila PitCall mati.
"""
import io
import json
import os
import struct
import sys
import wave
from pathlib import Path

if (Path(__file__).parent / "lib").is_dir():   # aplikasi terpasang: Piper dan pustakanya sendiri ada di sebelah berkas ini
    sys.path.insert(0, str(Path(__file__).parent / "lib"))


def main() -> int:
    keluar = os.fdopen(os.dup(sys.stdout.fileno()), "wb")   # hanya balasan yang boleh lewat stdout
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    import onnxruntime as ort
    from piper import PiperVoice

    o = ort.SessionOptions()
    o.intra_op_num_threads, o.inter_op_num_threads = int(sys.argv[2]) if len(sys.argv) > 2 else 4, 1
    v = PiperVoice.load(sys.argv[1])
    v.session = ort.InferenceSession(sys.argv[1], sess_options=o, providers=["CPUExecutionProvider"])
    keluar.write(struct.pack("<I", 0))
    keluar.flush()
    for baris in sys.stdin.buffer:
        isi = b""
        try:
            potong = list(v.synthesize(json.loads(baris)["teks"]))
            if potong:
                b = io.BytesIO()
                with wave.open(b, "wb") as w:
                    w.setnchannels(potong[0].sample_channels)
                    w.setsampwidth(2)
                    w.setframerate(potong[0].sample_rate)
                    w.writeframes(b"".join(x.audio_int16_bytes for x in potong))
                isi = b.getvalue()
        except Exception as e:  # noqa: BLE001  satu kalimat gagal tidak menghentikan suaranya
            print(f"{type(e).__name__}: {e}", file=sys.stderr, flush=True)
        keluar.write(struct.pack("<I", len(isi)) + isi)
        keluar.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
