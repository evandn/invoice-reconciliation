# ADR 0004 — Stack: OCR engines (gate D4)

Date: 2026-07-11
Status: accepted
Milestone: M2

## Decision

**RapidOCR** (Apache-2.0, PP-OCR ONNX) as the primary OCR reader;
**Tesseract** via `pytesseract` (Apache-2.0) as the independent second reader.
The user has Tesseract installed via Homebrew.

## Context

Stage 2 needs two OCR engines with genuinely different architectures so their
errors are uncorrelated (§8 confidence fuses reader agreement): full-page ×2 on
the 58 scans + 2 garbled PDFs, region-scoped second reader on digital PDFs.
Spec-measured on this corpus: RapidOCR scan line items ≥0.998, invoice #s
0.999, the Rubicon wordmark 0.995.

## Alternatives considered

- **RapidOCR + PaddleOCR:** both PP-OCR-family — weaker reader independence.
- **PaddleOCR + Tesseract:** strongest classic engine but a heavier install
  than RapidOCR's ONNX runtime.
- **docTR / EasyOCR / others:** GPU-leaning or slower on CPU.

## License note

Apache-2.0 (both engines and wrappers). No distribution constraints.

## Chosen by

User at the M2 gate (accepted the recommended pairing; Tesseract via brew).
