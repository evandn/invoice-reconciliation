# 01 — Review API (FastAPI, ADR 0009)

Status: resolved
Milestone: M6

Endpoints over pipeline artifacts + zips in place: batches summary, per-batch
pre-flight (blocking screen data incl. duplicate flags), group results, ledger
rows per folder, PDF bytes (for PDF.js), cached page renders, decision posting
(keep_excel / use_pdf / edit → audit JSONL + decisions state), bulk approve
(count-and-sum confirm server-side), export corrected workbooks via the §9
write-back. Serves the built UI statically. Local binding only.

## Comments
