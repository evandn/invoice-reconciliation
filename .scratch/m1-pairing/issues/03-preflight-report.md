# 03 — Pre-flight PairingReport (CLI/JSON) + duplicate store

Status: resolved
Milestone: M1

Blocking pre-flight report per §2's `PairingReport` contract: groups with
tier/prefix/homogeneity, orphan PDFs, orphan groups, checksums, warnings,
hard failures. Amounts serialize as strings. CLI subcommand
`invoice-recon preflight` with JSON output. Cross-batch duplicate store on
(payee code, raw invoice #) — clean baseline is zero recurrences in 26 batches;
plus the low-severity punctuation-collision note (Olsen pair).

Definition of done: T27 gate cases; corpus runs clean end-to-end.

## Comments
