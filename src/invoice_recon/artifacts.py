"""Per-stage artifact persistence keyed by (batch, entity, pdf_sha256) —
a crashed run resumes without re-extracting (spec §2, §5.3)."""

from __future__ import annotations

import json
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path
from typing import Any

from .verify import GroupResult


class ArtifactStore:
    def __init__(self, root: Path) -> None:
        self.root = root

    def _path(self, kind: str, batch: str, entity: str, sha: str) -> Path:
        return self.root / batch / entity / f"{sha}.{kind}.json"

    def save_result(self, batch: str, entity: str, sha: str, result: GroupResult) -> None:
        path = self._path("result", batch, entity, sha)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = asdict(result)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=1, default=_encode), encoding="utf-8")
        tmp.replace(path)

    def load_result_raw(self, batch: str, entity: str, sha: str) -> dict[str, Any] | None:
        path = self._path("result", batch, entity, sha)
        if not path.exists():
            return None
        data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        return data


def _encode(value: object) -> str:
    if isinstance(value, Decimal):
        return str(value)  # amounts serialize as strings (§2)
    raise TypeError(f"unserializable: {type(value)}")
