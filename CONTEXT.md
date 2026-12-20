# Glossary

The ubiquitous language of invoice-reconciliation. Spec §2 defines the
pipeline's data contracts; this file is the living vocabulary. Terms here are
implementation-free — see `docs/adr/` for decisions.

| Term | Meaning |
|---|---|
| **Batch** | One `MMDDYYYYPayables` delivery. Identity: the 8-digit date prefix. |
| **Source** | One batch *container* as the review UI sees it: a preloaded or uploaded zip (or an extracted folder re-packed on upload), named by the zip name without its suffix. A source holds entity folders. |
| **Entity folder** | One `MMDDYYYY{ENTITY}Payable/` directory inside a source — the unit the file list selects and the spreadsheet displays. |
| **Invoice group** | All ledger rows sharing a raw `Invoice #` within one entity folder. The unit of pairing, verification, and review — one spreadsheet row. |
| **Pairing** | The group ↔ PDF link, made by matching the raw `Invoice #` as a filename suffix (exact first, trailing-punctuation strip second), then — only for what both sides left unmatched — a *guess* by content: the PDF prints the record's full invoice number and its amount or vendor agrees. Nothing else participates. |
| **Guessed PDF** | A PDF paired by its content because no file name matched (ledger `IN50410` ↔ `…Acme50410.pdf`): it prints the full ledger id, letters included, and the amount or vendor agrees. Shown green; red only if verification stops confirming it — then it is never a match. |
| **Unmatched PDF** | A PDF in an entity folder that no ledger record pairs with. Listed above the spreadsheet and openable in the viewer so a person can check what it is; it never stops the folder's other records. |
| **Verifiable** | A group that has exactly one PDF and whose rows agree on vendor, payee code and invoice date. Only verifiable groups are verified; the others are shown with a line saying why. |
| **Field** | One of the four compared columns — Number (the invoice number), Date (the invoice date), Amount, Vendor — each with a fixed highlight color everywhere in the UI. |
| **Verdict** | Per field: `match` / `mismatch` / `unverified`, with confidence and grounding. |
| **Triage** | Per group, from the pipeline: `verified` / `verified-mismatch` / `couldnt-verify` (vendor is a soft flag, excluded). The review app presents two states: **match** (every field matched with verified-band confidence, vendor included) and **review** (any field disagreed in content, wasn't found, or matched only weakly — a human looks, no assumptions). |
| **Extracted value** | The value the pipeline read from the PDF for a field, grounded to its printed span. Shown normalized beside the Excel value for at-a-glance comparison; the verbatim printed span remains available in the field's explanation. |
| **Excel hit** | A grounded location where the *Excel* value (or a near form of it) appears in the PDF — shown as a dashed yellow box so a reviewer can judge where the ledger entry came from. |
| **Native text** | The PDF's own text layer. When coherent, it is authoritative and its selection behavior is never altered. |
| **Supplemental OCR text** | Selectable OCR-read text overlaid only where native text is absent or incoherent: scanned pages, garbled text layers, and regions like logos, images with text, or handwriting on otherwise-digital pages. |
| **Route** | Per-PDF classification — `digital` / `scan` / `garbled` — deciding which readers verify it. |
| **Reader** | An independent extraction source: the native text layer, or an OCR engine (RapidOCR, Tesseract). |
