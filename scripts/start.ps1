<#
.SYNOPSIS
    Start the Invoice Reconciliation app and open it in the browser.

.DESCRIPTION
    First run: installs Python 3.13 (via uv) and the app's runtime dependencies.
    Every run: starts the local server and opens http://127.0.0.1:8177.

    Only one server runs at a time, and the server started here stops when this
    window closes or you press Ctrl+C.

    SAFETY: teardown kills ONLY the exact server process this script launched
    (by process handle - never a process tree, never by PID). Before starting,
    any existing server is found by looking at what is actually listening on the
    port, and is stopped only if its command line proves it is THIS app's server
    (running from this folder). No other process is ever touched.
#>
[CmdletBinding()]
param([int]$Port = 8177)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

# The repo root is the parent of this script's folder. Everything the app uses
# (venv, outputs, cache) stays inside it (ADR 0017).
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw "uv is not installed or not on PATH. Install it from https://docs.astral.sh/uv/ then re-run."
}

$Out    = Join-Path $RepoRoot 'outputs'
$AppUrl = "http://127.0.0.1:$Port"

# --- one instance only ------------------------------------------------------
# Find whatever is LISTENING on our port right now, and stop it ONLY if its
# command line proves it is this app's server running from this folder. Anything
# else holding the port (some unrelated program) is reported and left untouched.
# Live discovery beats a PID file: nothing to go stale, and no risk of acting on
# a recycled PID.
function Stop-ExistingServer {
    param([int]$Port)
    $listeners = $null
    try {
        $listeners = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction Stop
    } catch {
        return  # cmdlet unavailable, or nothing is listening
    }
    foreach ($procId in ($listeners.OwningProcess | Sort-Object -Unique)) {
        if (-not $procId -or [int]$procId -le 4) { continue }  # 0/4 = system
        $wp = Get-CimInstance Win32_Process -Filter "ProcessId=$procId" -ErrorAction SilentlyContinue
        if (-not $wp) { continue }
        $cmd = "$($wp.CommandLine)"
        if (($cmd -like "*$RepoRoot*") -and ($cmd -like '*serve*')) {
            Write-Host "Stopping existing server (PID $procId) ..."
            Stop-Process -Id ([int]$procId) -Force -ErrorAction SilentlyContinue
        } else {
            Write-Host "Port $Port is held by PID $procId, which is not this app - leaving it alone."
        }
    }
    # Give the OS a moment to release the listening socket before we re-bind.
    for ($i = 0; $i -lt 20; $i++) {
        try {
            if (-not (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction Stop)) { break }
        } catch { break }
        Start-Sleep -Milliseconds 250
    }
}

# --- setup ------------------------------------------------------------------
$env:UV_NO_DEV = '1'  # runtime deps only - no pytest/mypy in the delivered venv
if (-not (Test-Path -LiteralPath (Join-Path $RepoRoot '.venv'))) {
    Write-Host "== First-time setup (downloading Python and packages) =="
    uv python install 3.13
}
# Idempotent and fast when already in sync; guarantees the venv matches the lock.
uv sync --locked

$ServerExe = Join-Path $RepoRoot '.venv\Scripts\invoice-recon.exe'
if (-not (Test-Path -LiteralPath $ServerExe)) {
    throw "Server executable missing: $ServerExe (did 'uv sync' succeed?)."
}

# --- find the manually-installed Tesseract (second OCR engine, section 8) ----------
# Optional: the app runs without it (RapidOCR alone), just with more human
# flags. The installer does not add it to PATH, so probe the default spots.
$tess = $null
foreach ($c in @(
    (Join-Path $env:LOCALAPPDATA 'Programs\Tesseract-OCR\tesseract.exe'),
    (Join-Path $env:ProgramFiles 'Tesseract-OCR\tesseract.exe')
)) {
    if ($c -and (Test-Path -LiteralPath $c)) { $tess = $c; break }
}
if ($tess) {
    $env:INVOICE_RECON_TESSERACT = $tess
    Write-Host "Tesseract: $tess"
} else {
    Write-Host "Tesseract: not found - scans will use RapidOCR only. To enable the"
    Write-Host "           second engine, install it (see docs\windows-delivery.md)."
}

New-Item -ItemType Directory -Path (Join-Path $Out 'data') -Force | Out-Null

Stop-ExistingServer -Port $Port

# --- run --------------------------------------------------------------------
Write-Host "== Starting server at $AppUrl =="
Write-Host "   (leave this window open; close it or press Ctrl+C to stop)"

# Launch the venv's own server executable directly (NOT via 'uv run'), so
# $server is a handle to the exact server process - the one thing we ever kill.
# -NoNewWindow shares this console so Ctrl+C reaches the server and closing the
# window ends it.
$server = Start-Process -FilePath $ServerExe -NoNewWindow -PassThru -ArgumentList @(
    'serve', '--out', $Out, '--port', "$Port"
)

try {
    # Open the browser once the port accepts connections (or the server exits).
    for ($i = 0; $i -lt 120 -and -not $server.HasExited; $i++) {
        Start-Sleep -Milliseconds 500
        try {
            $sock = New-Object Net.Sockets.TcpClient
            $sock.Connect('127.0.0.1', $Port)
            $sock.Close()
            break
        } catch { }
    }
    if (-not $server.HasExited) { Start-Process $AppUrl }
    $server.WaitForExit()
}
finally {
    # Kill ONLY the process we started, addressed by its handle - never a PID,
    # never a tree. Cannot affect any other process. Graceful Ctrl+C usually
    # exits it first (HasExited true), making this a no-op.
    if ($server -and -not $server.HasExited) {
        try { $server.Kill() } catch { }
    }
    Write-Host "Server stopped."
}
