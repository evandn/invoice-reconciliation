# ADR 0005 — Stack: layout & table structure (gate D5)

Date: 2026-07-11
Status: accepted
Milestone: M2 (consumed by M3's amount ladder step 2)

## Decision

**PaddleOCR PP-StructureV3** (Apache-2.0) for layout and table-cell structure
with row/column intact — it drives the summand/rate distinction and HGR's
property + amount line items.

## Install note (deferred to first use)

PP-StructureV3 pulls the PaddlePaddle runtime — a heavyweight dependency that
M2's definition of done (T11, routing) does not exercise. It is installed at
the start of M3 where table structure is first consumed. If PaddlePaddle lacks
a Python 3.14 wheel at that point, this gate returns to the user with the
measured alternatives (Docling, geometry heuristics over Reader A tokens).

## Alternatives considered

- **Docling** (MIT): clean hierarchical model, less proven on invoice tables.
- **unstructured** (Apache-2.0): semantic labels, weaker cell fidelity.
- **Geometry heuristics only:** zero dependency, revisit if tests fail.

## License note

Apache-2.0 code. PP-Structure model weights are Apache-licensed (verify at
install time; several *other* layout-model weights are non-commercial — §7 D5).

## Chosen by

User at the M2 gate (accepted the recommended default).
