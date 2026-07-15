# invoice-reconciliation

Verifies accounts-payable Excel ledgers against their source invoice PDFs and
**visualizes every discrepancy** with grounded, in-document highlights. Fully
local — invoices contain real bank details, so nothing leaves the machine.
Read-only: nothing is written back to Excel (`docs/adr/0014`).

## Quick start

```bash
uv sync                                   # Python backend
(cd ui && npm ci && npm run build)        # review UI (prebuilt dist is committed)

# Serve the review UI (loopback only):
uv run invoice-recon serve invoices --out outputs
# → http://127.0.0.1:8177/
```

Preloading zips is optional: drop `MMDDYYYYPayables.zip` files (or extracted
batch folders) onto the file list to add sources at runtime. Verification
runs in the background with live progress, uploads persist across restarts
and are removable in the app, and every review position is a deep-linkable
URL. Full UI guide: `docs/review-ui.md`.

### No invoices to hand?

`demo/` holds a **fully synthetic** 51-invoice batch — safe to show publicly,
and the only batch that is committed (`invoices/` never is):

```bash
uv run invoice-recon serve demo/08182026Payables.zip --out outputs-demo
```

It reproduces the corpus's awkward shapes (credit memo, subset billing, scans,
wordmark-only vendor, trailing-dot pair, …) and plants two genuine discrepancies
so the review queue has something in it. See `demo/README.md` and
`demo/MANIFEST.md`; regenerate with `scripts/make_demo_batch.py`.

## Layout

- `src/invoice_recon/` — pipeline (ingest → pair → extract → verify → triage),
  FastAPI server, background verification jobs
- `ui/` — React 19 + Tailwind v4 + shadcn/ui (Base UI) + TanStack
  (Router/Query/Table/Virtual) + PDF.js three-panel review app
- `spec.md` — system specification (v4, amended by `docs/adr/0014–0016`)
- `docs/review-ui.md` — what the review app does and how to drive it
- `CONTEXT.md` — the domain glossary
- `tests/` — acceptance suite over the 26-batch corpus in `invoices/`
