"""M7 — confidence calibration report over run artifacts (§8).

Buckets per-field confidences into the §8 bands × verdicts. Human decisions
from the audit log join as outcome labels where they exist — the raw material
for a calibrated learned score once §11 data accumulates.
"""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

BANDS = [(0.90, "verified(≥0.90)"), (0.60, "light-review(0.60–0.90)"), (0.0, "no(<0.60)")]


def _band(confidence: float) -> str:
    for floor, name in BANDS:
        if confidence >= floor:
            return name
    return BANDS[-1][1]


def calibration_rows(out_dir: Path) -> list[dict[str, Any]]:
    counts: Counter[tuple[str, str, str]] = Counter()
    for path in (out_dir / "artifacts").rglob("*.result.json"):
        raw = json.loads(path.read_text(encoding="utf-8"))
        for field_name, verdict in raw["verdicts"].items():
            counts[(field_name, _band(float(verdict["confidence"])), str(verdict["verdict"]))] += 1
    decided: Counter[str] = Counter()
    audit_path = out_dir / "audit.jsonl"
    if audit_path.exists():
        for line in audit_path.read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            decided[str(record["action"])] += 1
    rows = [
        {"field": f, "band": band, "verdict": verdict, "count": n}
        for (f, band, verdict), n in sorted(counts.items())
    ]
    rows.append({"field": "-", "band": "-", "verdict": "human decisions", "count": sum(decided.values())})
    return rows


def write_calibration_report(out_dir: Path, report_path: Path) -> None:
    rows = calibration_rows(out_dir)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["field", "band", "verdict", "count"])
        writer.writeheader()
        writer.writerows(rows)
