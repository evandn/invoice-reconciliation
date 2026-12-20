# ADR 0010 — Stack: review UI & PDF viewer (gate D10)

Date: 2026-07-11
Status: accepted — extended by ADR 0015 (Tailwind v4 + shadcn/ui + TanStack on top of React + PDF.js).
Milestone: M6

## Decision

**React + Mozilla PDF.js** (`pdfjs-dist`), built with Vite + TypeScript under
`ui/`, all assets vendored and served by FastAPI — no runtime CDN fetches
(zero egress, §5.1). Highlights are canvas-overlay boxes mapped from the
pipeline's 0–1000 page-normalized bboxes.

## Target environment

Windows, Chrome browser (user-specified). Keyboard-driven review flow per
§4 Stage 7.

## Alternatives considered

Streamlit / Gradio — fastest MVP but limited split-view/linked-highlight
control, which is the core of Stage 7.

## License note

MIT (React), Apache-2.0 (PDF.js). Permissive.

## Chosen by

User at the M6 gate ("defaults").
