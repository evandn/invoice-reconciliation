# Review UI guide

The review app visualizes every discrepancy between an AP Excel ledger and
its source invoice PDFs. It is **read-only**: nothing is ever written back
to Excel (`docs/adr/0014`). Run it with:

```bash
uv run invoice-recon serve invoices --out outputs   # http://127.0.0.1:8177
```

Preloading zips on the command line is optional — batches can also be added
by uploading in the app. The server binds loopback only and makes no
outbound requests.

## Layout

Three resizable panels (drag the dividers; sizes persist):

1. **File list** (toggleable sidebar — `b` or the panel buttons). A tree:
   sources (zip name, folder icon) are collapsible parents showing a ⚠
   badge for structural warnings (hover for details — e.g. a workbook whose
   date prefix disagrees with its batch; naming is a warning, never
   identity), live verification progress, aggregate status counts *only
   while collapsed*, and the remove button; children are their entity
   folders with per-folder counts, the selected one tinted blue. An amber
   file-with-question-mark count marks unmatched PDFs (PDFs with no ledger
   record) in a folder. Every
   status glyph explains itself on hover. All rows share one single-line
   height; counts are plain colored text (green ✓ match · red ✗ review);
   collapse state persists; the search box is a plain substring filter and
   shows every hit regardless of collapse; double-click any name to select
   it for copying. Upload zips with the button, or drag & drop zips / batch
   folders anywhere onto the panel — uploads persist across restarts in
   `<out>/data/`, verify in the background, and can be removed after a
   confirmation (only uploads are removable; command-line preloaded zips
   are never deleted by the app).
2. **Spreadsheet.** A single toolbar (all three panels' headers share one
   height, so they line up) carries a breadcrumb locating the data
   (`source › folder`) on the left, and the search box plus the state
   toggles on the right. One row per invoice group, two
   subrows per row: the Excel values and the values extracted from the
   paired PDF, in identical type so they compare at a glance. Extracted values display *normalized* —
   ISO dates, plain numbers with no `#`/`$` prefixes (`#123456` and `123456`
   are the same id). Invoice numbers always show what the PDF actually
   prints: when AP decorated the ledger id (ledger `41818-1`, printed
   `41818` — the `-N` is AP's own bookkeeping suffix), the difference stays
   visible even though the pair is a match, with the reasoning in the
   explanation panel. Dates follow the same honesty rule: when a PDF prints
   only a month and year (`May 2026`), the extracted date shows the
   year-month (`2026-05`), never the ledger's fabricated day-of-month, so the
   unconfirmed day is visible and drives the diff — the pair sits in review at
   month-level confidence. The raw printed span always lives there too.
   Cells know **two states**: *match* (Excel equals the extracted value,
   with verified-band confidence) and *review* (it disagrees in content,
   wasn't found, or matched only weakly — either way a human looks, no
   assumptions). Representation-only differences (date formats, `$`/`,`,
   Unicode dashes, case) still count as matches; content differences never
   do — AP-decorated ids like ledger `41818-1` vs printed `41818` always
   land in review with the printed value shown and the reasoning in the
   explanation panel.
   **Pairing problems are shown where they occur** (ADR 0020) and never stop
   the folder — every other record still verifies. Above the spreadsheet, one
   amber notice lists everything that needs a manual check: the PDFs that
   have no ledger record, then each record that matches more than one PDF
   with its PDFs — every PDF one per line; click one to open it in the
   viewer — then any other pre-flight problem (ledger total check, ambiguous
   pairing). Under an affected record, one colored line says what happened:
   - green `Guessed PDF: <file>` — no file name matched (e.g. it left out the
     id's letters, `IN50410` → `…Acme50410.pdf`), but this PDF prints the
     full id and its amount or vendor agrees, so it was paired by content
     (found by the background job — until it finishes, the record shows
     "No matching PDF");
   - red `Guessed PDF: <file>` — verification no longer finds the full id;
     never counted as a match;
   - red `PDF probably belongs to record <id>` — the file name matched, but the
     PDF prints another record's number instead: the two files may be swapped
     (a hint; nothing is re-paired);
   - red `No matching PDF` — selecting the record lists the
     unmatched PDFs as candidates ("could it be one of these?");
   - red `Several PDFs match this record` — selecting the record lists those
     PDFs; or red `Not verified: ledger rows disagree on vendor, payee or
     date`.
   Review rows carry a thin red left edge and review values read in red — at
   the same size and weight as the Excel value above them, so only the color
   changes and the two lines compare glyph-for-glyph; matched rows carry no
   extra color. Columns — Number, Date, Amount,
   Vendor — carry their highlight-color dot in the header and sort on click
   (⇅). One search box filters across all columns of both subrows; three
   compact icon toggles — all (≡), review (✗), match (✓), each with its live
   count — filter by state.
   Multi-row groups show "Σ of N rows" and expand to their ledger rows.
   Clicking a row opens its PDF; clicking a cell (or keys `1–4`) also opens
   that field's explanation.
3. **PDF viewer.** Continuous scroll of all pages with the filename, a
   **find-in-PDF bar** (`Ctrl+F`; searches native text *and* OCR text, so
   scans and logos hit too; `Enter`/`Shift+Enter` step through matches —
   only the current one is highlighted, a plain borderless yellow fill like a
   native viewer's find), and a page indicator in the header;
   zoom via buttons, `+`/`−`, or Ctrl+scroll. Text is always selectable:
   native PDF text stays native (PDF.js text layer, untouched); OCR text
   overlays only what native text lacks — scans, garbled layers, wordmark
   logos, images with text — as one span per printed line so copies keep
   single spaces. The legend always lists all four fields in their fixed
   colors (blue = number, purple = date, green = amount, orange = vendor),
   dimming any not located in this PDF. On the same line, a **Hide boxes**
   toggle (eye icon) temporarily suppresses every field and dashed box so the
   values beneath read clearly — the next spreadsheet click restores them, so
   it never sticks — and a right-aligned **PDF type** tag (`DIGITAL` /
   `SCANNED` / `GARBLED`) names how this document was read. Field boxes are
   drawn as colored outlines with no fill, so the printed text under them stays
   legible and padded for clearance; clicking a cell gives that field's box a
   **yellow fill** (the border stays the same width) and scrolls it into view.
   **Dashed yellow** boxes mark every place the *Excel* value appears in the
   PDF — the fastest way to see where a mismatched ledger entry came from
   (e.g. a keyed Due Date); a hit that sits essentially on top of the field
   box (a superset like Excel `1032269` vs printed `10322699`) is dropped, as
   the overlap would just hide it. The keyboard shortcuts footer sits under
   this panel.

Below the spreadsheet, the **explanation panel** (fixed quarter of the
column) shows, per field: the verdict with confidence, what every reader
sees at the grounded region (native text layer, RapidOCR, Tesseract with
per-engine confidence via on-demand region reads), the arithmetic ladder for
amounts, the invoice-number match tier, a character-level diff (Excel vs the
normalized extracted value) for every mismatched field, the closest vendor
lines the matcher scored, and clickable links to the
Excel-value locations.

## URL state & persistence

The review position lives in the URL (`?b=<batch>&e=<entity>&g=<group>&f=<field>`,
or `&p=<zip member>` for a PDF opened from a folder note)
— every position is deep-linkable and refresh-proof. A bare URL restores the
last position; panel sizes and the sidebar state persist too.

## Keyboard

Each panel's search has its own shortcut, shown as a hint inside the box:
`/` spreadsheet · `Ctrl/⌘+K` file list (opens the sidebar first) · `Ctrl/⌘+F`
PDF. Then `j`/`k` prev/next row · `1–4` number · date · amount · vendor ·
`Esc` clear field, then row · `b` sidebar · `+`/`−` or Ctrl+scroll zoom.
Double-click any file-list item to select its name for copying.

## Behind the scenes

Verification runs in a single background worker per server (spec §4 stages,
suffix pairing per ADR 0014 plus the by-content guessed-PDF tier and per-record
gating of ADR 0020). Unmatched PDFs get their OCR warmed after the folder's records. Full-page OCR is precomputed during
verification so the viewer's supplemental text is instant (ADR 0016);
artifacts, renders, and OCR tokens are cached under `<out>/` and keyed by
content hash, so restarts and re-uploads never redo finished work.
