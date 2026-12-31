"""Tool debug Push-to-Talk (PTT) joystick dengan listener persis seperti aplikasi utama.

Menjalankan JoystickPttListener (thread latar, SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS=1,
inisialisasi & event pump di thread yang sama) dan mencetak 'TEKAN' / 'LEPAS' beserta
nomor tombol — termasuk saat jendela lain (mis. F1 25 / Notepad) sedang fokus.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import load_config
from app.voice.ptt import JoystickPttListener, MockPttController


def _now_label() -> str:
    return datetime.now().strftime("%H:%M:%S.%f")[:-3]


def run_ptt_debug(
    *,
    button_index: int | None = None,
    name_filter: str | None = None,
    duration_s: float | None = None,
    mock: bool = False,
) -> int:
    cfg = load_config()
    target_button = cfg.ptt.joystick_button if button_index is None else int(button_index)
    target_filter = cfg.ptt.joystick_name_contains if name_filter is None else name_filter

    def _on_press() -> None:
        print(f"[{_now_label()}] TEKAN tombol #{target_button}", flush=True)

    def _on_release(dur_s: float) -> None:
        print(f"[{_now_label()}] LEPAS tombol #{target_button} (durasi {dur_s:.2f}s)", flush=True)

    if mock:
        ctrl = MockPttController(on_press=_on_press, on_release=_on_release)
        ctrl.start()
        print(f"PTT debug (MOCK) aktif untuk tombol #{target_button}.", flush=True)
        ctrl.simulate_hold(0.05)
        ctrl.stop()
        return 0

    listener = JoystickPttListener(
        name_contains=target_filter,
        fallback_names=cfg.ptt.joystick_fallback_names,
        button_index=target_button,
        on_press=_on_press,
        on_release=_on_release,
    )
    try:
        listener.start()
    except Exception as exc:
        print(f"Gagal memulai JoystickPttListener: {exc}", file=sys.stderr, flush=True)
        return 1

    print(
        f"PTT joystick debug aktif pada '{listener.device_name}' tombol #{target_button}",
        flush=True,
    )
    print(
        f"SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS={os.environ.get('SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS', '')}",
        flush=True,
    )
    if listener.detected_joysticks:
        print(f"Perangkat terdeteksi: {listener.detected_joysticks}", flush=True)
    print(
        "Coba tekan tombol setir sekarang — lalu klik jendela lain (mis. Notepad / F1 25) "
        "dan tekan lagi. Tekan Ctrl+C untuk berhenti.",
        flush=True,
    )

    started = time.perf_counter()
    try:
        while True:
            if duration_s is not None and (time.perf_counter() - started) >= duration_s:
                break
            time.sleep(0.05)
    except KeyboardInterrupt:
        print("\nDihentikan.", flush=True)
    finally:
        listener.stop()
    return 0


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Uji JoystickPttListener persis seperti aplikasi (mendukung background focus)."
    )
    parser.add_argument(
        "--button",
        type=int,
        default=None,
        help="Nomor tombol joystick (default: ptt.joystick_button dari config.toml)",
    )
    parser.add_argument(
        "--filter",
        default=None,
        help="Filter nama perangkat joystick (default: ptt.joystick_name_contains dari config.toml)",
    )
    parser.add_argument(
        "--duration",
        type=float,
        default=None,
        help="Batas waktu pantau dalam detik (opsional)",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Jalankan simulasi singkat tanpa perangkat fisik",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    return run_ptt_debug(
        button_index=args.button,
        name_filter=args.filter,
        duration_s=args.duration,
        mock=args.mock,
    )


if __name__ == "__main__":
    raise SystemExit(main())
