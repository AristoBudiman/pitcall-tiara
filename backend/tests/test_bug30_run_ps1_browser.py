"""Tes verifikasi Bug 30: run.ps1 valid secara sintaks PowerShell, UTF-8 tanpa BOM,
mengecek kesiapan backend (/api/health), dan otomatis membuka http://localhost:5173 di browser.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_run_ps1_encoding_and_auto_open_browser_logic() -> None:
    ps1 = REPO_ROOT / "run.ps1"
    assert ps1.is_file()
    raw = ps1.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf"), "run.ps1 tidak boleh memakai UTF-8 BOM"
    assert b"\r\n" not in raw, "run.ps1 harus memakai akhir baris LF"

    text = raw.decode("utf-8")
    assert "http://127.0.0.1:8000/api/health" in text
    assert "http://localhost:5173" in text
    assert "Start-Process $DashboardUrl" in text
    assert "[switch]$NoBrowser" in text


def test_run_ps1_powershell_syntax_is_valid() -> None:
    ps1 = REPO_ROOT / "run.ps1"
    cmd = (
        "$errors = $null; "
        f"[void][System.Management.Automation.Language.Parser]::ParseFile('{ps1}', [ref]$null, [ref]$errors); "
        "if ($errors.Count -gt 0) { $errors | ForEach-Object { Write-Error $_.Message }; exit 1 }"
    )
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-Command", cmd],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert proc.returncode == 0, f"Sintaks PowerShell run.ps1 error: {proc.stderr}"
