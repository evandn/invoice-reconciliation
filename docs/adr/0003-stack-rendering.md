# ADR 0003 — Stack: PDF → image rendering (gate D3)

Date: 2026-07-11
Status: accepted
Milestone: M0

## Decision

**PyMuPDF** (`pymupdf`) for page rendering (fixed-DPI render-once cache shared by
OCR, the review viewer, and any vision fallback).

## Context

Stage 1 renders every page once at a fixed DPI; some 1-page PDFs are ~1 MB of
letterhead graphics, so cost is per-page and the cache is shared downstream.
Choosing the same engine as D2 (text) means one PDF library end-to-end: a single
`Document` handle serves text, coordinates, and rendering.

## Alternatives considered

- **pypdfium2** (Apache/BSD, the spec's recommended default): fast and
  permissive. Passed over to keep one engine for text + render.
- **pdf2image + poppler** (MIT wrapper, GPL poppler): license-encumbered if
  distributing.
- **Ghostscript** (AGPL/paid): heavyweight.

## License note

⚠️ **AGPL-3.0** — same terms and same distribution caveat as ADR 0002. One
license to track for both PDF concerns.

## Chosen by

User at the M0 gate (explicitly chose PyMuPDF over the recommended pypdfium2).
