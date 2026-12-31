"""Kontrol Push-to-Talk (PTT): setir setir USB (pygame.joystick), fallback keyboard, & mode mock."""

from __future__ import annotations

import logging
import os
import sys
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from typing import Any

from app.config import PttConfig

logger = logging.getLogger(__name__)


def _enable_sdl_background_joystick() -> None:
    """Aktifkan pembacaan joystick SDL2 di background (saat game F1 25 yang fokus)."""
    os.environ["SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS"] = "1"

DEFAULT_JOYSTICK_FALLBACK_NAMES: tuple[str, ...] = (
    "xbox 360",
    "xinput",
    "wheel",
    "steering",
)

OnPressCallback = Callable[[], None]
OnReleaseCallback = Callable[[float], None]

KEY_TO_VK: dict[str, int] = {
    "tab": 0x09,
    "enter": 0x0D,
    "shift": 0x10,
    "ctrl": 0x11,
    "alt": 0x12,
    "caps_lock": 0x14,
    "esc": 0x1B,
    "space": 0x20,
    "f1": 0x70,
    "f2": 0x71,
    "f3": 0x72,
    "f4": 0x73,
    "f5": 0x74,
    "f6": 0x75,
    "f7": 0x76,
    "f8": 0x77,
    "f9": 0x78,
    "f10": 0x79,
    "f11": 0x7A,
    "f12": 0x7B,
}
for _ch in "abcdefghijklmnopqrstuvwxyz":
    KEY_TO_VK[_ch] = ord(_ch.upper())
for _d in "0123456789":
    KEY_TO_VK[_d] = ord(_d)


def normalize_key_name(key_name: str) -> str:
    return key_name.strip().lower().replace(" ", "_")


def resolve_vk_code(key_name: str) -> int:
    """Konversi nama tombol (mis. 'f8', 'space', 'v') menjadi Windows Virtual-Key code."""
    norm = normalize_key_name(key_name)
    if norm not in KEY_TO_VK:
        raise ValueError(f"Tombol keyboard PTT tidak dikenal: {key_name!r}")
    return KEY_TO_VK[norm]


class BasePttController(ABC):
    """Kontrak dasar pengendali Push-to-Talk."""

    mode: str = "base"
    is_mock: bool = False

    def __init__(
        self,
        *,
        on_press: OnPressCallback | None = None,
        on_release: OnReleaseCallback | None = None,
    ) -> None:
        self._on_press = on_press
        self._on_release = on_release
        self._pressed = False
        self._press_started_at: float | None = None
        self._lock = threading.Lock()

    @property
    def is_pressed(self) -> bool:
        with self._lock:
            return self._pressed

    def set_callbacks(
        self,
        *,
        on_press: OnPressCallback | None = None,
        on_release: OnReleaseCallback | None = None,
    ) -> None:
        with self._lock:
            self._on_press = on_press
            self._on_release = on_release

    def _emit_press(self) -> None:
        cb: OnPressCallback | None = None
        with self._lock:
            if self._pressed:
                return
            self._pressed = True
            self._press_started_at = time.perf_counter()
            cb = self._on_press
        if cb is not None:
            try:
                cb()
            except Exception:
                logger.exception("Exception pada callback on_press PTT; listener tetap aktif.")

    def _emit_release(self) -> float:
        cb: OnReleaseCallback | None = None
        dur = 0.0
        with self._lock:
            if not self._pressed:
                return 0.0
            self._pressed = False
            if self._press_started_at is not None:
                dur = max(0.0, time.perf_counter() - self._press_started_at)
            self._press_started_at = None
            cb = self._on_release
        if cb is not None:
            try:
                cb(dur)
            except Exception:
                logger.exception("Exception pada callback on_release PTT; listener tetap aktif.")
        return dur

    @abstractmethod
    def start(self) -> None:
        """Mulai memantau input PTT."""

    @abstractmethod
    def stop(self) -> None:
        """Hentikan pemantauan input PTT."""


class MockPttController(BasePttController):
    """Kontrol PTT mock untuk pengujian otomatis tanpa setir/keyboard."""

    mode: str = "mock"
    is_mock: bool = True

    def __init__(
        self,
        *,
        on_press: OnPressCallback | None = None,
        on_release: OnReleaseCallback | None = None,
    ) -> None:
        super().__init__(on_press=on_press, on_release=on_release)
        self.started = False

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        if self.is_pressed:
            self._emit_release()
        self.started = False

    def trigger_press(self) -> None:
        self._emit_press()

    def trigger_release(self) -> float:
        return self._emit_release()

    def simulate_hold(self, duration_s: float = 0.05) -> float:
        self.trigger_press()
        if duration_s > 0.0:
            time.sleep(duration_s)
        return self.trigger_release()


class KeyboardPttListener(BasePttController):
    """Pemantau tombol keyboard global Windows (GetAsyncKeyState ~50 Hz)."""

    mode: str = "keyboard"
    is_mock: bool = False

    def __init__(
        self,
        key_name: str = "f8",
        *,
        poll_hz: float = 50.0,
        on_press: OnPressCallback | None = None,
        on_release: OnReleaseCallback | None = None,
    ) -> None:
        super().__init__(on_press=on_press, on_release=on_release)
        self.key_name = normalize_key_name(key_name)
        self.vk_code = resolve_vk_code(self.key_name)
        self.poll_interval_s = 1.0 / max(10.0, float(poll_hz))
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def _poll_key_down(self) -> bool:
        if sys.platform != "win32":
            return False
        import ctypes

        state = ctypes.windll.user32.GetAsyncKeyState(self.vk_code)
        return bool(state & 0x8000)

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._loop,
            name=f"ptt-keyboard-{self.key_name}",
            daemon=True,
        )
        self._thread.start()
        logger.info("PTT keyboard aktif pada tombol '%s' (VK=0x%02X).", self.key_name, self.vk_code)

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None
        if self.is_pressed:
            self._emit_release()

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            down = self._poll_key_down()
            if down and not self.is_pressed:
                self._emit_press()
            elif not down and self.is_pressed:
                self._emit_release()
            self._stop_event.wait(self.poll_interval_s)


class JoystickPttListener(BasePttController):
    """Pemantau tombol setir/gamepad (mis. setir USB) melalui pygame.joystick."""

    mode: str = "joystick"
    is_mock: bool = False

    def __init__(
        self,
        *,
        name_contains: str = "Fantech",
        fallback_names: Sequence[str] | None = None,
        button_index: int = 0,
        poll_hz: float = 50.0,
        device_name: str = "",
        detected_joysticks: Sequence[str] | None = None,
        pygame_module: Any | None = None,
        on_press: OnPressCallback | None = None,
        on_release: OnReleaseCallback | None = None,
    ) -> None:
        super().__init__(on_press=on_press, on_release=on_release)
        self.name_contains = name_contains.strip()
        self.fallback_names: tuple[str, ...] = tuple(
            n.strip() for n in (fallback_names if fallback_names is not None else DEFAULT_JOYSTICK_FALLBACK_NAMES)
            if n and n.strip()
        )
        self.button_index = max(0, int(button_index))
        self.poll_interval_s = 1.0 / max(10.0, float(poll_hz))
        self._stop_event = threading.Event()
        self._ready_event = threading.Event()
        self._init_error: BaseException | None = None
        self._thread: threading.Thread | None = None
        self._pygame_module: Any | None = pygame_module
        self._init_thread_id: int | None = None
        self._pump_thread_id: int | None = None
        self.device_name: str = device_name
        self.detected_joysticks: list[str] = list(detected_joysticks or ())

    @staticmethod
    def _find_joystick(
        pygame_mod: Any,
        name_contains: str,
        fallback_names: Sequence[str] | None = None,
    ) -> Any | None:
        count = pygame_mod.joystick.get_count()
        if count <= 0:
            return None
        needle = name_contains.strip().lower()
        joysticks = [pygame_mod.joystick.Joystick(i) for i in range(count)]
        for js in joysticks:
            js.init()

        if needle:
            for js in joysticks:
                if needle in js.get_name().lower():
                    return js

        aliases = (
            fallback_names
            if fallback_names is not None
            else DEFAULT_JOYSTICK_FALLBACK_NAMES
        )
        for alias in aliases:
            a = alias.strip().lower()
            if not a:
                continue
            for js in joysticks:
                if a in js.get_name().lower():
                    return js

        if count == 1:
            return joysticks[0]
        return None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        _enable_sdl_background_joystick()
        self._stop_event.clear()
        self._ready_event.clear()
        self._init_error = None
        self._init_thread_id = None
        self._pump_thread_id = None
        self._thread = threading.Thread(
            target=self._loop,
            name="ptt-joystick",
            daemon=True,
        )
        self._thread.start()
        ready = self._ready_event.wait(timeout=5.0)
        if self._init_error is not None:
            err = self._init_error
            self._thread.join(timeout=1.5)
            self._thread = None
            raise err
        if not ready:
            self.stop()
            raise RuntimeError("Timeout inisialisasi joystick PTT.")
        logger.info(
            "PTT joystick aktif pada '%s' tombol #%d (background events=1).",
            self.device_name,
            self.button_index,
        )

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.5)
        self._thread = None
        if self.is_pressed:
            self._emit_release()

    def _loop(self) -> None:
        pygame_mod: Any | None = None
        initialized_pygame = False
        try:
            _enable_sdl_background_joystick()
            if self._pygame_module is not None:
                pygame_mod = self._pygame_module
            else:
                import pygame as pygame_mod  # type: ignore[import-not-found]

            pygame_mod.init()
            initialized_pygame = True
            pygame_mod.joystick.init()
            self._init_thread_id = threading.get_ident()

            count = int(pygame_mod.joystick.get_count())
            detected: list[str] = []
            for idx in range(count):
                j_probe = pygame_mod.joystick.Joystick(idx)
                j_probe.init()
                detected.append(str(j_probe.get_name()))
            self.detected_joysticks = detected

            js = self._find_joystick(pygame_mod, self.name_contains, self.fallback_names)
            if js is None:
                raise RuntimeError(
                    f"Joystick yang cocok dengan '{self.name_contains}' tidak ditemukan "
                    f"(terdeteksi {count} perangkat)."
                )
            if self.button_index >= js.get_numbuttons():
                raise RuntimeError(
                    f"Indeks tombol {self.button_index} di luar jangkauan "
                    f"(jumlah tombol {js.get_name()}: {js.get_numbuttons()})."
                )
            self.device_name = str(js.get_name())
        except BaseException as exc:
            self._init_error = exc
            self._ready_event.set()
            if initialized_pygame and pygame_mod is not None:
                try:
                    pygame_mod.quit()
                except Exception:
                    pass
            return

        self._ready_event.set()
        try:
            while not self._stop_event.is_set():
                try:
                    self._pump_thread_id = threading.get_ident()
                    pygame_mod.event.pump()
                    if hasattr(pygame_mod.event, "clear"):
                        pygame_mod.event.clear()
                    down = bool(js.get_button(self.button_index))
                except Exception:
                    logger.exception("Error membaca tombol joystick PTT")
                    break
                if down and not self.is_pressed:
                    self._emit_press()
                elif not down and self.is_pressed:
                    self._emit_release()
                self._stop_event.wait(self.poll_interval_s)
        finally:
            if self.is_pressed:
                self._emit_release()
            if initialized_pygame and pygame_mod is not None:
                try:
                    pygame_mod.quit()
                except Exception:
                    pass


def list_detected_joysticks(pygame_mod: Any | None = None) -> list[str]:
    """Kembalikan daftar nama perangkat joystick/setir yang terdeteksi via pygame."""
    managed_init = False
    try:
        if pygame_mod is None:
            _enable_sdl_background_joystick()
            import pygame as pygame_mod  # type: ignore[import-not-found]

            if not pygame_mod.get_init():
                pygame_mod.init()
                managed_init = True
            if not pygame_mod.joystick.get_init():
                pygame_mod.joystick.init()
        count = int(pygame_mod.joystick.get_count())
        names: list[str] = []
        for i in range(count):
            js = pygame_mod.joystick.Joystick(i)
            js.init()
            names.append(str(js.get_name()))
        return names
    except Exception:
        return []
    finally:
        if managed_init and pygame_mod is not None:
            try:
                pygame_mod.quit()
            except Exception:
                pass


def create_ptt_controller(
    config: PttConfig,
    *,
    mock: bool | None = None,
    on_press: OnPressCallback | None = None,
    on_release: OnReleaseCallback | None = None,
) -> BasePttController:
    """Buat pengendali PTT sesuai config, dengan fallback otomatis ke keyboard/mock."""
    device = config.device.strip().lower()
    if mock is True or device == "mock":
        return MockPttController(on_press=on_press, on_release=on_release)

    if device == "joystick":
        try:
            _enable_sdl_background_joystick()
            import pygame  # type: ignore[import-not-found]

            matched_name: str | None = None
            detected_names: list[str] = []
            pygame.init()
            try:
                pygame.joystick.init()
                count = int(pygame.joystick.get_count())
                for idx in range(count):
                    j_probe = pygame.joystick.Joystick(idx)
                    j_probe.init()
                    detected_names.append(str(j_probe.get_name()))
                js = JoystickPttListener._find_joystick(
                    pygame,
                    config.joystick_name_contains,
                    config.joystick_fallback_names,
                )
                if js is not None:
                    matched_name = str(js.get_name())
            finally:
                # Tutup pygame dari main thread agar JoystickPttListener.start() menginisialisasi
                # SDL & event pump secara bersih di dalam thread latar yang sama.
                pygame.quit()

            if matched_name is not None:
                return JoystickPttListener(
                    name_contains=config.joystick_name_contains,
                    fallback_names=config.joystick_fallback_names,
                    button_index=config.joystick_button,
                    device_name=matched_name,
                    detected_joysticks=detected_names,
                    on_press=on_press,
                    on_release=on_release,
                )
            logger.warning(
                "Setir/joystick '%s' tidak terdeteksi; fallback PTT ke tombol keyboard '%s'.",
                config.joystick_name_contains,
                config.keyboard_key,
            )
        except ImportError:
            logger.warning(
                "Paket pygame belum terpasang; fallback PTT ke tombol keyboard '%s'.",
                config.keyboard_key,
            )
        except Exception as exc:
            logger.warning(
                "Inisialisasi joystick PTT gagal (%s); fallback ke tombol keyboard '%s'.",
                exc,
                config.keyboard_key,
            )

    try:
        resolve_vk_code(config.keyboard_key)
    except ValueError:
        logger.warning("Tombol keyboard '%s' tidak valid; fallback ke 'f8'.", config.keyboard_key)
        return KeyboardPttListener("f8", on_press=on_press, on_release=on_release)

    return KeyboardPttListener(
        config.keyboard_key,
        on_press=on_press,
        on_release=on_release,
    )


__all__ = [
    "DEFAULT_JOYSTICK_FALLBACK_NAMES",
    "KEY_TO_VK",
    "BasePttController",
    "JoystickPttListener",
    "KeyboardPttListener",
    "MockPttController",
    "create_ptt_controller",
    "list_detected_joysticks",
    "normalize_key_name",
    "resolve_vk_code",
]
