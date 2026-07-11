# ADR 0005 — Stack: layout & table structure (gate D5)

Date: 2026-07-11
Status: accepted
Milestone: M2 (consumed by M3's amount ladder step 2)

## Decision

**PaddleOCR PP-StructureV3** (Apache-2.0) for layout and table-cell structure
with row/column intact — it drives the summand/rate distinction and HGR's
property + amount line items.

## Revisited at M3 start — hybrid architecture (user-confirmed)

PaddlePaddle ships no CPython 3.14 wheel, so the gate returned to the user.
Decision: **hybrid + Python 3.13 downgrade** —

- **Digital route (primary):** deterministic geometry over Reader A's native
  tokens — line clustering by y, amount ↔ property-token pairing. On digital
  PDFs native coordinates are exact; a vision model only adds noise there.
  All 8 corpus subset-billing cases are text-native, so this is the measured
  main path (and keeps the no-OCR corpus pass in minutes, §5.2).
- **Escalation tier (scans / complex tables):** PP-StructureV3, matching the
  spec's escalation-ladder architecture (§1, §5.1). The project pins Python
  3.13 (paddle has cp313 wheels) to keep this tier installable.

## Alternatives considered

- **Docling** (MIT): clean hierarchical model, less proven on invoice tables.
- **unstructured** (Apache-2.0): semantic labels, weaker cell fidelity.
- **Geometry heuristics only:** zero dependency, revisit if tests fail.

## License note

Apache-2.0 code. PP-Structure model weights are Apache-licensed (verify at
install time; several *other* layout-model weights are non-commercial — §7 D5).

## Chosen by

User at the M2 gate (accepted the recommended default).
