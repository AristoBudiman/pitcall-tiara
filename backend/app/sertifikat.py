"""Pemeriksaan HTTPS memakai daftar sertifikat Windows.

Antivirus seperti Avast membuka lalu membungkus ulang HTTPS dengan sertifikatnya sendiri. Sertifikat itu dipasang di
Windows, tetapi tidak ada di daftar bawaan Python (certifi), sehingga suara Edge TTS ditolak. Memakai daftar Windows
membuat keduanya dikenal: sertifikat antivirus saat ia aktif, dan sertifikat asli saat ia mati. Pemeriksaannya tetap penuh.
"""

from __future__ import annotations

import logging
import ssl

logger = logging.getLogger(__name__)


def pakai_sertifikat_windows() -> bool:
    """Pasang truststore untuk seluruh proses. Harus sebelum edge_tts dan google.genai diimpor. Aman dipanggil berulang."""
    try:
        import truststore

        if not issubclass(ssl.SSLContext, truststore.SSLContext):
            truststore.inject_into_ssl()
    except Exception as exc:  # paket hilang atau Windows menolak: daftar bawaan Python tetap dipakai
        logger.warning("Sertifikat Windows tidak bisa dipakai (%s); memakai daftar bawaan Python.", exc)
        return False
    return True
