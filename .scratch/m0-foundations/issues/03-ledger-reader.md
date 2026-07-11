# 03 — Ledger reader (union, header-by-name, Total-row drop, checksum)

Status: resolved
Milestone: M0

Read each workbook from bytes (spec §4 Stage 0.2–0.3, §3.2):

- `Sheet1`; row 1 title; row 2 header; data from row 3, resolved **by header
  name tolerating `None`** at I/O/P.
- Folder ledger = **union** of its workbooks; rows tagged
  `(workbook, physical row index)` — never content tuples.
- Drop the Total row only on the compound condition
  `Expense Account == 'Total'` **and** `Invoice #` empty.
- Typed fields: Amount → `Decimal`, Invoice Date → `date`, Invoice # → `str`;
  strip trailing whitespace for matching, preserve raw for write-back.
- Checksum to the cent: `Σ(Decimal(amounts)).quantize(0.01) ==
  Decimal(str(cached_total)).quantize(0.01)`; assert the Total cell is a live
  `=SUM` in the non-`data_only` handle (two handles per workbook).

Definition of done: T2 (union, disjoint rows), T3 (headers, compound Total
condition), T4 (132/132 to the cent; exact-Decimal fails on exactly 22 primary
workbooks).

## Comments
