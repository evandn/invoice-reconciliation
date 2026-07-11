# 03 — Headless end-to-end pipeline (T26, T28)

Status: resolved
Milestone: M5

`run_headless`: preflight → verify every paired group (digital native path,
scan/garbled OCR path) → persist artifacts keyed (batch, entity, sha) →
per-batch report (CSV + JSON) → audit log. Resumable: existing artifacts are
not re-verified (§5.3). T26 blindness: corrupting a ledger amount leaves
extraction bit-identical and yields a verified mismatch with the true printed
value. T28: full 26-batch run with network disabled writes only the outputs
directory (+ the designated cache).

## Comments
