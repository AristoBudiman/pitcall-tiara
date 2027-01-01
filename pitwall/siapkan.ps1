<#
.SYNOPSIS
  Menyiapkan PitCall dari kode dengan satu perintah. Aman diulang: yang sudah ada tidak diunduh lagi.
  Jalankan juga setelah folder proyek diganti nama atau dipindah: lingkungan Python diperbaiki, aplikasi desktop dan pintasannya dirakit ulang.
.EXAMPLE
  .\pitwall\siapkan.ps1
  .\pitwall\siapkan.ps1 -BuatUlang       # buang kedua .venv lalu buat lagi dari awal
#>
param(
    [switch]$BuatUlang,
    [switch]$TanpaDesktop,                  # tanpa merakit aplikasi desktop
    [switch]$TanpaPintasan                  # tanpa pintasan di Desktop
)
$ErrorActionPreference = 'Stop'
$Pitwall = $PSScriptRoot
$Repo = Split-Path -Parent $Pitwall
$Bahan = Join-Path $Pitwall "pemasangan"

function Info([string]$Teks) { Write-Host $Teks -ForegroundColor Cyan }
function Jalankan([string]$Gagal, [scriptblock]$Isi) { & $Isi; if ($LASTEXITCODE -ne 0) { throw $Gagal } }
function Cari-Python {
    foreach ($c in @(@("py", "-3.13"), @("py", "-3.12"), @("python"))) {
        if (-not (Get-Command $c[0] -ErrorAction SilentlyContinue)) { continue }
        $sisa = @($c | Select-Object -Skip 1)
        $lama = $ErrorActionPreference; $ErrorActionPreference = 'SilentlyContinue'
        $jalur = & $c[0] @sisa -c "import sys; print(sys.executable if sys.version_info >= (3, 12) else '')" 2>$null
        $ErrorActionPreference = $lama
        if ($LASTEXITCODE -eq 0 -and $jalur) { return "$jalur".Trim() }
    }
    throw "Python 3.12 atau lebih baru tidak ditemukan. Pasang dari https://www.python.org/downloads/ lalu ulangi."
}
# Membuat .venv bila belum ada, atau memperbaikinya bila foldernya pernah dipindah.
function Siapkan-Venv([string]$Folder, [string]$Uji, [string[]]$Paket) {
    $py = Join-Path $Folder "Scripts\python.exe"
    if ($BuatUlang -and (Test-Path $Folder)) { Remove-Item -LiteralPath $Folder -Recurse -Force }
    if (-not (Test-Path $py)) {
        Info "Membuat $Folder"
        $dasar = Cari-Python
        Jalankan "Lingkungan Python tidak bisa dibuat." { & $dasar -m venv $Folder }
    } elseif (-not (Select-String -LiteralPath (Join-Path $Folder "Scripts\activate.bat") -SimpleMatch $Folder -Quiet)) {
        Info "Memperbaiki $Folder setelah pindah folder"
        Jalankan "Lingkungan Python tidak bisa diperbaiki. Ulangi dengan -BuatUlang." { & $py (Join-Path $Bahan "perbaiki_venv.py") $Folder }
    }
    & $py -c "import importlib.util as u, sys; sys.exit(any(u.find_spec(x) is None for x in '$Uji'.split()))"
    if ($LASTEXITCODE -ne 0) {
        Info "Memasang paket Python (sekali saja)"
        Jalankan "Paket Python tidak bisa dipasang. Periksa sambungan internet." { & $py -m pip install -q --disable-pip-version-check @Paket }
    }
    return
}

if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) { throw "Node.js 20 atau lebih baru tidak ditemukan. Pasang dari https://nodejs.org/ lalu ulangi." }

$Venv = Join-Path $Repo ".venv"
Siapkan-Venv $Venv "fastapi pygame faster_whisper winrt av piper pytest" @("--no-deps", "-r", "$Bahan\kebutuhan.txt", "-r", "$Bahan\kebutuhan-piper.txt", "-r", "$Bahan\kebutuhan-kode.txt")
Siapkan-Venv (Join-Path $Pitwall "server\.venv") "fastapi httpx websockets truststore pytest" @("-r", "$Pitwall\server\requirements.txt")
$Py = Join-Path $Venv "Scripts\python.exe"

$Config = Join-Path $Repo "config.toml"
if (-not (Test-Path $Config)) {
    Info "Membuat config.toml"
    Jalankan "config.toml tidak bisa dibuat." { & $Py -c "import shutil, sys; shutil.copyfile(sys.argv[1], sys.argv[2])" "$Bahan\config.awal.toml" $Config }
}
# Suara daring Edge tidak dibawa; dipasang hanya untuk yang sudah memilihnya sendiri di config.toml
if (Select-String -LiteralPath $Config -Pattern '^\s*tts_engine\s*=\s*"edge"' -Quiet) {
    & $Py -c "import importlib.util as u, sys; sys.exit(u.find_spec('edge_tts') is None)"
    if ($LASTEXITCODE -ne 0) { & $Py -m pip install -q --disable-pip-version-check edge-tts==7.3.1; if ($LASTEXITCODE -ne 0) { Write-Warning "edge-tts belum terpasang; suara Windows dan Piper tetap bisa dipakai." } }
}
& $Py "$Bahan\ambil.py" suara-en "$Pitwall\suara"
if ($LASTEXITCODE -ne 0) { Write-Warning "Suara bahasa Inggris belum terpasang. PitCall tetap jalan; ulangi perintah ini saat ada internet." }

$Web = Join-Path $Pitwall "web"
Push-Location $Web
try {
    if (-not (Test-Path "node_modules")) { Info "Memasang paket halaman web"; Jalankan "npm ci gagal." { & npm.cmd ci --no-audit --no-fund --loglevel=error } }
    if (-not (Test-Path "dist\index.html")) { Info "Membangun halaman web"; Jalankan "Halaman web tidak bisa dibangun." { & npm.cmd run build --silent } }
} finally { Pop-Location }

if (-not $TanpaDesktop) {
    Push-Location (Join-Path $Pitwall "desktop")
    try {
        if (-not (Test-Path "node_modules")) { Info "Memasang paket aplikasi desktop"; Jalankan "npm ci gagal." { & npm.cmd ci --no-audit --no-fund --loglevel=error } }
        Info "Merakit aplikasi desktop"
        $arg = if ($TanpaPintasan) { @("--", "--tanpa-pintasan") } else { @() }
        Jalankan "Aplikasi desktop tidak bisa dirakit. Tutup PitCall bila masih terbuka, lalu ulangi." { & npm.cmd run --silent bangun @arg }
    } finally { Pop-Location }
}
Write-Host "`nPitCall siap." -ForegroundColor Green
