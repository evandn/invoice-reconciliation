# 01 — OCR extraction + two-engine fusion for scan/garbled routes

Status: resolved
Milestone: M4

Full-page OCR ×2 (RapidOCR primary, Tesseract second — ADR 0004) through the
render + OCR caches. RapidOCR line tokens split into word tokens with
apportioned boxes so `FieldCandidates` works unchanged. Cross-engine agreement
per matched value (§8): agree ⇒ corroborated; numeric disagreement ⇒
single-glyph escalation to human, never auto-resolved (§4 Stage 5).

## Comments
