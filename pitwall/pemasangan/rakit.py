"""Merakit isi installer PitCall ke pemasangan/hasil/isi: Python, paketnya, kedua backend, suara, dan halaman web yang sudah dibangun.

Pakai: python pitwall/pemasangan/rakit.py [--gratis]   (dipanggil desktop/bangun-installer.mjs)
Butuh Python 3.13 yang punya pip, dan internet untuk pertama kali. Hasilnya tidak memuat alamat folder tempat ia dirakit.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SINI = Path(__file__).resolve().parent
PITWALL, REPO = SINI.parent, SINI.parents[1]
BAHAN, HASIL = SINI / "bahan", SINI / "hasil"
JADI = HASIL / "isi"
sys.path.insert(0, str(SINI))
import ambil  # noqa: E402

VERSI_PY = "313"
# folder dan berkas yang ikut, dari akar repo; selain ini tidak ada yang disalin
IKUT = ["backend/app", "pitwall/server", "pitwall/kru", "pitwall/kunci", "pitwall/bahasa", "pitwall/aksi", "pitwall/piper", "pitwall/tautan.json",
        "pitwall/pemasangan/ambil.py", "pitwall/pemasangan/bahan.json", "pitwall/pemasangan/telemetri.py", "pitwall/pemasangan/config.awal.toml"]
# alat pengembang onnxruntime: tidak dipakai saat berjalan, dan jalurnya terlalu panjang
ALAT_ONNX = ("onnxruntime/tools", "onnxruntime/transformers", "onnxruntime/quantization")
LEWATI = {"__pycache__", "uji", "data", ".venv", "requirements.txt"}
# adegan rancangan awal dan rekaman balapan asli tidak dipakai aplikasi yang dipasang
WEB_LEWATI = re.compile(r"^(ruang/[abc][-.].*|replay/rekaman\.json\.gz|model/mobil\.glb|assets/.*\.map)$")
# modul Pro ada di repo lain; tanpa folder itu, atau dengan --gratis, hasilnya versi gratis saja
PRO = REPO.parent / "tiara-pro" / "pitcall" / "pitcall_pro"
JEJAK = [str(REPO), str(Path.home()), str(REPO).replace("\\", "/"), str(Path.home()).replace("\\", "/")]


def bahan(nama: str) -> Path:
    f = BAHAN / nama
    if not ambil.lengkap(nama, f, teliti=True):
        print(f"Mengunduh {nama}, {ambil.ukuran(nama) / 1e6:.0f} MB", flush=True)
        ambil.ambil(nama, f)
    return f


def paket(nama: str) -> Path:
    """Pasang daftar paket ke folder, sekali untuk tiap isi daftar."""
    daftar = SINI / f"{nama}.txt"
    f = HASIL / f"paket-{nama}-{hashlib.sha256(daftar.read_bytes()).hexdigest()[:12]}"
    if not (f / ".selesai").exists():
        shutil.rmtree(f, ignore_errors=True)
        print(f"Memasang paket {nama}", flush=True)
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check", "--no-deps", "--no-compile", "--only-binary=:all:", "--platform", "win_amd64",
                        "--python-version", VERSI_PY, "--implementation", "cp", "--target", str(f), "-r", str(daftar)], check=True)
        (f / ".selesai").touch()
    return f


def salin(asal: Path, ke: Path, buang=lambda _: False) -> None:
    if asal.is_file():
        ke.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(asal, ke)
        return
    shutil.copytree(asal, ke, dirs_exist_ok=True, copy_function=shutil.copyfile, ignore=lambda d, isi: [x for x in isi if x in LEWATI or x.endswith((".pyc", ".pyo")) or buang(Path(d, x).relative_to(asal).as_posix())])


def lisensi(paket2: list[Path]) -> None:
    """Teks lisensi asli semua yang ikut, supaya bisa dibaca dari aplikasinya."""
    ke = JADI / "lisensi"
    for p in paket2:
        for d in sorted(p.glob("*.dist-info")):
            nama = d.name.removesuffix(".dist-info")
            for f in d.rglob("*"):
                if f.is_file() and re.search(r"licen[sc]e|copying|notice|authors", f.name, re.IGNORECASE):
                    salin(f, ke / "python-paket" / nama / f.name)
            if not (ke / "python-paket" / nama).exists():
                (ke / "python-paket" / nama).mkdir(parents=True)
                (ke / "python-paket" / nama / "METADATA.txt").write_bytes((d / "METADATA").read_bytes())
    web = PITWALL / "web" / "node_modules"
    for n in ("react", "react-dom", "scheduler", "three", "uplot", "@react-three/fiber", "@react-three/drei", "@fontsource/alegreya-sans", "@fontsource/barlow-condensed", "@fontsource/barlow-semi-condensed", "@fontsource-variable/lexend"):
        f2, d = ke / "halaman-web" / n.replace("/", "-").lstrip("@"), sorted((web / n).glob("LICEN*"))
        for f in d:
            salin(f, f2 / f.name)
        if not d:   # paketnya sendiri tidak membawa teks lisensi
            m = json.loads((web / n / "package.json").read_text(encoding="utf-8"))
            f2.mkdir(parents=True)
            (f2 / "LICENSE.txt").write_text(f"{n} {m['version']}: {m.get('license')}\n{m.get('homepage') or (m.get('repository') or {}).get('url', '')}\n", encoding="utf-8", newline="\n")
    salin(PITWALL / "piper" / "COPYING", ke / "piper-GPL-3.0" / "COPYING.txt")
    (ke / "piper-GPL-3.0" / "SUMBER.txt").write_text(
        "Program suara terpisah di resources/isi/pitwall/piper berlisensi GPL-3.0-or-later.\n"
        "Kode sumbernya: pekerja.py di folder itu, piper-tts 1.8.0 di https://github.com/OHF-Voice/piper1-gpl/tree/v1.8.0\n"
        "(paket sumber: https://pypi.org/project/piper-tts/1.8.0/#files), dan espeak-ng di https://github.com/espeak-ng/espeak-ng\n", encoding="utf-8", newline="\n")
    for f in (BAHAN / "suara-en").glob("*MODEL_CARD.txt"):
        salin(f, ke / "suara" / f.name)
    for f in (PITWALL / "docs" / "LISENSI.md", REPO / "docs" / "LISENSI.md"):
        if f.is_file():
            salin(f, ke / "LISENSI.md")
            break
    else:
        raise SystemExit("docs/LISENSI.md tidak ada")


def bocor(akar: Path) -> list[str]:
    """Berkas yang menyebut alamat komputer perakit, dalam UTF-8 atau UTF-16."""
    cari = [v for x in JEJAK for v in (x.lower().encode(), x.lower().replace("\\", "\\\\").encode(), x.lower().encode("utf-16-le"))]

    def periksa(f: Path) -> str | None:
        b = f.read_bytes().lower()
        return f.relative_to(akar).as_posix() if any(x in b for x in cari) else None
    with ThreadPoolExecutor(8) as x:
        return [r for r in x.map(periksa, [f for f in akar.rglob("*") if f.is_file()]) if r]


def terlalu_panjang() -> list[str]:
    """Windows menolak jalur di atas 260 huruf. Letak pemasangan dan folder sementaranya bisa memakan 90 huruf."""
    return [f for f in ("resources/" + x.relative_to(JADI).as_posix() for x in JADI.rglob("*") if x.is_file()) if len(f) > 168]


def main() -> None:
    web = HASIL / "web"
    if not (web / "index.html").is_file():
        raise SystemExit("Halaman web belum dibangun. Jalankan lewat: npm run installer di pitwall/desktop")
    if sys.version_info[:2] != (3, 13):
        raise SystemExit("Perakitan installer butuh Python 3.13")
    py, suara_en = bahan("python"), bahan("suara-en")
    utama, piper = paket("kebutuhan"), paket("kebutuhan-piper")
    shutil.rmtree(JADI, ignore_errors=True)
    isi, python = JADI / "isi", JADI / "python"
    for x in IKUT:
        salin(REPO / x, isi / x)
    if PRO.is_dir() and "--gratis" not in sys.argv and not os.environ.get("PITCALL_GRATIS"):
        salin(PRO, isi / "pitwall/pitcall_pro")
    print("Dengan modul Pro" if (isi / "pitwall/pitcall_pro").is_dir() else "Versi gratis saja")
    salin(web, isi / "pitwall/web/dist", buang=lambda x: bool(WEB_LEWATI.match(x)))
    for f in suara_en.iterdir():
        if f.suffix in (".onnx", ".json"):
            salin(f, isi / "pitwall/suara" / f.name)
    with zipfile.ZipFile(py / "python.zip") as z:
        z.extractall(python)
    salin(utama, python / "site-packages", buang=lambda x: x == "bin" or x.endswith("cudnn64_9.dll") or x.startswith(("pygame/docs", "pygame/examples", "pygame/tests", *ALAT_ONNX)) or re.search(r"^numpy/.*/tests$|\.lib$|portaudio-binaries/.*(asio|32bit|arm64|\.dylib)", x) is not None)
    salin(SINI / "pengganti" / "av", python / "site-packages" / "av")
    salin(piper, isi / "pitwall/piper/lib", buang=lambda x: x == "bin" or x.startswith(("piper/train", *ALAT_ONNX)))
    (python / f"python{VERSI_PY}._pth").write_text(f"python{VERSI_PY}.zip\n.\nsite-packages\n..\\isi\\backend\n..\\isi\\pitwall\n", encoding="utf-8", newline="\n")
    lisensi([utama, piper])
    salin(python / "LICENSE.txt", JADI / "lisensi" / "Python.txt")
    # dikompilasi di sini supaya folder pemasangan tidak pernah ditulisi; alamat perakit tidak ikut tertulis
    subprocess.run([str(python / "python.exe"), "-m", "compileall", "-q", "-j", "0", "-s", str(JADI), "--invalidation-mode", "unchecked-hash", str(python / "site-packages"), str(isi)], check=False, env={**os.environ, "PYTHONUTF8": "1"}, stdout=subprocess.DEVNULL)
    if x := bocor(JADI):
        raise SystemExit("Alamat komputer ini ikut tertulis di: " + ", ".join(x[:12]))
    if x := terlalu_panjang():
        raise SystemExit("Jalur terlalu panjang untuk Windows: " + ", ".join(x[:12]))
    b = [f.stat().st_size for f in JADI.rglob("*") if f.is_file()]
    print(f"Isi installer: {len(b)} berkas, {sum(b) / 1e6:.0f} MB di {JADI.relative_to(REPO)}")


if __name__ == "__main__":
    main()
