<#
.SYNOPSIS
    Update the app to the latest version, preserving your uploaded files.

.DESCRIPTION
    Pulls the latest code, re-syncs dependencies to the new lockfile (installing
    new packages and pruning ones no longer used), then clears derived caches and
    verification artifacts so no stale results linger.

    SAFETY: this only ever removes items directly inside <repo>\outputs, and
    never outputs\data (your uploaded batches). It refuses to run if that folder
    is not exactly where expected, and it uses no recursive delete anywhere else.
    Nothing outside the app folder is touched.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

if (-not (Get-Command git -ErrorAction SilentlyContinue)) { throw "git is not installed or not on PATH." }
if (-not (Get-Command uv  -ErrorAction SilentlyContinue)) { throw "uv is not installed or not on PATH." }

Write-Host "== Pulling latest code =="
# --ff-only can only fast-forward: it never rewrites history or discards work,
# and it aborts safely on conflict. It touches tracked files only; outputs\ and
# .venv\ are gitignored and left alone.
$branch = (git rev-parse --abbrev-ref HEAD).Trim()
git pull --ff-only origin $branch

Write-Host "== Syncing dependencies (installs new, prunes unused) =="
$env:UV_NO_DEV = '1'
uv sync --locked

# --- clear derived data, preserving uploads --------------------------------
Write-Host "== Clearing derived data (your uploads in outputs\data are kept) =="
$Out = Join-Path $RepoRoot 'outputs'

if (-not (Test-Path -LiteralPath $Out -PathType Container)) {
    Write-Host "  nothing to clear (no outputs\ folder yet)"
    Write-Host ""
    Write-Host "== Done. Double-click Start.bat to launch. =="
    return
}

# Safety rails before any deletion. Refuse unless outputs\ resolves to a real
# directory whose parent is exactly the repo root - never a drive root, never
# the repo itself, never somewhere outside the app folder.
$repoFull = (Resolve-Path -LiteralPath $RepoRoot).Path.TrimEnd('\')
$outFull  = (Resolve-Path -LiteralPath $Out).Path.TrimEnd('\')
if ($outFull.Length -le 3) {
    throw "Refusing to clear a drive root: '$outFull'."
}
if ($outFull -eq $repoFull -or (Split-Path -Parent $outFull) -ne $repoFull) {
    throw "Refusing to clear '$outFull': it must be directly inside '$repoFull'."
}

# Whitelist 'data' (uploads); remove every other top-level entry. Skip reparse
# points (junctions/symlinks) so a delete can never follow a link out of the
# app folder. Whitelisting stays correct if new derived folders appear later.
Get-ChildItem -LiteralPath $Out -Force |
    Where-Object {
        $_.Name -ne 'data' -and
        -not $_.Attributes.HasFlag([IO.FileAttributes]::ReparsePoint)
    } |
    ForEach-Object {
        Write-Host "  removing $($_.Name)"
        Remove-Item -LiteralPath $_.FullName -Recurse -Force
    }

Write-Host ""
Write-Host "== Done. Double-click Start.bat to launch. =="
