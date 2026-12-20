# 0014 — Visualization-only review, suffix-only pairing, UI rework

Date: 2026-07-12
Status: accepted — decision 2 (suffix-only pairing) amended by ADR 0020: a fenced tier-3 guess pairs dropped-letter-prefix ids.

## Context

The AP team confirmed the tool's purpose is **visualizing discrepancies** —
corrections are not written back to Excel. Separately, review feedback called
out three defects: pairing consulted the `Property` prefix (producing 19
noisy warnings on correct pairings like `aficar2wAdvancoFire41811-1.pdf` vs
property `aficar3w`), vendor matching was unreliable (whole-line
`token_set_ratio` subsets), and vendor highlights spanned entire printed
lines — multi-column letterheads share visual lines, so the box swallowed
neighboring fields.

## Decisions

1. **No write-back.** `writeback.py`, `audit.py`, `dataset.py` and the
   decision/bulk-approve/export endpoints were removed (git history keeps
   them). The server is read-only apart from source uploads. Spec §4 Stage 8
   and tests T25/T26 are superseded on this point.
2. **Pairing is Invoice-#-suffix only.** The `Property` prefix is never
   consulted. Its only theoretical role was tie-breaking equal-length
   suffix collisions, which cannot occur at the exact tier (two distinct ids
   that both suffix one stem necessarily differ in length — longest-match
   already decides); the punct-tier residue hard-fails to a human, which is
   the correct conservative behavior. T8/T9 updated.
3. **Vendor matching is token-window based.** Lines are split into column
   segments at x-gaps (>35/1000); consecutive same-page segments with
   x-overlap join for wrapped names (WSF). Windows of alias-length ±1 score
   via `token_sort_ratio` with an equal-token-count Jaro-Winkler phonetic
   fallback. Wordmark leads ("RUBICON", "ABM") match standalone only when
   the lead token is unique to one payee code corpus-wide. The highlight is
   the matched window's bbox — never the whole line.
4. **Artifacts v5** add per-verdict `text` (the raw printed span — powers the
   spreadsheet's extracted-value subrow) and `excel_hits[]` (every grounded
   place the Excel value appears — dashed-yellow mismatch forensics), plus
   `vendor_candidates` in evidence.
5. **Server rework** (`server.py` + `jobs.py`): sources = zips + uploaded
   zips/folders (folders are re-packed into zips server-side so everything
   stays read-in-memory); background verification with polled progress;
   `/api/region-read` runs both OCR engines over one region on demand for
   the explanation panel. Security: loopback bind, member allow-lists,
   sanitized upload paths, size caps, hardening headers, no mutation
   endpoints.
6. **UI rework**: three panels (file list with fuzzy search + upload +
   drag-drop · spreadsheet with Excel/extracted subrows, sortable columns,
   one global search + triage chips · continuous PDF.js viewer with native
   text selection, supplemental OCR text layer, per-field color-coded boxes,
   dashed-yellow Excel hits), explanation panel with per-reader evidence,
   shortcuts footer.
