# 01 — Tiered suffix pairing

Status: resolved
Milestone: M1

Pair each PDF to an invoice group via tiered filename-suffix match (spec §4
Stage 0.4): tier 1 exact (raw ledger id is a suffix of the stem,
case-insensitive — never pre-normalize: the Olsen `26-1220`/`26-1220.` pair
must stay unambiguous), tier 2 trailing-punct strip on the ledger id only.
Collisions: longest match, then `Property`-prefix corroboration, else hard-fail.
Prefix mismatch alone = low-severity warning (19 legitimate cases).

Definition of done: T6, T7, T8, T9.

## Comments
