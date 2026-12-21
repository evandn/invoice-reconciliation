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
# differs in content always gets a human, no assumptions; v10: a window that
# fully contains the alias as a contiguous run scores as an exact match —
# 'Secure-A-Door to', 'R&H Mechanical, 1711' are complete vendor matches, not
# near-misses dragged down by a trailing address/sentence word; v11: scan
# corroboration re-OCRs the matched box at region fidelity before the
# single-source cap (a total the coarse full-page pass missed, or an id it
# split, is confirmed there); a native vendor match maps to the verified band;
# the 'due' terms label no longer vetoes an explicitly-labeled invoice date;
# the not-found vendor hint is narrowed to the name's own column; v12: OCR
# corroboration weights the engines by confidence — a near-certain primary read
# of the ledger's own value stands over a lower-confidence dissent from the
# weaker engine ('$045801'/'1N274592'), only an unsure primary stays a review);
# v13: ordinal-day dates parse ('May 19th 2026' → the ledger date, #26-1196),
# and a date value can never be assigned as the invoice number — a neighbouring
# 'Invoice Date' column no longer outscores the real id (#PM97974 shows the
# printed 'PM64641', not '5/1/2026'); v14: the amount equality guard — an
# unlabeled hit equal to the ledger sum no longer verifies when a labeled
# total contradicts it (HGR 595-keying class), subset reconciliation sits
# below the verified band as reviewer evidence (ADR 0018), 'Sub-Total' folds
# into the anti list, label-left takes precedence over label-above, and OCR
# corroboration never lifts a verdict above its semantic cap; v15: the
# arithmetic-role blind assigner (ADR 0019) — step 1 compares the ledger Σ to
# the document's assigned amount due, confidently different totals are
# verified mismatches with subset framing as evidence, a Σ printing as any
# non-summand value surfaces both, and phantom qty+rate token joins are
# no longer amount candidates; v16: under a weak assignment, a Σ printing as
# a non-summand value surfaces the likeliest total instead of a "pays N of M
# lines" subset match (Graves 812503).
ARTIFACT_VERSION = 16


class ArtifactStore:
    def __init__(self, root: Path) -> None:
        self.root = root

    def _path(self, kind: str, batch: str, entity: str, sha: str) -> Path:
        return self.root / batch / entity / f"{sha}.{kind}.json"

    def save_result(self, batch: str, entity: str, sha: str, result: GroupResult) -> None:
        path = self._path("result", batch, entity, sha)
        payload = asdict(result) | {"_artifact_version": ARTIFACT_VERSION}
        atomic_write_text(path, json.dumps(payload, indent=1, default=_encode))

    def load_result_raw(
        self, batch: str, entity: str, sha: str, group_id: str | None = None
    ) -> dict[str, Any] | None:
        """The stored result for this PDF. With ``group_id``, only if it was
        verified *for that group* — a PDF can move to another record between
        runs (a content-matched swap, ADR 0020); then it re-verifies."""
        path = self._path("result", batch, entity, sha)
        if not path.exists():
            return None
        data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        if data.get("_artifact_version") != ARTIFACT_VERSION:
            return None  # stale semantics — caller re-verifies
        if group_id is not None and data.get("group_id") != group_id:
            return None
        return data


    # -- tier-3 content pairs (ADR 0020) ------------------------------------
    # One file per folder. The fingerprint covers the leftover records and
    # PDFs (and ARTIFACT_VERSION), so a changed folder recomputes.

    def _content_pairs_path(self, batch: str, entity: str) -> Path:
        return self.root / batch / entity / "content-pairs.json"

    def save_content_pairs(
        self, batch: str, entity: str, fingerprint: str, pairs: dict[str, str]
    ) -> None:
        payload = {"fingerprint": fingerprint, "pairs": pairs}
        atomic_write_text(self._content_pairs_path(batch, entity), json.dumps(payload, indent=1))

    def load_content_pairs(
        self, batch: str, entity: str, fingerprint: str
    ) -> dict[str, str] | None:
        path = self._content_pairs_path(batch, entity)
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("fingerprint") != fingerprint:
            return None  # the folder changed since — recompute
        pairs: dict[str, str] = data.get("pairs", {})
        return pairs


def _encode(value: object) -> str:
    if isinstance(value, Decimal):
        return str(value)  # amounts serialize as strings (§2)
    raise TypeError(f"unserializable: {type(value)}")
