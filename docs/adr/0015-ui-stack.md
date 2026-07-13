# 0015 — Review UI stack: Tailwind v4 + shadcn/ui (Base UI) + full TanStack

Date: 2026-07-12
Status: accepted

## Context

The first review UI was hand-rolled CSS + bespoke table/fetch/polling logic.
Feedback asked for a premium, modern look built from widely used components
rather than from scratch. As of July 2026, shadcn/ui's default primitive
library is Base UI (Radix remains supported); Tailwind v4 installs on Vite
via `@tailwindcss/vite`.

## Decision

- **Tailwind CSS v4 + shadcn/ui with Base UI primitives** (`shadcn init -b
  base`, Nova preset: Geist Variable self-hosted via fontsource — the
  zero-egress constraint forbids CDN fonts). Light theme only: PDF paper is
  white, and shadcn's CSS variables make dark cheap to add later.
- **Full TanStack**, per explicit user choice: Router (selection state as
  typed URL search params → deep-linkable, refresh-proof review positions,
  with localStorage restoring the last URL on cold open), Query (all
  fetching/polling), Table (sheet sorting/filtering), Virtual (sheet rows,
  future-proofing batch size).
- Resizable three-panel layout (`react-resizable-panels`; note: numeric
  sizes are **pixels**, strings are percentages), Sonner toasts, Skeletons.

## Consequences

- The UI has a real dependency footprint (~all of TanStack + Base UI);
  in exchange, table/fetch/routing state machines are no longer maintained
  by hand.
- `ui/dist` stays committed so `invoice-recon serve` works without a Node
  toolchain.
- Virtualization makes sheet row heights dynamic-measured; row markup must
  keep `data-index` refs from TanStack Virtual.
