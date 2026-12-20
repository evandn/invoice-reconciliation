"""Tier 3 — guessed PDFs, found by their content (ADR 0020).

File names pair every corpus record (tiers 1–2, :mod:`.pairing`). When they
don't — AP dropped the id's letters (`IN50410` → `…Acme50410.pdf`), made a
typo, or swapped two files — the PDFs themselves can still say which record
they belong to. Only what tiers 1–2 left unmatched on *both* sides is tried, so
a file-name pairing is never second-guessed here.

A leftover record and a leftover PDF pair when verifying them together shows:

* the PDF prints the record's **full** invoice number, at an invoice-number
  tier that keeps its letters (:func:`.invmatch.confirms_full_id`), and
* the **amount or the vendor** agrees too — the id alone could be a mention;

and the pairing is **one-to-one**: no other leftover PDF passes for the record
and no other leftover record passes for the PDF. Ids shorter than four
characters are never tried (`92` turns up in addresses and quantities).

Reading PDFs needs the verification stack, so this runs where PDFs are read —
the background job and the headless run — and the result is stored per folder.
:func:`.pairing.pair_folder` applies a stored result like any other tier.
"""

from __future__ import annotations

import hashlib
import json
import re
import traceback
import zipfile
from pathlib import Path
from typing import Callable

from .artifacts import ARTIFACT_VERSION, ArtifactStore
from .extract import pdf_sha256
from .invmatch import confirms_full_id, unicode_fold
from .pairing import InvoiceGroup, PairingReport
from .verify import GroupResult

MIN_ID_LEN = 4
# Each leftover record × leftover PDF is one verification. A folder this far
# off is a structural mess for a human, not something to brute-force.
MAX_CHECKS = 400

_FOLD_RE = re.compile(r"[\s\-_/.,;:#]+")

Verify = Callable[[str, str, bytes, str], GroupResult]  # gid, member, bytes, sha


def _long_enough(invoice_no: str) -> bool:
    return len(_FOLD_RE.sub("", unicode_fold(invoice_no))) >= MIN_ID_LEN


def leftovers(
    report: PairingReport, groups: dict[str, InvoiceGroup]
) -> tuple[list[str], list[str]]:
    """Records and PDFs tier 3 may try: records with no PDF whose rows agree
    (others can't be verified anyway) and long-enough ids; unmatched PDFs."""
    gids = [
        gid
        for gid in report.orphan_groups
        if groups[gid].homogeneity_ok and _long_enough(gid)
    ]
    return gids, list(report.orphan_pdfs)


def fingerprint(
    report: PairingReport, groups: dict[str, InvoiceGroup], zf: zipfile.ZipFile
) -> str | None:
    """Identity of a folder's leftovers, or None when there is nothing to try."""
    gids, pdfs = leftovers(report, groups)
    if not gids or not pdfs:
        return None
    payload = {
        "v": ARTIFACT_VERSION,
        "records": sorted([gid, str(groups[gid].expected_total)] for gid in gids),
        "pdfs": sorted([pdf, zf.getinfo(pdf).CRC] for pdf in pdfs),
    }
    return hashlib.sha256(json.dumps(payload).encode()).hexdigest()


def accepts(result: GroupResult) -> bool:
    """The PDF prints the full id, and the amount or the vendor agrees."""
    number = result.verdicts["invoice_no"]
    if not confirms_full_id(number.verdict, number.detail):
        return False
    return (
        result.verdicts["amount"].verdict == "match"
        or result.verdicts["vendor"].verdict == "match"
    )


def find_content_pairs(
    report: PairingReport,
    groups: dict[str, InvoiceGroup],
    zf: zipfile.ZipFile,
    verify: Verify,
) -> dict[str, tuple[str, str, GroupResult]]:
    """``{record: (pdf, sha, result)}`` for every one-to-one content match."""
    gids, pdfs = leftovers(report, groups)
    if not gids or not pdfs or len(gids) * len(pdfs) > MAX_CHECKS:
        return {}
    passing: dict[str, list[tuple[str, str, GroupResult]]] = {gid: [] for gid in gids}
    for pdf in pdfs:
        # A stray PDF that can't be read must never fail the batch: it simply
        # pairs with nothing and stays listed for a human.
        try:
            pdf_bytes = zf.read(pdf)
            sha = pdf_sha256(pdf_bytes)
            for gid in gids:
                result = verify(gid, pdf, pdf_bytes, sha)
                if accepts(result):
                    passing[gid].append((pdf, sha, result))
        except Exception:  # noqa: BLE001 — logged, folder continues
            traceback.print_exc()
            for hits in passing.values():
                hits[:] = [h for h in hits if h[0] != pdf]
    claims: dict[str, int] = {}
    for hits in passing.values():
        for pdf, _, _ in hits:
            claims[pdf] = claims.get(pdf, 0) + 1
    return {
        gid: hits[0]
        for gid, hits in passing.items()
        if len(hits) == 1 and claims[hits[0][0]] == 1
    }


def resolve_content_pairs(
    report: PairingReport,
    groups: dict[str, InvoiceGroup],
    zf: zipfile.ZipFile,
    artifacts: ArtifactStore,
    verify: Verify,
) -> dict[str, str]:
    """``{record: pdf}`` for a folder: stored when its leftovers are unchanged,
    computed (and stored, with each accepted result) otherwise."""
    key = fingerprint(report, groups, zf)
    if key is None:
        return {}
    stored = artifacts.load_content_pairs(report.batch, report.entity, key)
    if stored is not None:
        return stored
    found = find_content_pairs(report, groups, zf, verify)
    for pdf, sha, result in found.values():
        artifacts.save_result(report.batch, report.entity, sha, result)
    pairs = {gid: pdf for gid, (pdf, _, _) in found.items()}
    artifacts.save_content_pairs(report.batch, report.entity, key, pairs)
    return pairs


def stored_content_pairs(
    report: PairingReport,
    groups: dict[str, InvoiceGroup],
    zip_path: Path,
    artifacts: ArtifactStore,
) -> dict[str, str]:
    """The stored result only, never computed — for read-only views."""
    gids, pdfs = leftovers(report, groups)
    if not gids or not pdfs:
        return {}
    with zipfile.ZipFile(zip_path) as zf:
        key = fingerprint(report, groups, zf)
    if key is None:
        return {}
    return artifacts.load_content_pairs(report.batch, report.entity, key) or {}
