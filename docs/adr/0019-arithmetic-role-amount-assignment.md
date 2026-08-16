# 0019 — Arithmetic-role amount assignment; mismatch and surface-both verdicts

Date: 2026-08-16
Status: accepted

## Context

ADR 0018's equality guard stopped the false-match class but left the amount
ladder leaning on Excel equality: label-less layouts verified on
uncorroborated coincidence, seventeen demoted groups could only reach
couldn't-verify (never a confident mismatch), the Olsen invoices sat in
review despite correct ledger values, and the blind `_assigned_total`
(bottom-most labeled amount) was demonstrably wrong on six layouts — $0.00
payment lines, `Total`-column header pollution, page-2 pre-tax grand totals.
The spec had always prescribed the missing signal (§4 Stage 3 "arithmetic
role: Total = what the others sum to"; §8's worked chain reconciliation) —
it was never implemented.

## Decisions

1. **`amounts.analyze_amounts` — a scored, Excel-blind amount-due
   assignment.** Each candidate gets a document role: *summand* (a
   qty/rate/amount table row, or a description-prefixed row with adjacent
   same-page column siblings), *intermediate* (anti-labeled on its own
   line), or *total-like*. Values are scored on independent signals: label
   (`AMOUNT_STRONG` — Amount Due / Balance Due / Pay This Amount — dominates
   bare `Total`), arithmetic (the value terminates an addition chain
   `subtotal+tax(+fee)=total` or a subtraction chain
   `total−payment=balance` — both require a labeled endpoint, and the
   subtraction form positive values: real chains name their totals, while
   consecutive PSI readings on a backflow report add or subtract cleanly by
   coincidence — or a summand column of ≥2 lines sums to it), repetition (adjacent duplicates within 30 y-units merge first —
   OCR wraps; scaled, capped), position, and a bare-`Total` bonus (the
   grand total ends the chain under the plain name, outranking qualified
   section totals like `Total Materials`). Chain members and table values
   are penalized; a positive label is immune to the intermediate and
   table-value penalties (subtotal == total when tax is zero; a recurring
   fee can equal the period's TOTAL DUE) but NOT to the chain-member
   penalty — that asymmetry is what lets `Balance Due` outrank the
   strongly-labeled `Total Due` it descends from. **Repetition and
   position never qualify a value on their own — terminal candidacy
   requires a label or arithmetic** (a repeated PSI reading is not a
   total). Ties break bottom-most. Below a score floor the assigner
   abstains.
2. **The ladder decides against the assignment, not against equality.**
   Σ(rows) == assigned value ⇒ match (0.98 labeled / 0.95 otherwise). When
   the assigner abstains, a *role-gated* equality still corroborates (a Σ
   printing outside any line-item table on a label-less layout) — but a
   summand-only or anti-labeled-intermediate equality never verifies. When
   the assignment differs:
   - Σ prints as a **non-summand** value and the assignment is moderate+ ⇒
     **surface both** (unverified, 0.55): Athens' keyed CURRENT CHARGES vs
     its TOTAL AMOUNT DUE, a keyed pre-tax subtotal — "never pick by
     Excel; surface both" (§4 Stage 5).
   - assignment strength ≥ moderate ⇒ **verified mismatch** (0.9) with the
     printed total as the extracted value and the subset reconciliation
     ("pays N of M lines") riding along as the explanation.
   - weak assignment ⇒ subset evidence (ADR 0018) or couldn't-verify with
     the likeliest total surfaced.
3. **Parse hardening.** A two-token amount join with a bare-integer first
   token is disambiguated by line shape: on a line with ≥2 amount tokens it
   is a table's qty gluing onto its rate (`1 678.00` → 1678.00, a phantom
   that never printed) and is dropped; on a sparse line it is a genuine
   space-grouped amount (`Amount Due 1 432.75`) and joins. Currency glue
   (`$` + `1,432.75`) always joins.
4. **Gazetteer.** `pay this amount` / `please pay` join the positive set;
   `AMOUNT_STRONG` names the amount-owed subset.
5. **Constants re-pinned** (26 spec batches, T12/T13): step 1 = 1,187
   (+3 restored Olsen), verified mismatches = 13 (all `hod001`),
   surface-both = 6; ladder step 2 survives only as the weak-assigner
   fallback (zero corpus instances). `ARTIFACT_VERSION` = 15.

## Validation

Calibrated by iterative corpus sweep (eight rounds, each diffed per-group
against the Stage-1 baseline): final state = 1,196/1,196 digital verified
groups preserved (zero drops; 23 upgraded 0.95→0.98 at this stage, 29 in the final
post-hardening state), 61/62 scan groups
byte-identical (one already-couldn't-verify), 18 HGR keying errors
promoted to verified mismatches, 6 surface-both, 3 Olsen restored to
verified, and the R&H statement's `Total Due − Payment = Balance Due`
resolved by the subtraction chain. Layout fixtures now pinned in
`test_m3_verify.py`: McKinstry (subtotal+tax beats the page-2 pre-tax
grand total), Otis, San Diego Elevator, Blue Knight, Olsen, Sebert,
R&H, WSF label-less line-sum, and the 5-page statement bundle (96681);
the demo's transposed-keying mismatch (61204 — the reason the occurrence
merge is y-bounded) is exercised by the demo batch and its MANIFEST
tallies.

### Hardening (adversarial review, same day)

A fresh-eyes review with synthetic-layout repros forced nine refinements,
now pinned as unit fixtures in `test_m3_amounts_units.py`: label contexts
resolve in **nearest-context rings** (adjacent tail → whole line left →
line above), which keeps a horizontal totals strip
(`Subtotal 100.00 Tax 8.00 Total 108.00`) from poisoning its own labels
and — as a side effect — recognized six more genuine corpus labels
(0.95→0.98); the ≥3-amounts table-row rule exempts positively-labeled
strips; **addition chains require a labeled target** (symmetric with
subtraction — `Initial + Drop = Final PSI` is coincidence); the abstain-path
equality fallback excludes anti-labeled intermediates (a text-layer-only
`Subtotal` cannot corroborate); the bare-`Total` bonus reads the adjacent
tail only (the composite duplicates it: `Total 211.13` → "total total");
the two-token amount join is disambiguated by line shape (≥2 amount tokens
⇒ qty+rate phantom; sparse line ⇒ genuine space-grouped thousands
`Amount Due 1 432.75`); surface-both requires a moderate+ assignment;
`_equality_hits` is sign-gated and deduplicated per printed amount; and the
scan route's `readers_agree` evidence reports the actual agreement flag
(the confidence clamp made it uninferrable from the value).

## Consequences

- Every HGR keying error is now a *verified mismatch* showing the true
  printed total — the deliverable AP corrects the workbook from.
- Review noise from ADR 0018's demotions is reclaimed: the Olsen pair and
  26-1196 verify again; the label-less WSF class earns 0.98 via column
  arithmetic instead of riding uncorroborated equality.
- Residual: role-gated equality (assigner abstains, Σ prints non-summand)
  still verifies at 0.95 on ~43 corpus groups — by construction these have
  no contradicting assignment, and the summand gate closes the remaining
  keyed-line-item shape. A future learned score (§8, §11) can replace the
  hand-calibrated weights once decision data accumulates.
