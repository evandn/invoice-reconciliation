# ADR 0011 — Stack: desktop packaging (gate D11)

Date: 2026-07-11
Status: accepted
Milestone: M6

## Decision

**None.** The app serves locally (`invoice-recon serve`) and is used from the
Chrome browser on Windows — the user explicitly ruled out Tauri because a
browser-based workflow is the deployment target.

## Alternatives considered

Tauri (spec's recommendation if packaging), Electron.

## Chosen by

User at the M6 gate ("defaults, but no Tauri — Windows Chrome browser").
