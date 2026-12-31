"""Plugin pytest: semua suara diputar sebagai keheningan. Perangkat dan waktunya tetap asli, jadi yang diuji tidak berubah."""
try:
    import sounddevice as sd
except Exception:  # noqa: BLE001  tanpa sounddevice memang tidak ada yang berbunyi
    sd = None

if sd is not None:
    _putar, _aliran = sd.play, sd.OutputStream

    class AliranSenyap(_aliran):
        def write(self, data):
            return super().write(data * 0)

    sd.play = lambda data, *a, **k: _putar(data * 0, *a, **k)
    sd.OutputStream = AliranSenyap
