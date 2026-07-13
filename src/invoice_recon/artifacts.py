"""Per-stage artifact persistence keyed by (batch, entity, pdf_sha256) —
a crashed run resumes without re-extracting (spec §2, §5.3)."""

from __future__ import annotations

import json
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path
from typing import Any

from .fsatomic import atomic_write_text
from .verify import GroupResult

# Bump when verdict semantics change: stale artifacts then re-verify instead
# of resuming (v2: grounded vendor matches + suggested invoice ids; v3:
# Excel-value locations on date mismatches, letterhead OCR whenever native
# vendor search fails; v4: apostrophe/paren-fold + wrapped-line vendor
# matching, letter-spaced dates, vendor-line suggestions, deep-tier trust;
# v5: token-window vendor matching with tight boxes, raw `text` per verdict,
# generalized `excel_hits`, vendor candidates in evidence; v6: geometric
# wrapped-name joins — stacked logo words pair even when another column's
# line interleaves in reading order; v7: spaced `D Mon YYYY` dates parse
# fully, AP-decoration id tiers trusted at the verified band; v8: '&'/'and'
# unified and per-dba-part paren-stripped alias variants — Preferred
# Plumbing's logo matches its '(Modesto)'-tagged ledger string; v9:
# content-differing id tiers back below the band — a printed value that
# differs in content always gets a human, no assumptions).
ARTIFACT_VERSION = 9


class ArtifactStore:
    def __init__(self, root: Path) -> None:
        self.root = root

    def _path(self, kind: str, batch: str, entity: str, sha: str) -> Path:
        return self.root / batch / entity / f"{sha}.{kind}.json"

    def save_result(self, batch: str, entity: str, sha: str, result: GroupResult) -> None:
        path = self._path("result", batch, entity, sha)
        payload = asdict(result) | {"_artifact_version": ARTIFACT_VERSION}
        atomic_write_text(path, json.dumps(payload, indent=1, default=_encode))

    def load_result_raw(self, batch: str, entity: str, sha: str) -> dict[str, Any] | None:
        path = self._path("result", batch, entity, sha)
        if not path.exists():
            return None
        data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        if data.get("_artifact_version") != ARTIFACT_VERSION:
            return None  # stale semantics — caller re-verifies
        return data


def _encode(value: object) -> str:
    if isinstance(value, Decimal):
        return str(value)  # amounts serialize as strings (§2)
    raise TypeError(f"unserializable: {type(value)}")
