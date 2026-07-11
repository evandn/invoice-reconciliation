# ADR 0002 — Stack: PDF text extraction (gate D2)

Date: 2026-07-11
Status: accepted
Milestone: M0

## Decision

**PyMuPDF** (`pymupdf`) for PDF text extraction (Reader A: exact characters +
per-character/word coordinates on the digital route).

## Context

Stage 2 needs per-char/word bounding boxes from all 1,266 corpus PDFs, read from
bytes in memory. Stage 4 grounds every verified value to token bboxes.

## Alternatives considered

- **pdfplumber** (MIT, the spec's recommended default): per-char/word boxes +
  table detection, permissive. Passed over by the user in favor of PyMuPDF's
  speed and robustness.
- **pypdfium2** (Apache/BSD): fastest *permissive* option, validated on all
  1,266 corpus PDFs. Passed over at the gate.
- **pdfminer.six** (MIT): most granular, slowest.
- **pypdf** (BSD-3): simple text only, no reliable coordinates.

## License note

⚠️ **AGPL-3.0** (or paid commercial license from Artifex). AGPL obligations bind
on **distribution**; this system is local-first, internal-use, zero-egress, so
AGPL is acceptable today. **If the tool is ever distributed outside the
organization, this ADR must be revisited** (pdfplumber/pypdfium2 are the
permissive fallbacks; both were validated viable on this corpus).

## Chosen by

User at the M0 gate (explicitly chose PyMuPDF over the recommended pdfplumber).
