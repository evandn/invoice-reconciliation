# 03 — Reader A (native) + Reader B (OCR ×2)

Status: resolved
Milestone: M2

Reader A: PyMuPDF word tokens with per-word coordinates → §2 `Token`
(bbox 0–1000 ints). Reader B: RapidOCR (primary) + Tesseract (second reader,
ADR 0004) full-page on scan/garbled, region-scoped API for digital. All
readers blind to Excel. OCR pixel boxes transform to the same 0–1000 space
via the render DPI.

## Comments
