"""Bahan uji menyeluruh: satu sesi balapan buatan dan dua pertanyaan yang diucapkan Piper. Pakai: python siapkan_utuh.py <folder>"""
import json
import subprocess
import sys
from pathlib import Path

PITWALL = Path(__file__).resolve().parents[2]
REPO = PITWALL.parent
sys.path[:0] = [str(REPO), str(REPO / "backend")]
from tools.synth_session import write_synth_session  # noqa: E402

ke = Path(sys.argv[1])
ke.mkdir(parents=True, exist_ok=True)
if not (ke / "sesi.bin").exists():
    write_synth_session(ke / "sesi.bin", target_player_laps=3, tick_hz=20.0)
SUARA = {"id": ("id_ID-news_tts-medium.onnx", "Gap ke depan berapa?"), "en": ("en_GB-northern_english_male-medium.onnx", "What's the gap to the car ahead?")}
for b, (nama, kalimat) in SUARA.items():
    model = next((f for f in (PITWALL / "suara" / nama, REPO / "voices" / nama, PITWALL / "pemasangan" / "bahan" / f"suara-{b}" / nama) if f.is_file()), None)
    if model is None:   # suara Indonesia ini nonkomersial dan tidak diunduh lagi; pertanyaannya cukup dalam bahasa Inggris
        continue
    p = subprocess.Popen([sys.executable, str(PITWALL / "piper" / "pekerja.py"), str(model)], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    p.stdout.read(4)
    p.stdin.write(json.dumps({"teks": kalimat}).encode() + b"\n")
    p.stdin.flush()
    (ke / f"tanya-{b}.wav").write_bytes(p.stdout.read(int.from_bytes(p.stdout.read(4), "little")))
    p.stdin.close()
    p.wait(10)
