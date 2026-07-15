# Demo batch — synthetic, safe to share

`08182026Payables.zip` is a **fully synthetic** payables batch built for public
demos. It is committed on purpose: unlike `invoices/` (gitignored — real ledgers
with live bank details), nothing here is confidential.

```bash
uv run invoice-recon serve demo/08182026Payables.zip --out outputs-demo
```

Regenerate it (needs Chromium on PATH):

```bash
uv run python scripts/make_demo_batch.py
```

See [`MANIFEST.md`](MANIFEST.md) for the demo-day crib sheet — what every fixture
in the batch is there to show, and the two rows that need review.

## What's in it

| | |
|---|---|
| Batch | `08182026Payables` — dated outside the real corpus (Apr–Jul 2026) so it can never be confused with it |
| Entity folders | 5 — NOR, CST, VER, MPL, KWD |
| PDFs / invoice groups | 52 |
| Ledger rows | 63, across 6 workbooks (one is a `(2).xlsx` supplement) |
| Vendors | 31 invented companies across 29 trades |
| **Layouts** | **20 distinct invoice designs** — see below |
| Routes | 48 digital, 4 scanned (image-only) |

Verifying it end to end gives **48 verified, 2 mismatches, 2 couldn't-verify**.

## The 20 layouts

No two vendors' invoices look alike. Each layout is modelled on the *structure* of
a different kind of real billing system, so the batch looks like what actually
lands in an AP inbox rather than one template restyled 50 times:

| | | |
|---|---|---|
| `saas_card` field-service SaaS | `word_form` a Word table from 2004 | `corp_blue` corporate ERP |
| `serif_box` bordered serif form | `center_logo` centred mark, ACH+cheque | `gov_stub` government form + detachable stub |
| `utility` utility bill, aging buckets | `rule_label` vertical-rule label block | `qb_grid` QuickBooks ruled grid |
| `preprinted_form` handwritten pad | `seal_serif` circular seal, licence stack | `aging` grey boxes + aging table |
| `panel` web invoice + pay button | `checkbox_form` service form, tick grids | `mono_form` greyscale form + remit stub |
| `vertical_remit` rotated REMIT TO | `fax_scan` heavy wordmark, faxed look | `chrome_gray` metallic mark |
| `restoration` insurance/lien notice | `cover_sheet` mailing page, invoice on p2 | |

They also vary in reading direction (label-left, label-above, unlabelled and
co-located), totals placement (bottom-right, centred, boxed, stacked), and logo
treatment (badge, mark, seal, crest, chrome, raster wordmark).

## Where it came from

The generator learned *structure* from the real corpus and invented everything
else. It reproduces the shapes the spec says the pipeline must handle (§3.4 and
Appendix A): the label vocabularies, the nine date-format families, the
invoice-number shapes, the layout reading directions, the decoy blocks, and the
quirk fixtures (credit memo, subset billing, split groups, scans, wordmark-only
vendor, trailing-dot pair, suffix collision, duplicate rows, supplemental
workbook, cached-total float drift).

Every vendor, property, address, phone number, amount, date, invoice number,
bank routing number and account number is **fabricated**. Phone numbers use the
555 fiction range; web addresses use the reserved `.example` TLD; the bank and
its routing/account numbers do not exist. No value is copied from any real
invoice.

## Why it isn't a static fixture

The batch is generated rather than hand-built so it can be regenerated as the
pipeline grows, and so the ledger and the PDFs come from one source of truth
(`scripts/demo/plan.py`) and therefore agree by construction — except exactly
where a quirk says they must not.
