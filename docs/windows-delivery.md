# Running Invoice Reconciliation on a Windows laptop

This is the operator/end-user guide for the accountants' laptops. For *why* it
is built this way, see [ADR 0017](adr/0017-windows-delivery.md).

## What you need (once)

- **uv** — already installed on the laptops. Check with `uv --version`.
- **git** — needed for updates. Check with `git --version`.
- **Tesseract** — installed once, manually (see below). Optional but recommended.
- **Internet** — required the first time you start (downloads Python and the
  Python packages) and whenever you update. Not needed day-to-day afterward.

The app is a **git clone of this repository**, expected at **`D:\invoice-reconciliation`**.
Everything the app uses — the Python environment, caches, and your uploads —
stays inside that folder. To set a laptop up the first time:

```
git clone <repo-url> D:\invoice-reconciliation
```

## Install Tesseract (once, manually)

Tesseract is the second of two OCR engines that cross-check scanned invoices.
The app works without it (the primary engine, RapidOCR, still verifies scans —
just with slightly more items flagged for a human look), but installing it is
recommended.

1. Download the official **UB Mannheim** installer:
   <https://github.com/UB-Mannheim/tesseract/wiki>. This is the Windows build the
   upstream Tesseract project itself points to.
2. Run it and accept the defaults, **except** on the *Select components* screen —
   for this app you only need the language data:

   | Component | Set it to | Why |
   | --- | --- | --- |
   | **Language data** | ✅ **Checked** | The English model (`eng`) — the only piece the app requires. |
   | ScrollView | ❌ Unchecked | A Java debugging GUI; not used, needs Java. |
   | Training Tools | ❌ Unchecked | For *building* OCR models; the app only *runs* OCR. |
   | Shortcuts creation | ❌ Unchecked | You launch via `Start.bat`, not a Tesseract shortcut. |
   | Additional script data (download) | ⬜ Unchecked | Extra writing systems; not needed for English. |
   | Additional language data (download) | ⬜ Unchecked | Other languages; not needed for English. |

3. Finish the install. It lands at a per-user location such as
   `C:\Users\<you>\AppData\Local\Programs\Tesseract-OCR\tesseract.exe` and is
   **not** added to PATH — that's fine. **You do not need to change PATH.** The
   app automatically looks in that standard install location (and the
   all-users `C:\Program Files\Tesseract-OCR\` location) and uses it.

To confirm the install is good enough for the app, open a terminal in the
Tesseract folder and run `tesseract --list-langs` — the list must include `eng`.

## Daily use

**Double-click `Start.bat`.**

- The first run takes a few minutes: it installs Python 3.13 and the app's
  packages. Later runs start in seconds.
- A console window opens and stays open — that *is* the server. Leave it open
  while you work; it prints `Tesseract: <path>` (or a note if it wasn't found).
- Your browser opens automatically to <http://127.0.0.1:8177>. If it doesn't,
  open that address yourself.
- To **stop**, close the console window (or press Ctrl+C in it). The server
  stops with it — nothing is left running in the background.
- Only one server runs at a time. If you double-click `Start.bat` again, it
  first stops the previous one, so you never end up with duplicates.

## Updating

**Double-click `Update.bat`.**

It pulls the latest code, updates the packages, and clears out old cached
results so nothing stale lingers. **Your uploaded files are preserved** — only
regenerated data (caches, verification artifacts, reports) is cleared and
rebuilt the next time you open a batch. When it finishes, start the app again
with `Start.bat`.

## Where your files live

Everything sits under `outputs\` inside `D:\invoice-reconciliation`:

| Folder / file        | What it is                          | Cleared on update? |
| -------------------- | ----------------------------------- | ------------------ |
| `outputs\data\`      | **Your uploaded batches**           | **No — preserved** |
| `outputs\cache\`     | Rendered pages + OCR text           | Yes (rebuilt)      |
| `outputs\artifacts\` | Verification results per invoice    | Yes (rebuilt)      |
| `outputs\state\`     | Duplicate-detection state           | Yes (rebuilt)      |
| `outputs\templates\` | Learned vendor layouts              | Yes (rebuilt)      |
| `outputs\report\`    | CSV summaries                       | Yes (rebuilt)      |

`Update.bat` never touches anything outside `outputs\`, and never `outputs\data`.
Nothing is ever written back to your Excel ledgers — the app is read-only and
visualization-only (ADR 0014).

## Troubleshooting

- **"running scripts is disabled on this system"** — the `.bat` files already
  launch PowerShell with `-ExecutionPolicy Bypass`. If a corporate policy
  (AppLocker / Group Policy) still blocks it, ask IT to allow these two scripts,
  or run from an allowed PowerShell:
  `powershell -ExecutionPolicy Bypass -File scripts\start.ps1`.
- **Port 8177 already in use by something else** — start on a different port:
  `powershell -ExecutionPolicy Bypass -File scripts\start.ps1 -Port 8200`.
- **"uv is not installed"** / **"git is not installed"** — install the missing
  tool (uv: <https://docs.astral.sh/uv/>) and re-run.
- **Scans flag more than expected / "Tesseract: not found"** — install Tesseract
  as above, then restart the app. The app finds it automatically afterward.
- **First start is slow / seems stuck** — it's downloading. Give it a few
  minutes on the first run; later starts are fast.
