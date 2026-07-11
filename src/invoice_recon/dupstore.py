"""Stage 0.7 — cross-batch duplicate check (spec §4).

Persists (payee code, raw invoice #) sightings across batches; a recurrence is
a possible duplicate payment. Clean baseline: zero recurrences in 26 batches —
a future hit is a real problem for a human.
"""

from __future__ import annotations

import json
from pathlib import Path

_KEY_SEP = "\x1f"


class DuplicateStore:
    """JSON-backed map of (payee code, raw invoice #) → batches seen in."""

    def __init__(self, path: Path | None = None) -> None:
        self._path = path
        self._seen: dict[str, list[str]] = {}
        if path is not None and path.exists():
            self._seen = json.loads(path.read_text(encoding="utf-8"))

    def check_and_record(
        self, payee_code: str, invoice_no_raw: str, batch_date: str
    ) -> tuple[str, ...]:
        """Record the sighting; return prior batches that already saw this
        pair (empty ⇒ clean). Re-running the same batch never self-flags."""
        key = f"{payee_code}{_KEY_SEP}{invoice_no_raw}"
        batches = self._seen.setdefault(key, [])
        prior = tuple(b for b in batches if b != batch_date)
        if batch_date not in batches:
            batches.append(batch_date)
        return prior

    def save(self) -> None:
        if self._path is None:
            raise ValueError("DuplicateStore was created without a path")
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps(self._seen, indent=1), encoding="utf-8")
