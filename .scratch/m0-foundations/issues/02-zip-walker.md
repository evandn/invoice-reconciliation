# 02 — In-memory zip walker

Status: resolved
Milestone: M0

Walk `MMDDYYYYPayables.zip → MMDDYYYYPayables/ → MMDDYYYY{ENTITY}Payable/`
without extracting to disk (spec §4 Stage 0.1, §9):

- Accept multiple zips; read members in memory, one at a time.
- Parse batch date from the zip name; parse entity + date from folder names
  (open entity set — regex, not a whitelist).
- Match `.pdf`/`.PDF` case-insensitively; collect `.xlsx` per folder (a folder
  may hold several — supplements like `(2).xlsx`).
- Warn (never fail) on zip/folder/workbook date-prefix disagreements
  (fixture: `04212026` holds `04262026*.xlsx` — T5).

Definition of done: T1 counts (26 batches, 129 folders, 132 workbooks,
1,266 PDFs, entities {AFI, AGR, ARE, SLF, SWF, KWF}), T5.

## Comments
