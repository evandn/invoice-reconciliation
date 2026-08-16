# invoice-reconciliation

Verifies accounts-payable Excel ledgers against source invoice PDFs and visualizes
every discrepancy with grounded in-document highlights (AP-confirmed: read-only —
nothing is written back to Excel; see `docs/adr/0014`). The system specification is
`spec.md` at the repo root, as amended by the ADRs (0014–0016, 0018–0019); the review app is
documented in `docs/review-ui.md`, and the domain glossary is `CONTEXT.md`.

## Agent skills

### Issue tracker

Issues and specs live as local markdown files under `.scratch/<feature-slug>/` in this
repo. See `docs/agents/issue-tracker.md`.

### Triage labels

Default label vocabulary — the five canonical roles, label string = role name
(`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`).
See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `CONTEXT.md` + `docs/adr/` at the repo root (created lazily by
`/domain-modeling`). See `docs/agents/domain.md`.
