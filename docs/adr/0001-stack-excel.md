# ADR 0001 — Stack: Excel read/write (gate D1)

Date: 2026-07-11
Status: accepted
Milestone: M0

## Decision

**openpyxl** (MIT) for all `.xlsx` reading and writing.

## Context

M0 must read 132 ledger workbooks from zip bytes in memory (`read_only=True,
data_only=True`), resolve headers by name tolerating `None` at columns I/O/P, and
checksum each workbook against its cached `=SUM` total. M5 must write corrected
copies in place, preserving formatting, formulas, and the unlabeled columns — the
mandatory two-handle pattern of spec §9.

## Alternatives considered

- **python-calamine + openpyxl** (MIT): faster Rust reader for bulk ingest,
  write with openpyxl. Rejected for now — corpus is small (≤142 rows/workbook);
  one library keeps read and write semantics identical.
- **pandas + openpyxl** (BSD-3): comparison ergonomics only; spec forbids it for
  header parsing (`None` headers). Not needed.
- **xlsxwriter** (BSD-2): write-only, cannot preserve — unusable for in-place
  correction.
- **xlwings** (BSD-3): requires a real Excel install; not headless.

## License note

MIT — permissive, no distribution constraints.

## Chosen by

User at the M0 gate (accepted the recommended default).
