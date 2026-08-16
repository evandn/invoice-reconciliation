> **Superseded (2026-07-12).** This walkthrough describes the original M6
> review UI (queue, detail view, decision keys), which was replaced by the
> visualization-only three-panel app — see `docs/review-ui.md` and ADRs
> 0014–0016. The §3.4 fixture list below remains a useful catalog of what to
> spot-check, but the "where to look" columns reference removed screens.

# M6 walkthrough — every §3.4 fixture in the review UI

Setup (once):

```
uv run invoice-recon run invoices/ --out outputs        # produces artifacts
cd ui && npm ci && npm run build && cd ..               # builds the UI (once)
uv run invoice-recon serve invoices/ --out outputs      # http://127.0.0.1:8177
```

Keyboard: queue `j`/`k` move, `Enter` open · detail `1–4` pick field,
`x` keep Excel, `p` use PDF, `e` edit, `Esc` back.

Viewer features: all text is selectable/copyable (double-click a word) — on
scans too, via the OCR tokens. Orange box = the PDF's own value for the
selected field; blue dashed box = where the *Excel* value appears in the PDF
(e.g. a mismatched ledger date that is really the printed Due Date). Keyed-id
discrepancies show a character-level diff with the differing digits marked.

| # | Fixture (§3.4) | Where to look | Expect |
|---|---|---|---|
| 1 | Supplemental `(2).xlsx` workbooks | 04102026 → AGR/SLF/SWF pre-flight | 2 workbooks in checksum column, all ✓; supplement rows appear in group detail with their own workbook tag |
| 2 | Workbook date-prefix mismatch | 04212026 pre-flight | `workbook-date-mismatch` warnings for AGR + KWF; nothing blocked |
| 3 | KWF entity | 04102026 batch selector/pre-flight | KWF folder present like any other |
| 4 | Credit memo −6,225.18 | 04172026 queue → ARE `109678` | dashed card, ⤺ CREDIT MEMO badge, amount `(6,225.18)` in parentheses — icon + style, never color alone |
| 5 | Garbled WSF text layers | 05192026 + 06022026 queue → `WSF774548`/`WSF777560` | route GARBLED, amount/invoice verified via OCR |
| 6 | Suffix collision 84 ⊂ 186784 | 06022026 ARE pre-flight + queue | both paired, no ambiguity; each opens its own PDF |
| 7 | Olsen trailing-dot pair | 05272026 AGR queue → `26-1220` and `26-1220.` | two distinct cards, amounts 1,432.75 / 1,998.50, punct-collision warning on pre-flight |
| 8 | Trailing-punct pairing tier | 06022026 AGR `45545.` | pairing fine; invoice verdict shows `punct` tier in evidence |
| 9 | AP `-N` unprinted | 04012026 SLF `41818-1` | invoice verdict match, tier `dash-n` in evidence |
| 10 | AP `(N)` dedupe | 06092026 SWF `72406228(2)` | tier `paren-n` |
| 11 | Unicode dash U+00AD | 06252026 AFI `214410-1` | tier `unicode` |
| 12 | Ids with internal spaces | e.g. 04212026 SLF `47 - 2250408` | card + detail render the raw id |
| 13 | Subset shape (keying error, ADR 0018/0019) | 04172026 AGR `109680` | verified-mismatch card: extracted $7,140.00 vs ledger 4,165.00, detail carries "pays 7 of 12 lines" and the paid lines highlight |
| 14 | 12-duplicate-row group | 07072026 AFI `100402284890` | one card, 12 row chips with distinct physical row indices |
| 15 | 41-row multi-property group | 05082026 SLF `109701` | one card = one decision; 41 rows, verified-mismatch (subset shape) |
| 16 | 20-page PDF | 06092026 SLF `6791` (Active Air) | page thumbnails 1–20, navigation + zoom, highlight survives both |
| 17 | Real date mismatches | 04212026 SLF `47 - 2250408`, 06022026 SLF `196` (+ 04142026 SLF `947014331`, 06092026 AGR `2600501513`, 07022026 AGR `IN276226`) | verified-mismatch cards; date field shows struck-through Excel vs printed value; click → PDF jumps to the highlighted date |
| 18 | Identical-amount invoices | Blue Air `500006207`/`500006208` | two independent cards, each highlighting its own PDF |
| 19 | Prefix-mismatched pairing | 04012026 AFI `41811-1` | pre-flight warning `prefix-mismatch`, low severity, still paired |
| 20 | Wordmark-logo vendor | 04142026 ARE `INV-RU19379` (Rubicon) | vendor verdict `match` with detail `ocr-logo` in evidence |
| 21 | Vendor rename | any div001 group (e.g. 04012026) | vendor match despite ledger string drift |
| 22 | Extra-digit print (McKinstry) | 04102026 SWF `1032269` | couldnt-verify; invoice # unfound — decide with Edit or Keep Excel |
| 23 | Letter-spaced text | 05122026 AFI `23145` | invoice verdict match despite letter-spacing |
| 24 | Decisions → audit + write-back | any mismatch: press `p` (Use PDF), then Export | decision recorded (✓ decided on card), export writes `outputs/corrected/...` with highlighted+commented cell; audit.jsonl has the trail |
| 25 | Bulk approve | queue toolbar | confirm dialog shows count and total sum before anything happens |
