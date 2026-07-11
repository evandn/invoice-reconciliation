# 02 — React + PDF.js frontend (ADR 0010)

Status: resolved
Milestone: M6

Vite + TS under `ui/`, assets vendored (zero egress at runtime). Screens per
§4 Stage 7: blocking pre-flight (composition stats, checksums, orphans,
duplicates); group queue (cards: vendor, invoice #, Σ vs printed incl. "pays
N of M lines", row chips, credit-memo styling — icon + parens, never color
alone); split view (ledger rows left, PDF.js right, 0–1000 bbox overlays,
field click → page jump + highlight, zoom-stable); evidence panel (readers,
confidences, invoice-# tier, ladder step, pairing tier + filename); inline
Keep Excel / Use PDF / Edit, keyboard-driven; scoped bulk approve with
count-and-sum confirm.

## Comments
