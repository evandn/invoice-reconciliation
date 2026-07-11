# 02 — Training dataset capture (§11)

Status: resolved
Milestone: M7

Every human decision persists a labeled example: `annotations/{uid}.json`
(per-field value/page/bbox/verified, excel_link, correction {pre, post}),
`targets/{uid}.json` (canonical JSON), page-1 image + OCR tokens copied from
the caches when present, `manifest.jsonl` append-only. Gold = human-verified,
silver = auto. Split by payee code downstream; on-prem always.

## Comments
