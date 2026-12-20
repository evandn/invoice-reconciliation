"""M5 — headless end-to-end run (spec §4 Stage 8, §5).

Preflight → verify every paired group (digital native path, scan/garbled OCR
path) → persist per-group artifacts keyed (batch, entity, pdf_sha256) →
per-batch CSV report + JSON summary. Resumable: a group whose artifact exists
is never re-extracted (§5.3). Fully local — zero egress (§5.1, T28).
"""

from __future__ import annotations

import csv
import dataclasses
import json
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .artifacts import ArtifactStore
from .contentpair import resolve_content_pairs
from .dupstore import DuplicateStore
from .extract import extract_native, pdf_sha256
from .invmatch import confirms_full_id
from .ocrcache import OcrCache, OcrReader
from .ledger import FolderLedger, load_folder_ledger
from .pairing import PairingReport, build_groups, pair_folder
from .preflight import record_duplicates
from .render import RenderCache
from .routing import classify_pdf
from .scanverify import verify_scanned_group
from .templates import TemplateStore
from .tokens import Token
from .vendor import alias_variants, unique_lead_aliases
from .verify import GroupResult, verify_group
from .zipwalk import scan_batch


class _LazyReader:
    """Instantiates the OCR engine only on a cache miss — a fully cached run
    never loads models."""

    def __init__(self, source: str) -> None:
        self.source = source
        self._reader: OcrReader | None = None

    def read_page(
        self, png: bytes, page: int, region: tuple[int, int, int, int] | None = None
    ) -> tuple[Token, ...]:
        if self._reader is None:
            from .ocr import RapidOcrReader, TesseractReader

            self._reader = RapidOcrReader() if self.source == "rapidocr" else TesseractReader()
        return self._reader.read_page(png, page, region)


@dataclass
class RunSummary:
    batches: int = 0
    folders: int = 0
    groups: int = 0
    verified: int = 0
    verified_mismatch: int = 0
    couldnt_verify: int = 0
    unmatched_pdfs: int = 0  # PDFs with no ledger group (ADR 0020: surfaced, not blocking)
    unpaired_groups: int = 0  # groups with no PDF, or not verifiable (rows disagree)
    duplicate_flags: int = 0
    resumed: int = 0  # groups skipped because their artifact already existed
    mismatched_groups: list[str] = field(default_factory=list)


def build_alias_registry(ledgers: "list[Any]") -> dict[str, frozenset[str]]:
    """Per-payee alias sets from every ledger row, plus standalone wordmark
    leads where the lead token is unique to one code (RUBICON, ABM — §A.5)."""
    aliases: dict[str, set[str]] = {}
    for ledger in ledgers:
        for row in ledger.rows:
            aliases.setdefault(row.payee_code, set()).update(alias_variants(row.vendor))
    for code, extras in unique_lead_aliases(aliases).items():
        aliases[code] |= extras
    return {code: frozenset(values) for code, values in aliases.items()}


def ensure_supplemental_ocr(
    pdf_bytes: bytes,
    sha: str,
    render_cache: RenderCache,
    ocr_cache: OcrCache,
    reader: "OcrReader | _LazyReader",
) -> None:
    """Precompute full-page OCR of every page (ADR 0016), so the viewer's
    supplemental text layer — logos, images with text, handwriting, scans —
    is instant. Runs once per (pdf, page): a page whose tokens are already
    cached skips even the render. Called by the review server's background
    jobs (the only surface with a viewer); the headless CLI run stays lean."""
    import pymupdf

    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:  # type: ignore[no-untyped-call]
        page_count = doc.page_count
    for page in range(1, page_count + 1):
        if ocr_cache.cached(sha=sha, page=page, source=reader.source):
            continue
        png = render_cache.page_png(pdf_bytes, sha, page)
        ocr_cache.read_page(reader, png, sha=sha, page=page)


def verify_paired_group(
    *,
    batch: str,
    entity: str,
    pdf_member: str,
    invoice_no_raw: str,
    group: Any,
    pdf_bytes: bytes,
    sha: str,
    aliases: frozenset[str],
    templates: TemplateStore,
    render_cache: RenderCache,
    ocr_cache: OcrCache,
    readers: tuple[Any, Any],
    pairing_tier: str = "exact",
) -> GroupResult:
    """Route one paired group through the digital or scan verification path —
    the single entry point shared by the CLI run and the review server.

    A ``guess``-tier pairing (ADR 0020) is only as good as the PDF's own
    number: unless the full ledger id is printed, the group can never be
    ``verified`` — a human confirms the file."""
    result = _verify_routed(
        batch=batch,
        entity=entity,
        pdf_member=pdf_member,
        invoice_no_raw=invoice_no_raw,
        group=group,
        pdf_bytes=pdf_bytes,
        sha=sha,
        aliases=aliases,
        templates=templates,
        render_cache=render_cache,
        ocr_cache=ocr_cache,
        readers=readers,
    )
    if pairing_tier != "guess":
        return result
    number = result.verdicts["invoice_no"]
    confirmed = confirms_full_id(number.verdict, number.detail)
    evidence = {**result.evidence, "pairing_tier": "guess", "guess_confirmed": confirmed}
    triage = result.triage
    if not confirmed and triage == "verified":
        triage = "couldnt-verify"
    return dataclasses.replace(result, evidence=evidence, triage=triage)


def pair_with_content(
    ledger: FolderLedger,
    *,
    artifacts: ArtifactStore,
    aliases: dict[str, frozenset[str]],
    templates: TemplateStore,
    render_cache: RenderCache,
    ocr_cache: OcrCache,
    readers: tuple[Any, Any],
) -> PairingReport:
    """Tiers 1–2 by file name, then tier 3 by content (ADR 0020): a leftover
    record and a leftover PDF pair when the PDF prints the full id and the
    amount or vendor agrees. Stored per folder, so a resumed run re-reads
    nothing; accepted pairs' results are stored like any other."""
    report = pair_folder(ledger)
    groups = build_groups(ledger)

    def verify(gid: str, member: str, pdf_bytes: bytes, sha: str) -> GroupResult:
        group = groups[gid]
        return verify_paired_group(
            batch=report.batch,
            entity=report.entity,
            pdf_member=member,
            invoice_no_raw=gid,
            group=group,
            pdf_bytes=pdf_bytes,
            sha=sha,
            aliases=aliases.get(group.payee_code, frozenset()),
            templates=templates,
            render_cache=render_cache,
            ocr_cache=ocr_cache,
            readers=readers,
            pairing_tier="guess",
        )

    with zipfile.ZipFile(ledger.folder.zip_path) as zf:
        pairs = resolve_content_pairs(report, groups, zf, artifacts, verify)
    return pair_folder(ledger, pairs) if pairs else report


def _verify_routed(
    *,
    batch: str,
    entity: str,
    pdf_member: str,
    invoice_no_raw: str,
    group: Any,
    pdf_bytes: bytes,
    sha: str,
    aliases: frozenset[str],
    templates: TemplateStore,
    render_cache: RenderCache,
    ocr_cache: OcrCache,
    readers: tuple[Any, Any],
) -> GroupResult:
    gid = f"{batch}/{entity}/{invoice_no_raw}"
    payee_aliases = aliases | templates.aliases_for(group.payee_code)
    route = classify_pdf(pdf_bytes)
    if route.route == "digital":
        return verify_group(
            group_id=gid,
            group=group,
            pdf=pdf_member,
            extraction=extract_native(pdf_bytes),
            aliases=payee_aliases,
            vendor_ocr=_vendor_ocr_fn(pdf_bytes, sha, render_cache, ocr_cache, readers[0]),
        )
    return verify_scanned_group(
        group_id=gid,
        group=group,
        pdf=pdf_member,
        pdf_bytes=pdf_bytes,
        route=route,
        aliases=payee_aliases,
        render_cache=render_cache,
        ocr_cache=ocr_cache,
        readers=readers,
    )


def run_headless(
    zip_paths: list[Path], out_dir: Path, cache_dir: Path | None = None
) -> RunSummary:
    cache_root = cache_dir or out_dir / "cache"
    render_cache = RenderCache(cache_root / "renders", dpi=200)
    ocr_cache = OcrCache(cache_root / "ocr")
    artifacts = ArtifactStore(out_dir / "artifacts")
    store = DuplicateStore(out_dir / "state" / "duplicates.json")
    templates = TemplateStore(out_dir / "templates")
    readers = (_LazyReader("rapidocr"), _LazyReader("tesseract"))
    summary = RunSummary()

    batches = sorted(
        (scan_batch(p) for p in zip_paths), key=lambda b: (b.batch_date[4:], b.batch_date[:4])
    )
    ledgers = {
        (batch.batch_date, folder.folder): load_folder_ledger(folder)
        for batch in batches
        for folder in batch.folders
    }
    aliases = build_alias_registry(list(ledgers.values()))

    (out_dir / "report").mkdir(parents=True, exist_ok=True)
    for batch in batches:
        summary.batches += 1
        rows: list[dict[str, Any]] = []
        for folder in batch.folders:
            summary.folders += 1
            ledger = ledgers[(batch.batch_date, folder.folder)]
            report = pair_with_content(
                ledger,
                artifacts=artifacts,
                aliases=aliases,
                templates=templates,
                render_cache=render_cache,
                ocr_cache=ocr_cache,
                readers=readers,
            )
            duplicate_flags = record_duplicates(report, store)
            summary.duplicate_flags += len(duplicate_flags)
            # ADR 0020: pre-flight problems are reported per item; every
            # verifiable group still verifies.
            for problem in report.hard_failures:
                rows.append(
                    {
                        "group_id": f"{report.batch}/{report.entity}",
                        "triage": "PREFLIGHT",
                        "detail": problem,
                    }
                )
            for orphan in report.orphan_pdfs:
                summary.unmatched_pdfs += 1
                rows.append(
                    {
                        "group_id": f"{report.batch}/{report.entity}",
                        "pdf": orphan,
                        "triage": "UNMATCHED-PDF",
                        "detail": "PDF has no matching ledger group",
                    }
                )
            groups = build_groups(ledger)
            with zipfile.ZipFile(folder.zip_path) as zf:
                for pairing in report.groups:
                    if not pairing.verifiable:
                        summary.unpaired_groups += 1
                        if pairing.invoice_no_raw in report.orphan_groups:
                            triage, detail = "NO-PDF", "no matching PDF"
                        elif pairing.pdf is None:
                            triage, detail = "MULTIPLE-PDFS", "several PDFs match this record"
                        else:
                            triage = "NOT-VERIFIED"
                            detail = "ledger rows disagree on vendor, payee or date"
                        rows.append(
                            {
                                "group_id": f"{report.batch}/{report.entity}/"
                                f"{pairing.invoice_no_raw}",
                                "payee_code": pairing.payee_code,
                                "invoice_no": pairing.invoice_no_raw,
                                "pdf": pairing.pdf or "",
                                "expected_total": str(pairing.expected_total),
                                "triage": triage,
                                "detail": detail,
                            }
                        )
                        continue
                    assert pairing.pdf is not None
                    summary.groups += 1
                    pdf_bytes = zf.read(pairing.pdf)
                    sha = pdf_sha256(pdf_bytes)
                    cached = artifacts.load_result_raw(
                        report.batch,
                        report.entity,
                        sha,
                        f"{report.batch}/{report.entity}/{pairing.invoice_no_raw}",
                    )
                    if cached is not None:
                        summary.resumed += 1
                        rows.append(_report_row_from_raw(cached))
                        _count_triage(summary, str(cached["triage"]), str(cached["group_id"]))
                        continue
                    group = groups[pairing.invoice_no_raw]
                    # Template knowledge enters as priors, never overrides
                    # (§10): extra aliases and the deep-tier convention.
                    result = verify_paired_group(
                        batch=report.batch,
                        entity=report.entity,
                        pdf_member=pairing.pdf,
                        invoice_no_raw=pairing.invoice_no_raw,
                        group=group,
                        pdf_bytes=pdf_bytes,
                        sha=sha,
                        aliases=aliases[group.payee_code],
                        templates=templates,
                        render_cache=render_cache,
                        ocr_cache=ocr_cache,
                        readers=readers,
                        pairing_tier=pairing.tier,
                    )
                    artifacts.save_result(report.batch, report.entity, sha, result)
                    if result.triage == "verified":
                        templates.record_verified(
                            group.payee_code,
                            vendor_ledger_name=group.vendor,
                            subset_billing=result.amount_ladder_step == 2,
                        )
                    rows.append(_report_row(result))
                    _count_triage(summary, result.triage, result.group_id)
        _write_batch_csv(out_dir / "report" / f"{batch.batch_date}.csv", rows)

    store.save()
    (out_dir / "summary.json").write_text(
        json.dumps(
            {k: v for k, v in summary.__dict__.items()},
            indent=1,
        ),
        encoding="utf-8",
    )
    return summary


def _vendor_ocr_fn(
    pdf_bytes: bytes,
    sha: str,
    render_cache: RenderCache,
    ocr_cache: OcrCache,
    reader: OcrReader,
) -> Any:
    def run() -> tuple[Token, ...]:
        png = render_cache.page_png(pdf_bytes, sha, page=1)
        return ocr_cache.read_page(reader, png, sha=sha, page=1, region=(0, 0, 1000, 300))

    return run


def _count_triage(summary: RunSummary, triage: str, group_id: str) -> None:
    if triage == "verified":
        summary.verified += 1
    elif triage == "verified-mismatch":
        summary.verified_mismatch += 1
        summary.mismatched_groups.append(group_id)
    else:
        summary.couldnt_verify += 1


_CSV_FIELDS = [
    "group_id", "payee_code", "vendor", "invoice_no", "pdf", "route",
    "expected_total", "amount", "ladder_step", "invoice_no_verdict", "tier",
    "date", "vendor_verdict", "triage", "detail",
]


def _report_row(result: GroupResult) -> dict[str, Any]:
    return {
        "group_id": result.group_id,
        "payee_code": result.payee_code,
        "vendor": result.vendor,
        "invoice_no": result.invoice_no_raw,
        "pdf": result.pdf,
        "route": result.route,
        "expected_total": str(result.expected_total),
        "amount": result.verdicts["amount"].verdict,
        "ladder_step": result.amount_ladder_step,
        "invoice_no_verdict": result.verdicts["invoice_no"].verdict,
        "tier": result.verdicts["invoice_no"].detail,
        "date": result.verdicts["date"].verdict,
        "vendor_verdict": result.verdicts["vendor"].verdict,
        "triage": result.triage,
        "detail": result.verdicts["amount"].detail,
    }


def _report_row_from_raw(raw: dict[str, Any]) -> dict[str, Any]:
    verdicts = raw["verdicts"]
    return {
        "group_id": raw["group_id"],
        "payee_code": raw["payee_code"],
        "vendor": raw["vendor"],
        "invoice_no": raw["invoice_no_raw"],
        "pdf": raw["pdf"],
        "route": raw["route"],
        "expected_total": raw["expected_total"],
        "amount": verdicts["amount"]["verdict"],
        "ladder_step": raw["amount_ladder_step"],
        "invoice_no_verdict": verdicts["invoice_no"]["verdict"],
        "tier": verdicts["invoice_no"]["detail"],
        "date": verdicts["date"]["verdict"],
        "vendor_verdict": verdicts["vendor"]["verdict"],
        "triage": raw["triage"],
        "detail": verdicts["amount"]["detail"],
    }


def _write_batch_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=_CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
