# ADR 0008 — Stack: string/fuzzy matching (gate D8)

Date: 2026-07-11
Status: accepted
Milestone: M3

## Decision

**RapidFuzz** (MIT) for token-fuzzy vendor and label matching, plus
**jellyfish** (BSD-2) for phonetic similarity in the vendor soft-flag.
Unicode folding is stdlib `unicodedata` NFKC plus a small dash-class table
(U+00AD, U+2010–2015, U+2212 → `-`; NBSP → space) — no dependency.

The jellyfish role was challenged and clarified before deciding: phonetic
matching only helps with misspelled/OCR-mangled names — the corpus's hard
vendor cases are trade-vs-legal splits (Wendt ↔ Hidden Eye, fuzzy ≈ 0, where
phonetics also fail) solved by the payee-code **alias set** (§10), and vendor
is a soft flag only. The user chose to include jellyfish anyway as a cheap
hedge against future OCR misreads.

sentence-transformers (embeddings for novel label phrasings) deferred —
optional in the spec, adds a model download.

## License note

MIT (RapidFuzz) + BSD-2 (jellyfish). Notably avoids GPL `thefuzz`.

## Chosen by

User at the M3 gate, after a why-is-jellyfish-needed discussion.
