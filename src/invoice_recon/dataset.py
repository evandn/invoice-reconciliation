"""§11 — training dataset capture.

Every human decision persists a labeled example: annotation (token-label
style), canonical-JSON target, and an append-only manifest line. Gold =
human-verified; silver = auto-extracted. On-prem always — the corpus prints
real bank data.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

from .fsatomic import atomic_write_text
from .verify import GroupResult

PIPELINE_VERSION = "m7"


def _as_raw(result: "GroupResult | dict[str, Any]") -> dict[str, Any]:
    if isinstance(result, GroupResult):
        return {
            "payee_code": result.payee_code,
            "vendor": result.vendor,
            "route": result.route,
            "invoice_no_raw": result.invoice_no_raw,
            "expected_total": str(result.expected_total),
            "amount_ladder_step": result.amount_ladder_step,
            "verdicts": {
                name: {
                    "verdict": v.verdict,
                    "detail": v.detail,
                    "confidence": v.confidence,
                    "page": v.page,
                    "bbox": list(v.bbox) if v.bbox else None,
                }
                for name, v in result.verdicts.items()
            },
        }
    return result


class DatasetStore:
    def __init__(self, root: Path) -> None:
        self.root = root

    def record(
        self,
        *,
        result: "GroupResult | dict[str, Any]",
        sha: str,
        entity: str,
        batch_date: str,
        gold: bool,
        correction: dict[str, str] | None = None,
        page_png: bytes | None = None,
    ) -> str:
        raw = _as_raw(result)
        uid = sha
        fields = {
            name: {
                "verdict": v["verdict"],
                "detail": v["detail"],
                "confidence": v["confidence"],
                "page": v["page"],
                "bbox": list(v["bbox"]) if v["bbox"] else None,
                "verified": v["verdict"] == "match",
            }
            for name, v in raw["verdicts"].items()
        }
        annotation: dict[str, Any] = {
            "uid": uid,
            "payee_code": raw["payee_code"],
            "entity": entity,
            "batch_date": batch_date,
            "source_kind": raw["route"],
            "fields": fields,
            "excel_link": {
                "invoice_no": raw["invoice_no_raw"],
                "amount_group_sum": str(raw["expected_total"]),
                "ladder_step": raw["amount_ladder_step"],
            },
            "correction": correction,
            "gold": gold,
            "pipeline_version": PIPELINE_VERSION,
            "ts": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        }
        atomic_write_text(
            self.root / "annotations" / f"{uid}.json", json.dumps(annotation, indent=1)
        )
        atomic_write_text(
            self.root / "targets" / f"{uid}.json",
            json.dumps(
                {
                    "invoice_no": raw["invoice_no_raw"],
                    "amount": str(raw["expected_total"]),
                    "vendor": raw["vendor"],
                    "payee_code": raw["payee_code"],
                },
                indent=1,
            ),
        )
        if page_png is not None:
            images = self.root / "images"
            images.mkdir(parents=True, exist_ok=True)
            (images / f"{uid}_p1.png").write_bytes(page_png)
        manifest = self.root / "manifest.jsonl"
        manifest.parent.mkdir(parents=True, exist_ok=True)
        with manifest.open("a", encoding="utf-8") as fh:
            fh.write(
                json.dumps(
                    {"uid": uid, "payee_code": raw["payee_code"], "gold": gold, "batch": batch_date}
                )
                + "\n"
            )
        return uid
