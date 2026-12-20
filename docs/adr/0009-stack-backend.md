# ADR 0009 — Stack: review backend (gate D9)

Date: 2026-07-11
Status: accepted — amended by ADR 0014: the app is read-only; there are no decisions, audit log or corrections state.
Milestone: M6

## Decision

**FastAPI** (MIT) serving the review API and the built frontend assets.
Local-only binding; the UI reads pipeline artifacts and zip members in place,
decisions land in the audit log and corrections state.

## Alternatives considered

Flask / Django (BSD-3) — heavier or no async benefit here; Streamlit/Gradio
server-side — rejected with D10.

## License note

MIT. Serving is local-first; zero-egress still holds (no runtime CDN assets).

## Chosen by

User at the M6 gate ("defaults").
