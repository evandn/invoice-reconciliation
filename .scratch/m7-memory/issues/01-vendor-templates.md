# 01 — Per-payee-code template memory (§10)

Status: resolved
Milestone: M7

One JSON per stripped payee code: ledger names, confirmed aliases, billing
behavior (`subset_billing` learned from ladder-2 verifications), formats,
stats (invoices_seen, last_updated), version. Applied as priors, never
overrides: template aliases extend the vendor alias set (T23 quieting);
`subset_billing` auto-quiets the "pays N of M lines" soft flag after the
first occurrence. Versioned, updated from every verified invoice.

## Comments
