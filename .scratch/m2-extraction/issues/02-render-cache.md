# 02 — Page render cache

Status: resolved
Milestone: M2

Render every page once at a fixed DPI via PyMuPDF (ADR 0003); cache keyed by
`(pdf_sha256, page, dpi)` so OCR, the review viewer, and any vision fallback
share renders (spec §4 Stage 1, §5.3 resumability).

## Comments
