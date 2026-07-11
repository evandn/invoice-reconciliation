# 01 — Typed parsers: money, dates, decoy shapes

Status: resolved
Milestone: M3

`parse_amount`: Decimal from `$…`, `1,469.00`, locale `1.650,00`, parenthesized
and signed negatives (ADR 0007). `date_readings`: the nine §A.1 families →
*set* of plausible readings; `Month YYYY` → month-only reading; yearless pairs
(`06/07`) → two readings, never auto-resolved. Decoy shapes (§A.3, T21):
routing/account digit runs, ZIP+4, phones — type gate for candidates.

## Comments
