<#
.SYNOPSIS
  Menyalakan PitCall dengan satu perintah. Ctrl+C mematikan semua yang dinyalakan skrip ini.
.EXAMPLE
  .\pitwall\mulai.ps1                     # live: aplikasi telemetri + pit wall
  .\pitwall\mulai.ps1 -Mode simulasi      # balapan fiktif, tanpa game
  .\pitwall\mulai.ps1 -Mode replay        # replay contoh
  .\pitwall\mulai.ps1 -Jaringan           # bisa dilihat dari HP di Wi-Fi yang sama
#>
param(
    [ValidateSet("live", "simulasi", "replay")]
    [string]$Mode = "live",
    [string]$Replay = "contoh",             # nama berkas di server/data/replay, atau "contoh"
    [switch]$Jaringan,
    [switch]$TanpaBrowser,
    [switch]$TanpaSuara,                    # ucapan rapat tidak dikirim ke antrean suara
    [int]$Port = 8100,
    [string]$Hulu = "127.0.0.1:8000",       # alamat aplikasi telemetri
    [string]$Peluncur = ""                  # skrip Python pengganti "-m app.main" (dipakai saat menguji)
)
$ErrorActionPreference = 'Stop'
$Pitwall = $PSScriptRoot
$Repo = Split-Path -Parent $Pitwall
$Web = Join-Path $Pitwall "web"
$Server = Join-Path $Pitwall "server"
$Milikku = @()                              # hanya proses di daftar ini yang boleh dimatikan
$EnvLama = @{}

function Test-Siap([string]$Url) {
    try { return (Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 1).StatusCode -lt 400 } catch { return $false }
}
function Wait-Siap([string]$Url, $Proses, [int]$Detik) {
    for ($i = 0; $i -lt $Detik * 4; $i++) {
        if ($Proses -and $Proses.HasExited) { return $false }
        if (Test-Siap $Url) { return $true }
        Start-Sleep -Milliseconds 250
    }
    return $false
}
function Set-Lingkungan([string]$Nama, [string]$Nilai) {
    if (-not $EnvLama.ContainsKey($Nama)) { $EnvLama[$Nama] = [Environment]::GetEnvironmentVariable($Nama) }
    [Environment]::SetEnvironmentVariable($Nama, $Nilai)
}
function Start-Milikku([string]$Exe, [string[]]$Arg, [string]$Folder) {
    $p = Start-Process -FilePath $Exe -ArgumentList $Arg -WorkingDirectory $Folder -NoNewWindow -PassThru
    $null = $p.Handle                       # supaya ExitCode terbaca setelah proses selesai
    return $p
}

try {
    # ---- persiapan sekali saja ----
    $Py = Join-Path $Server ".venv\Scripts\python.exe"
    if (-not (Test-Path $Py)) {
        Write-Host "Menyiapkan lingkungan Python pit wall (sekali saja)..." -ForegroundColor Cyan
        $Dasar = Join-Path $Repo ".venv\Scripts\python.exe"
        if (-not (Test-Path $Dasar)) { $Dasar = "python" }
        & $Dasar -m venv (Join-Path $Server ".venv")
        & $Py -m pip install -q -r (Join-Path $Server "requirements.txt")
        if ($LASTEXITCODE -ne 0) { throw "Pemasangan paket Python gagal." }
    }
    $Hasil = Join-Path $Web "dist\index.html"
    $Sumber = Get-ChildItem (Join-Path $Web "src"), (Join-Path $Web "public"), (Join-Path $Web "index.html"), (Join-Path $Repo "frontend\src") -Recurse -File | Measure-Object LastWriteTime -Maximum
    if (-not (Test-Path $Hasil) -or (Get-Item $Hasil).LastWriteTime -lt $Sumber.Maximum) {
        Write-Host "Membangun halaman web..." -ForegroundColor Cyan
        Push-Location $Web
        try {
            if (-not (Test-Path "node_modules")) { & npm.cmd ci --no-audit --no-fund }
            & npm.cmd run build --silent
            if ($LASTEXITCODE -ne 0) { throw "Build web gagal." }
        } finally { Pop-Location }
    }

    # ---- aplikasi telemetri lama, tanpa frontend lamanya ----
    $Suara = -not $TanpaSuara
    if ($Mode -eq "live") {
        if (Test-Siap "http://$Hulu/api/health") {
            Write-Host "Aplikasi telemetri sudah menyala di $Hulu; dipakai apa adanya." -ForegroundColor Yellow
        } else {
            Set-Lingkungan "PITWALL_UCAP" "1"   # bahasa kru, jawaban lokal, dan push-to-talk PitCall; ucapan rapat diatur di server
            $PyLama = Join-Path $Repo ".venv\Scripts\python.exe"
            if (-not (Test-Path $PyLama)) { $PyLama = "python" }
            Set-Lingkungan "PYTHONPATH" (Join-Path $Repo "backend")   # tetap ketemu setelah folder proyek diganti nama
            $Arg = if ($Peluncur) { @("`"$((Resolve-Path $Peluncur).Path)`"") } else { @("-m", "app.main") }
            $Lama = Start-Milikku $PyLama $Arg $Repo
            $Milikku += $Lama
            Set-Lingkungan "PYTHONPATH" $EnvLama["PYTHONPATH"]
            # pit wall tetap jalan walau aplikasi lama lambat siap; server menyambung sendiri
            if (-not (Wait-Siap "http://$Hulu/api/health" $Lama 40)) { Write-Warning "Aplikasi telemetri belum menjawab; pit wall menunggu dan menyambung sendiri." }
        }
    } else {
        # tanpa balapan sungguhan kuota Gemini tidak disentuh
        Set-Lingkungan "PITWALL_GEMINI" "mati"
        $Suara = $false
    }
    Set-Lingkungan "PITWALL_UCAP" $(if ($Suara) { "1" } else { "0" })
    Set-Lingkungan "PITWALL_HULU" $Hulu

    # ---- server pit wall, sekaligus penyaji halaman web ----
    $Alamat = "http://127.0.0.1:$Port"
    if (Test-Siap "$Alamat/pitwall/status") { throw "Port $Port sudah dipakai pit wall lain. Tutup dulu, atau pakai -Port." }
    $ArgServer = @("-m", "server", "--port", "$Port", "--mode", $(if ($Mode -eq "simulasi") { "simulasi" } else { "live" }))
    if ($Jaringan) { $ArgServer += "--jaringan" }
    $Pw = Start-Milikku $Py $ArgServer $Pitwall
    $Milikku += $Pw
    if (-not (Wait-Siap "$Alamat/pitwall/status" $Pw 20)) { throw "Server pit wall tidak menyala di port $Port." }

    $Buka = if ($Mode -eq "replay") { "$Alamat/?replay=$Replay" } else { "$Alamat/" }
    Write-Host "`nPitCall ($Mode): $Buka" -ForegroundColor Green
    if ($Jaringan) {
        $Ip = Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq "Up" } | Select-Object -First 1
        if ($Ip) { Write-Host "Dari HP di Wi-Fi yang sama (hanya melihat): http://$($Ip.IPv4Address[0].IPAddress):$Port/" -ForegroundColor Green }
        Write-Host "Bila HP tidak bisa membuka, izinkan Python saat Windows Firewall bertanya (jaringan pribadi saja)."
    }
    Write-Host "Tekan Ctrl+C untuk berhenti.`n"
    if (-not $TanpaBrowser) { try { Start-Process $Buka | Out-Null } catch { Write-Warning "Browser tidak terbuka otomatis: $($_.Exception.Message)" } }

    $LamaMati = $false
    while (-not $Pw.HasExited) {
        if ($Lama -and $Lama.HasExited -and -not $LamaMati) {
            $LamaMati = $true
            Write-Warning "Aplikasi telemetri berhenti (kode $($Lama.ExitCode)). Pit wall tetap menyala."
        }
        Start-Sleep -Milliseconds 400
    }
    Write-Warning "Server pit wall berhenti (kode $($Pw.ExitCode))."
} finally {
    # Ctrl+C juga sampai ke proses anak; beri waktu menutup rekaman sebelum dipaksa
    foreach ($p in $Milikku) { if (-not $p.HasExited) { $null = $p.WaitForExit(15000) } }
    foreach ($p in $Milikku) { if (-not $p.HasExited) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue } }
    foreach ($n in $EnvLama.Keys) { [Environment]::SetEnvironmentVariable($n, $EnvLama[$n]) }
}
