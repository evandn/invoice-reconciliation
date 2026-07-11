# 03 — Confidence calibration report

Status: resolved
Milestone: M7

`invoice-recon calibrate`: bucket per-field confidences from the run
artifacts into the §8 bands (≥0.90 / 0.60–0.90 / <0.60) × verdicts, emit
CSV + JSON. Human decisions (audit log) join in as outcome labels where they
exist — the input to a learned score once §11 data accumulates.

## Comments
