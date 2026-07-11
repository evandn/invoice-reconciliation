# 01 — Two-handle write-back by physical row index (T25)

Status: resolved
Milestone: M5

Spec §9 mandatory pattern: corrections go through a fresh non-`data_only`
handle per workbook; targets are `(workbook, physical row index)`; edit cells
in place (never rebuild); drift guard asserts the old value; changed cells
highlighted + commented (`old → new, who, when`); supplements write back to
their own filenames; title, I/O/P, formats, live `=SUM` all survive.

## Comments
