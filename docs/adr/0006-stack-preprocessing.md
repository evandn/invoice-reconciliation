# ADR 0006 — Stack: scan preprocessing (gate D6)

Date: 2026-07-11
Status: accepted
Milestone: M2

## Decision

**opencv-python** (Apache-2.0) for conditional deskew/denoise/binarize.

## Context

Corpus scans OCR at ≥0.998 untouched, so preprocessing runs **only** when OCR
confidence is low (spec §4 Stage 1: "deskew/denoise conditionally"). This is a
low-stakes gate by design.

## Alternatives considered

Pillow-only (no real deskew), scikit-image, none-for-now.

## License note

Apache-2.0. No constraints.

## Chosen by

User at the M2 gate (accepted the recommended default).
