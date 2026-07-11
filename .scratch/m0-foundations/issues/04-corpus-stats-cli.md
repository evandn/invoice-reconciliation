# 04 — Corpus stats CLI

Status: resolved
Milestone: M0

CLI that walks `invoices/` in place and reproduces the structural rows of the
spec §3.1 table: batches, entity folders, workbooks, ledger rows, PDFs,
rows/PDFs per batch (min–max), entity set, distinct payee codes / vendor
strings, checksum summary, warnings.

(The §3.1 rows that need PDF content — routes, pages, amount/date domains at
group level — arrive with M1/M2 and extend this CLI.)

Definition of done: output matches §3.1 structural numbers on the 26-zip corpus.

## Comments
