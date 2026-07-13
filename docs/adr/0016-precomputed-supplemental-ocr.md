# 0016 — Precompute supplemental OCR during verification

Date: 2026-07-12
Status: accepted

## Context

The viewer keeps native PDF text selection untouched and overlays selectable
OCR text only where native text is absent or incoherent: scanned pages,
garbled layers, and regions like wordmark logos, images with text, and
handwriting on otherwise-digital pages. Covering *whole* digital pages (not
just the page-1 letterhead band) requires full-page OCR of every digital
page. Three placements were considered: lazily per viewed page (~1–2 s per
first view), letterhead-band only (incomplete coverage), or precomputed
during batch verification.

## Decision

Precompute: `ensure_supplemental_ocr` renders and RapidOCR-reads **every
page of every paired PDF** during the review server's background
verification jobs — the only surface with a viewer; the headless CLI `run`
stays lean (and the T28 full-corpus acceptance test stays minutes, not
hours). Pages with cached tokens skip even the render, so resumed jobs pay
one `stat()` per page. `/api/tokens` then serves line-level tokens
instantly, filtered on coherent pages to lines native text does not already
cover; a never-verified PDF viewed early simply pays its OCR on first view.

## Consequences

- Batch verification takes roughly 2× longer on first contact with a batch
  (one extra full-page OCR pass per digital PDF) and the OCR cache grows to
  cover every page — accepted deliberately for an always-instant viewer.
- Tesseract stays on-demand: only `/api/region-read` (explanation panel)
  invokes the second engine, region-scoped.
- OCR tokens are cached per `(pdf_sha256, page, engine)` — independent of
  batches, so re-uploads and cross-batch duplicates never re-pay the cost.
