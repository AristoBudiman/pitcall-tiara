"""Jalankan satu balapan simulasi secepatnya dan simpan sebagai replay. Pakai: server/.venv/Scripts/python.exe skrip/simulasi_ke_replay.py <keluar.json.gz> [benih]"""
import asyncio
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server.inti import Inti, Klien  # noqa: E402
from server.setelan import Setelan  # noqa: E402
from server.simulasi import Balapan  # noqa: E402


async def main(keluar: Path, benih: int) -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        jam, b, k = [0.0], Balapan(benih), Klien()
        inti = Inti(Setelan(data=Path(tmp), replay=Path(tmp), mode="simulasi"), None, lambda: jam[0])
        inti.klien.add(k)
        while b.fase == "balapan" or b.t_fase < 20:
            for _ in range(2):
                b.langkah(.05)
            jam[0] += .1
            inti.terima(json.loads(json.dumps(b.snapshot())))
            await asyncio.sleep(0)
            if inti.rapat and not inti.rapat.get("disiarkan") and jam[0] > inti.sampai_rapat - 4:
                inti.mulai_radio(inti.rapat["id"])
            while not k.antre.empty():
                k.antre.get_nowait()
        for t in list(inti._tugas):
            t.cancel()
        inti.perekam.isi["judul"] = "Balapan simulasi, Teluk Kencana"
        ada = [e[1]["jenis"] for e in inti.perekam.isi["kejadian"]]
        f = inti.perekam.simpan(keluar.parent, nama=keluar.name.removesuffix(".json.gz"))
        print(f, f.stat().st_size / 1e6, ada)

asyncio.run(main(Path(sys.argv[1]).resolve(), int(sys.argv[2]) if len(sys.argv) > 2 else 7))
