# 02 — Invoice-# comparison tiers

Status: resolved
Milestone: M3

Tier ladder, recorded per match (spec §4 Stage 5): exact → Unicode-fold (NFKC +
dash class U+00AD/U+2010–2015/U+2212 → `-`, NBSP → space) → case-fold →
separator-strip → AP-decoration strip (trailing `.,;:`; `(N)`; trailing `-N`
when base matches) → known-prefix strip → leading-zero strip. Shallow tiers
first — All Pro's `-1` IS printed. Definition of done: T17.

## Comments
