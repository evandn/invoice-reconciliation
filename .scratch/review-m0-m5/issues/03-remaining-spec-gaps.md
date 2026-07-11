# 03 — Remaining spec-review gaps (grouped)

Status: needs-triage
Milestone: M6/M7 — from M0–M5 code review

- §4 Stage 5 "Total ≠ Amount Due ⇒ surface both": not implemented (no corpus
  case; the flag rule stays per §12 open question 2).
- §2 `Assignment` contract (slot/value_raw/signals/token_ids) never
  materialized as a structure; assignment is greedy per-field, not joint
  bipartite (§4 Stage 3). Revisit when the M6 evidence panel needs it.
- §5.2 parallelize per PDF: pipeline is serial (full warm corpus ≈ 90 s, so
  within budget; parallelize when OCR-heavy batches need it).
- Stage 1 junk tagging: `junk_markers` recorded but junk tokens not excluded
  from label contexts (no observed poisoning; T11 pins the flag count).
- T18/T20/T21 corpus-facing tests are indirect (unit-level + the exact
  mismatch-set tests); add explicit corpus assertions.
- `ocr.preprocess_low_confidence` (ADR 0006) exists but is never invoked —
  wire behind a low-confidence retry with a distinct OCR-cache key.
- `pipeline.run_headless` is ~100 lines mixing pairing/dedupe/dispatch/
  reporting; split reporting out. `_report_row` / `_report_row_from_raw`
  duplicate the CSV mapping. Batch-date ordering key is sliced in two places
  (a `BatchDate` type wants to be born).

## Comments
