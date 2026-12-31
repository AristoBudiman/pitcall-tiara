param(
    [ValidateSet("full", "backend", "receiver", "replay")]
    [string]$Mode = "full",
    [string]$ReplayFile = "",
    [switch]$Synth,
    [switch]$MockVoice,
    [switch]$NoBrowser,
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$PassThruArgs
)

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$VenvPython = Join-Path $RepoRoot ".venv\Scripts\python.exe"

if (Test-Path $VenvPython) {
    $PythonExe = $VenvPython
} else {
    $PythonExe = "python"
}

# Paket yang terpasang di .venv menyimpan alamat penuh; ini membuatnya tetap ketemu setelah folder diganti nama.
$env:PYTHONPATH = Join-Path $RepoRoot "backend"

$FrontendDir = Join-Path $RepoRoot "frontend"
$BackendHealthUrl = "http://127.0.0.1:8000/api/health"
$DashboardUrl = "http://localhost:5173"

function Test-HttpReady {
    param([string]$Url)
    try {
        $resp = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 1 -ErrorAction Stop
        return ($resp.StatusCode -ge 200 -and $resp.StatusCode -lt 400)
    } catch {
        return $false
    }
}

Push-Location $RepoRoot
try {
    if ($Mode -eq "receiver") {
        & $PythonExe -m tools.run_receiver @PassThruArgs
        exit $LASTEXITCODE
    }

    if ($Mode -eq "backend") {
        & $PythonExe -m app.main
        exit $LASTEXITCODE
    }

    if ($Mode -eq "replay") {
        $replayArgs = @("-m", "tools.voice_replay_test")
        if ($ReplayFile) { $replayArgs += @("--file", $ReplayFile) }
        if ($Synth -or -not $ReplayFile) { $replayArgs += "--synth" }
        if ($MockVoice) { $replayArgs += "--mock-voice" }
        if ($PassThruArgs) { $replayArgs += $PassThruArgs }
        & $PythonExe @replayArgs
        exit $LASTEXITCODE
    }

    # Mode default: 'full' — jalankan backend (FastAPI + UDP + Voice) dan frontend Vite bersamaan
    Write-Host "Memulai F1 25 Race Engineer..." -ForegroundColor Cyan
    Write-Host "  Backend API & WS : http://127.0.0.1:8000"
    Write-Host "  Dashboard Web    : $DashboardUrl"
    Write-Host "Tekan Ctrl+C untuk berhenti.`n"

    $backendProc = Start-Process -FilePath $PythonExe -ArgumentList "-m", "app.main" -WorkingDirectory $RepoRoot -NoNewWindow -PassThru
    $frontendProc = $null

    if (Test-Path (Join-Path $FrontendDir "package.json")) {
        $npmCmd = Get-Command npm.cmd -ErrorAction SilentlyContinue
        if (-not $npmCmd) { $npmCmd = Get-Command npm -ErrorAction SilentlyContinue }
        if ($npmCmd) {
            $frontendProc = Start-Process -FilePath $npmCmd.Source -ArgumentList "run", "dev" -WorkingDirectory $FrontendDir -NoNewWindow -PassThru
        } else {
            Write-Warning "npm tidak ditemukan; hanya menjalankan backend."
        }
    }

    $browserOpened = [bool]$NoBrowser -or ($null -eq $frontendProc)
    $backendReadyAt = $null

    try {
        while (-not $backendProc.HasExited) {
            if ($frontendProc -and $frontendProc.HasExited) {
                Write-Warning "Frontend Vite berhenti (exit $($frontendProc.ExitCode))."
                $frontendProc = $null
            }

            if (-not $browserOpened -and $frontendProc) {
                if ($null -eq $backendReadyAt) {
                    if (Test-HttpReady -Url $BackendHealthUrl) {
                        $backendReadyAt = Get-Date
                    }
                }
                if ($null -ne $backendReadyAt) {
                    $waitedS = ((Get-Date) - $backendReadyAt).TotalSeconds
                    if ((Test-HttpReady -Url $DashboardUrl) -or ($waitedS -ge 3.0)) {
                        Write-Host "Backend siap. Membuka dashboard di browser: $DashboardUrl" -ForegroundColor Green
                        try {
                            Start-Process $DashboardUrl | Out-Null
                        } catch {
                            Write-Warning "Gagal membuka browser otomatis: $($_.Exception.Message)"
                        }
                        $browserOpened = $true
                    }
                }
            }

            Start-Sleep -Milliseconds 300
        }
    } finally {
        if ($frontendProc -and -not $frontendProc.HasExited) {
            Stop-Process -Id $frontendProc.Id -Force -ErrorAction SilentlyContinue
        }
        if ($backendProc -and -not $backendProc.HasExited) {
            Stop-Process -Id $backendProc.Id -Force -ErrorAction SilentlyContinue
        }
    }
} finally {
    Pop-Location
}
