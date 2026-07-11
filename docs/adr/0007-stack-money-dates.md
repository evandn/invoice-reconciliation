# ADR 0007 — Stack: money & date parsing (gate D7)

Date: 2026-07-11
Status: accepted
Milestone: M3

## Decision

Money: stdlib **`decimal`** end-to-end (never float — §2) + **Babel** for
locale-aware amounts (`1.650,00`). Dates: **python-dateutil** (interpretation
sets via `dayfirst` flips) + **dateparser** as the companion for messy formats.
Must cover the nine §A.1 format families; ambiguous `06/07`-style dates yield a
*set* of plausible readings, never auto-resolved toward Excel.

## Alternatives considered

price-parser / py-moneyed (money); ciso8601, arrow/pendulum, datefinder
(dates); pure-stdlib hand-rolling.

## License note

PSF/BSD/Apache — all permissive.

## Chosen by

User at the M3 gate (accepted the recommended default).
