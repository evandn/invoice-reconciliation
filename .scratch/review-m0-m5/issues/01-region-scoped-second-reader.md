# 01 — Region-scoped second reader on digital + §8 reader-agreement confidence

Status: needs-triage
Milestone: M7 (confidence calibration) — from M0–M5 code review

Spec §4 Stage 2 wants a region-scoped OCR second reader on digital PDFs
(letterhead, id/date cluster, totals block) and §8 wants confidence from
cross-source agreement; today digital verdicts use fixed constants and only
the letterhead vendor fallback OCRs. Also: §8 fusion on scans is normalized
substring containment, not token alignment (IoU + string similarity), and
single-glyph escalation has no per-char confidence or glyph-crop evidence
(the crop render belongs to the M6 evidence panel).

## Comments
