# 01 — Repo scaffolding

Status: resolved
Milestone: M0

Python package scaffold: `pyproject.toml` (uv-managed), `src/invoice_recon/`
package, `tests/`, pytest + mypy config. Dependencies per ADRs 0001–0003:
`openpyxl`, `pymupdf`. Dev: `pytest`, `mypy`, `types-openpyxl`.

Definition of done: `uv run pytest` and `uv run mypy src` both run clean on an
empty skeleton.

## Comments
