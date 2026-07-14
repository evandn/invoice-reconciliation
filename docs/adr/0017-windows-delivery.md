# 0017 — Windows delivery: uv + git clone, manual Tesseract

Date: 2026-07-14
Status: accepted
Milestone: M6

## Context

Accountants run the app on Windows laptops that already have `uv` installed
(ADR 0011: browser-based, `invoice-recon serve`, no Tauri). We need a way to
(a) get the app onto those laptops and keep it current, and (b) satisfy the one
non-Python runtime dependency — the Tesseract binary that backs the second OCR
engine of §8 (ADR 0004). Internet is available during setup. The clone lives at
`D:\invoice-reconciliation` and **everything, including caches, stays inside it**.
Uploaded batches must survive updates, and — a hard requirement — the scripts
must never touch anything outside the app folder or run a destructive command
that could wipe user data.

## Decision

**Distribution — git clone + `uv sync`.** The laptop holds a git clone of this
repo at `D:\invoice-reconciliation`. `uv sync --locked` builds a reproducible
runtime venv straight from the committed lockfile; `ui/dist` is already
committed, so no Node toolchain is needed. Updates are `git pull --ff-only` +
`uv sync --locked`. No PyInstaller one-file build: it fights the native OCR/PDF
wheels (onnxruntime, opencv, pymupdf) and hides the lockfile guarantees uv gives.

**Dependencies pruned to what ships.** Removed the unused Paddle escalation tier
(paddlepaddle, paddleocr) and the dead date libs (babel, python-dateutil,
dateparser). The delivered venv drops from ~1.5 GB to ~0.5 GB. `requires-python`
stays pinned to 3.13 (the native wheels are proven there).

**Tesseract — installed manually, once, per laptop.** The operator runs the
official UB Mannheim installer and selects **Language data only** (`eng`);
ScrollView, Training Tools, and Shortcuts are unchecked. The installer defaults
to a per-user `%LOCALAPPDATA%\Programs\Tesseract-OCR` dir and does **not** add
it to PATH. Rather than ask users to edit PATH, `ocr.py` resolves the binary
from `INVOICE_RECON_TESSERACT`, then the standard Windows install locations
(per-user `%LOCALAPPDATA%\Programs\...` and all-users `%PROGRAMFILES%\...`),
then PATH. No vendoring script — a manual install is cleaner and keeps the repo
minimal. (An earlier revision auto-downloaded/silent-installed it; dropped.)

**Graceful degradation.** If Tesseract is absent, `TesseractReader` returns no
tokens instead of crashing: RapidOCR still verifies scans, and §8 corroboration
falls back to single-source confidence (more human checks).

**Two operator scripts** (`scripts/*.ps1`, double-click `.bat` wrappers):

- `start` — first run installs Python + deps; every run detects Tesseract,
  enforces a **single instance**, serves, and opens the browser. It launches the
  venv's own `invoice-recon.exe` directly (not via `uv run`), so it holds a
  handle to the *exact* server process; on exit it stops **only that process, by
  handle** (`.Kill()`) — never a PID, never a process tree, so no other process
  can be affected. The server also shares the script's console, so Ctrl+C /
  closing the window ends it. A server left over from a previous run is found by
  **inspecting what is actually listening on the port**, and stopped only if its
  command line proves it is this app's server running from this folder.
- `update` — `git pull --ff-only` (never rewrites history, aborts on conflict) +
  `uv sync --locked`, then clears derived data. See the safety rails below.

**Destructive-operation safety rails (hard requirement).** The only recursive
delete in any script is `update`'s derived-data clear, and it is fenced:
resolves `outputs\` and refuses unless its parent is exactly the repo root
(never a drive root, never the repo itself, never outside the folder);
whitelists `data` (uploads) rather than blacklisting known caches; and skips
reparse points so a delete can never follow a junction/symlink out of the app
folder. `start` deletes no files at all; its only process actions are a
handle-based `.Kill()` of the exact process it spawned and a
command-line-verified `Stop-Process` of a prior instance of *this* app on the
port. No `git clean`, no `taskkill /T`, no `Remove-Item` on user paths, anywhere.

## Alternatives considered

- **PyInstaller / one-file exe** — brittle with the native wheels; loses uv's
  locked reproducibility. Rejected.
- **Bundled/vendored Tesseract fetched on first run** — a silent installer plus
  Authenticode/hash verification. Workable, but the manual one-time install is
  simpler for the operator and keeps the repo free of a download script and a
  vendored binary tree. Rejected in favor of manual install + auto-detection.
- **Add Tesseract to PATH** — global, per-machine, easy to get wrong. Replaced
  by probing the known install locations from `ocr.py`.
- **Drop Tesseract entirely** — weakens scan verification (loses the independent
  second reader). Kept, but made optional via degradation.
- **PID file for single-instance** — goes stale and PIDs recycle. Replaced by
  live discovery of the port's listener, gated on its command line referencing
  this app folder, so an unrelated program squatting on 8177 is never touched.

## Consequences

- First run needs internet (Python + wheels) and a few minutes. Tesseract is a
  separate one-time manual step per laptop.
- `.bat` wrappers launch PowerShell with `-ExecutionPolicy Bypass`; locked-down
  GPO/AppLocker environments may still block it (documented troubleshooting).
- The venv and the manually-installed Tesseract are per-machine; updates never
  touch them beyond `uv sync` reconciling the venv to the lockfile.
