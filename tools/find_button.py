"""Tool CLI untuk menemukan nomor tombol Push-to-Talk pada setir (mis. setir USB)."""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Sequence


def format_ptt_snippet(device_name: str, button_index: int) -> str:
    """Hasilkan potongan konfigurasi [ptt] untuk disalin ke config.toml."""
    filter_hint = "Fantech" if "fantech" in device_name.lower() else device_name.split()[0]
    return (
        "[ptt]\n"
        'device = "joystick"\n'
        f'joystick_name_contains = "{filter_hint}"\n'
        f"joystick_button = {button_index}"
    )


def run_mock_find_button(filter_name: str = "Fantech") -> int:
    """Simulasi deteksi tombol setir tanpa perangkat fisik (untuk pengujian otomatis)."""
    sample_device = f"{filter_name} R2 Racing Wheel (Mock)"
    print(f"Perangkat terdeteksi (MOCK): [0] {sample_device} (16 tombol)")
    print("Tekan tombol di setir... -> Terdeteksi tombol #0 pada perangkat [0]")
    print("\nSalin ke config.toml:")
    print(format_ptt_snippet(sample_device, 0))
    return 0


def run_find_button(
    *,
    name_filter: str = "Fantech",
    list_only: bool = False,
    duration_s: float | None = None,
    mock: bool = False,
) -> int:
    if mock:
        return run_mock_find_button(name_filter)

    try:
        import pygame  # type: ignore[import-not-found]
    except ImportError:
        print(
            "Paket 'pygame' belum terpasang. Instal dengan:\n"
            '  pip install -e ".\\backend[voice]"',
            file=sys.stderr,
        )
        return 1

    pygame.init()
    pygame.joystick.init()
    count = pygame.joystick.get_count()
    if count <= 0:
        print("Tidak ada joystick/setir terdeteksi. Pastikan setir USB sudah terhubung via USB.")
        return 1

    joysticks = []
    needle = name_filter.strip().lower()
    print(f"Terdeteksi {count} perangkat joystick/setir:")
    for idx in range(count):
        js = pygame.joystick.Joystick(idx)
        js.init()
        name = js.get_name()
        marker = " [COCOK]" if needle and needle in name.lower() else ""
        print(f"  [{idx}] {name} ({js.get_numbuttons()} tombol, {js.get_numhats()} D-pad){marker}")
        joysticks.append(js)

    if list_only:
        return 0

    print("\nTekan tombol pada setir untuk melihat indeks tombolnya (Ctrl+C untuk berhenti)...")
    prev_state: dict[tuple[int, int], bool] = {}
    started = time.perf_counter()
    try:
        while True:
            if duration_s is not None and (time.perf_counter() - started) >= duration_s:
                break
            pygame.event.pump()
            for j_idx, js in enumerate(joysticks):
                for b_idx in range(js.get_numbuttons()):
                    pressed = bool(js.get_button(b_idx))
                    was_pressed = prev_state.get((j_idx, b_idx), False)
                    if pressed and not was_pressed:
                        print(f"\n>>> DITEKAN: perangkat [{j_idx}] '{js.get_name()}' -> joystick_button = {b_idx}")
                        print(format_ptt_snippet(js.get_name(), b_idx))
                    prev_state[(j_idx, b_idx)] = pressed
            time.sleep(0.02)
    except KeyboardInterrupt:
        print("\nSelesai.")
    finally:
        pygame.quit()
    return 0


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Cari nomor tombol Push-to-Talk pada setir setir USB / joystick."
    )
    parser.add_argument(
        "--filter",
        default="Fantech",
        help="Teks pencocokan nama perangkat (default: Fantech)",
    )
    parser.add_argument(
        "--list-only",
        action="store_true",
        help="Tampilkan daftar perangkat lalu keluar",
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
        help="Jalankan dalam mode simulasi tanpa perangkat fisik",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    return run_find_button(
        name_filter=args.filter,
        list_only=args.list_only,
        duration_s=args.duration,
        mock=args.mock,
    )


if __name__ == "__main__":
    raise SystemExit(main())
