# 01 — Coherence-gated routing (Stage 1)

Status: resolved
Milestone: M2

Per page compute `chars`, clean-char ratio, vocab hits; route each PDF
`digital` / `scan` / `garbled` (spec §4 Stage 1). Calibration: the 2 garbled
WSF PDFs sit at ratio 0.30–0.36 / 0 hits; every legitimate layer ≥ 0.77 /
≥ 11 hits. Sparse-but-valid (Camelback ~350 chars) stays digital. Mail-merge
junk (`<<ALIAS~…~ALIAS>>`, 62 PDFs) tagged without route downgrade.

Definition of done: T11 (58 image-only; WSF774548/WSF777560 → OCR; Camelback
digital; 62 junk-flagged).

## Comments
