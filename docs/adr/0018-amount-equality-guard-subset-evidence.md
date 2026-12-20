# 0018 — Amount equality guard; subset reconciliation is evidence, not a verdict

Date: 2026-08-16
Status: accepted — amended by ADR 0019: the ladder now compares against an arithmetic-role assignment; T12/T13 constants are re-pinned there.

## Context

Amount ladder step 1 was implemented as an equality search: any money-shaped
span in the PDF equal to the ledger group Σ produced a verified "group-total"
match, with the totals-label check deciding only confidence (0.98 labeled /
0.95 unlabeled), never eligibility. When a keyed amount coincidentally prints
as a line item — HGR's recurring 595.00/property fee is the standing example —
the system verified the wrong ledger value and displayed the line item as the
extracted amount, hiding the printed total entirely. Batch `08072026`
surfaced three such cases (ARE `109813`, SWF `109807`/`109808`; printed
totals 4,165.00/1,190.00 vs keyed 595.00); a corpus re-measurement found 14
more silently absorbed in the 26 spec batches (HGR singles, Athens
statements, Olsen, Cahills, ActiveAir). The spec's §3.5 "group Σ printed
verbatim 99.2%" baseline was itself substring-based and absorbed the same
cases — the amount-side twin of the §3.4 McKinstry invoice-# note.

**AP confirmed (2026-08-16) that subset-shaped groups — ledger rows paying a
strict subset of an invoice's printed lines — are presumptively keying
errors, not intentional partial payments.** The `subset_billing` template
flag was machine-written from the pipeline's own step-2 verdicts and never
human-confirmed (and was in fact never read back during verification: every
subset landing auto-verified unconditionally at the 0.90 band edge).

## Decisions

1. **Equality guard (Stage 5 step 1).** A labeled equality hit verifies as
   before. An *unlabeled* hit verifies only while the document offers no
   labeled total to contradict it; a contradicting labeled total demotes the
   equality from evidence to coincidence and the ladder continues, surfacing
   the disagreement with the printed total grounded as the extracted value
   (§5.4: never pick the PDF value that equals Excel).
2. **Subset reconciliation is reviewer evidence, never a verdict.** Step-2
   landings keep the "pays N of M lines" framing, printed total, and line
   grounding, but sit below the verified band
   (`SUBSET_EVIDENCE_CONFIDENCE = 0.85`) and triage to couldn't-verify.
   `subset_billing` remains as observed-behavior documentation only; nothing
   consumes it for verification, and it is no longer learned (templates
   learn from verified groups only).
3. **Label-context fixes.** `AMOUNT_ANTI` covers the normalized `sub total`
   spelling (context normalization splits `Sub-Total`, which escaped the
   one-word anti while firing the bare `total` positive). The same-line left
   label decides whenever it carries signal; the line-above context is
   consulted only for a neutral left — a `Total:` line is not vetoed by a
   `Fuel Surcharge` line stacked above it (Sebert `S621767`).
4. **OCR corroboration is clamped.** Two agreeing engines keep OCR-earned
   confidence up to the verdict's own semantic cap, never above it — a
   sub-band subset landing cannot ride a 0.99 OCR read back over the band.
5. **Constants re-pinned.** T12/T13 over the 26 spec-measured batches:
   step 1 = 1,184 (was 1,198), step 2 = 22 (was 8; the 14 demoted equality
   hits join the 8 subset-billed statements). Corpus tallies are scoped to
   the spec-measured batches so live batches landing in `invoices/` pin
   their own fixtures instead of shifting spec constants.
   `ARTIFACT_VERSION` bumped to 14 so cached results re-verify.

## Consequences

- The 17 demoted groups (14 historical + 3 in `08072026`) and all 10
  subset-billed step-2 groups now reach a human with the printed total
  visible — ~27 review items across 27 batches, in exchange for eliminating
  the one unforgivable output (a false match) in its only observed form.
- The Olsen pair (`26-1220`/`26-1220.`) lands in review despite correct
  ledger values: their real totals print label-less while a `Total`-column
  line item carries the only positive label. Accepted as Stage-1 cost; the
  planned Stage-2 arithmetic-role assigner (chain-terminal preference,
  spec §4 Stage 3 / §8) is expected to restore them to verified.
- Known residual (measured, zero observed instances): a keying error on a
  layout with no catchable totals label would still verify at 0.95 —
  closed by the Stage-2 assigner. Phantom width-2 token joins (`1 678.00` →
  1678.00) remain candidates but ground no stored verdict; parse hardening
  is Stage-2 scope.
