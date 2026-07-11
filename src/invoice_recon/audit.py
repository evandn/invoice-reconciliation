"""Append-only audit log — §2 ``AuditRecord`` as JSONL (spec §5.3)."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any


class AuditLog:
    def __init__(self, path: Path) -> None:
        self.path = path

    def append(
        self,
        *,
        who: str,
        group_id: str,
        field: str,
        action: str,
        old: Any,
        new: Any,
        evidence_ref: str,
    ) -> None:
        record = {
            "ts": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "who": who,
            "group_id": group_id,
            "field": field,
            "action": action,
            "old": str(old),
            "new": str(new),
            "evidence_ref": evidence_ref,
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record) + "\n")

    def records(self) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        return [
            json.loads(line)
            for line in self.path.read_text(encoding="utf-8").splitlines()
            if line
        ]
