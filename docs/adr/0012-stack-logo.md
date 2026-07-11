# ADR 0012 — Stack: logo / vendor image matching (gate D12)

Date: 2026-07-11
Status: accepted
Milestone: M7

## Decision

**OCR-first, no extra dependency.** Wordmark logos read as text through the
existing letterhead OCR fallback (Rubicon measured at 0.995). The escalation
ladder if a graphic-only mark ever appears: `imagehash` per-payee-code cache →
OpenCV ORB/SIFT → embedding models (§7 D12).

## Chosen by

User at the M7 gate (accepted the recommended default).
