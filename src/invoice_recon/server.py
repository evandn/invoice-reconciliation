"""M6 — review API (FastAPI, ADR 0009). Stage 7 backend (spec §4).

Serves pipeline artifacts, ledger rows, PDF bytes, and page renders to the
review UI; records decisions in the append-only audit log and exports
corrected workbooks through the §9 write-back. Local-first — bind loopback.
"""

from __future__ import annotations

import datetime as dt
import json
import zipfile
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .audit import AuditLog
from .dataset import DatasetStore
from .extract import pdf_sha256
from .fsatomic import atomic_write_text
from .ledger import FolderLedger, LedgerRow, load_folder_ledger
from .pairing import pair_folder, report_to_dict
from .render import RenderCache
from .templates import TemplateStore
from .writeback import Correction, write_corrections
from .zipwalk import Batch, scan_batch

_FIELD_COLUMNS = {"amount": "Amount", "date": "Invoice Date", "invoice_no": "Invoice #"}


class DecisionIn(BaseModel):
    group_id: str
    field: str  # amount | date | invoice_no | vendor | group (bulk)
    action: str  # keep_excel | use_pdf | edit
    new_value: str | None = None
    who: str


class BulkApproveIn(BaseModel):
    batch: str
    triage: str
    who: str


class ExportIn(BaseModel):
    who: str


class ReviewState:
    def __init__(self, zip_paths: list[Path], out_dir: Path, cache_dir: Path | None) -> None:
        self.out_dir = out_dir
        self.batches: dict[str, Batch] = {}
        for path in zip_paths:
            batch = scan_batch(path)
            self.batches[batch.batch_date] = batch
        self.render_cache = RenderCache((cache_dir or out_dir / "cache") / "renders", dpi=200)
        self.audit = AuditLog(out_dir / "audit.jsonl")
        self.templates = TemplateStore(out_dir / "templates")
        self.dataset = DatasetStore(out_dir / "dataset")
        self._decisions_path = out_dir / "state" / "decisions.json"
        self.decisions: list[dict[str, Any]] = (
            json.loads(self._decisions_path.read_text(encoding="utf-8"))
            if self._decisions_path.exists()
            else []
        )
        self._ledgers: dict[tuple[str, str], FolderLedger] = {}
        self._ocr_bits: tuple[Any, Any] | None = None

    def save_decisions(self) -> None:
        atomic_write_text(self._decisions_path, json.dumps(self.decisions, indent=1))

    def ledger(self, batch: str, entity: str) -> FolderLedger:
        key = (batch, entity)
        if key not in self._ledgers:
            folder = next(
                (f for f in self._require_batch(batch).folders if f.entity == entity), None
            )
            if folder is None:
                raise HTTPException(404, f"no folder {entity} in batch {batch}")
            self._ledgers[key] = load_folder_ledger(folder)
        return self._ledgers[key]

    def _require_batch(self, batch: str) -> Batch:
        if batch not in self.batches:
            raise HTTPException(404, f"unknown batch {batch}")
        return self.batches[batch]

    def results(self, batch: str) -> list[dict[str, Any]]:
        root = self.out_dir / "artifacts" / batch
        if not root.is_dir():
            raise HTTPException(
                409, f"no artifacts for batch {batch} — run `invoice-recon run` first"
            )
        raws = [
            json.loads(path.read_text(encoding="utf-8"))
            for path in sorted(root.rglob("*.result.json"))
        ]
        return sorted(raws, key=lambda r: str(r["group_id"]))

    def result(self, group_id: str) -> dict[str, Any]:
        batch = group_id.split("/", 1)[0]
        for raw in self.results(batch):
            if raw["group_id"] == group_id:
                return raw
        raise HTTPException(404, f"unknown group {group_id}")

    def pdf_bytes(self, batch: str, member: str) -> bytes:
        b = self._require_batch(batch)
        allowed = {pdf for folder in b.folders for pdf in folder.pdf_names}
        if member not in allowed:
            raise HTTPException(404, f"{member} is not a PDF of batch {batch}")
        with zipfile.ZipFile(b.zip_path) as zf:
            return zf.read(member)

    def all_tokens(self, pdf_data: bytes) -> "tuple[Any, ...]":
        from .extract import extract_native
        from .ocrcache import OcrCache
        from .pipeline import _LazyReader
        from .routing import classify_pdf
        from .scanverify import ocr_extraction

        route = classify_pdf(pdf_data)
        if route.route == "digital":
            extraction = extract_native(pdf_data)
        else:
            if self._ocr_bits is None:
                self._ocr_bits = (
                    OcrCache(self.render_cache.root.parent / "ocr"),
                    _LazyReader("rapidocr"),
                )
            ocr_cache, reader = self._ocr_bits
            extraction = ocr_extraction(
                pdf_data, pdf_sha256(pdf_data), route, self.render_cache, ocr_cache, reader
            )
        return tuple(t for p in extraction.pages for t in p.tokens)


def _row_payload(row: LedgerRow) -> dict[str, Any]:
    return {
        "workbook": row.workbook,
        "row_idx": row.row_idx,
        "invoice_no_raw": row.invoice_no_raw,
        "amount": str(row.amount),
        "invoice_date": row.invoice_date.isoformat(),
        "vendor": row.vendor,
        "payee_code": row.payee_code,
        "property": row.property_,
        "expense_account": row.expense_account,
        "city": row.city,
        "st": row.st,
        "location": row.location,
    }


def _typed_new_value(field: str, raw: str) -> Any:
    try:
        if field == "amount":
            return Decimal(raw)
        if field == "date":
            return dt.date.fromisoformat(raw)
    except (InvalidOperation, ValueError) as exc:
        raise HTTPException(422, f"bad {field} value {raw!r}: {exc}") from exc
    return raw


def _old_typed(field: str, row: LedgerRow) -> Any:
    if field == "amount":
        return row.amount
    if field == "date":
        return row.invoice_date
    return row.invoice_no_raw


def create_app(
    *, zip_paths: list[Path], out_dir: Path, cache_dir: Path | None = None
) -> FastAPI:
    state = ReviewState(zip_paths, out_dir, cache_dir)
    app = FastAPI(title="invoice-recon review")

    @app.get("/api/batches")
    def batches() -> list[dict[str, Any]]:
        payload = []
        for batch_date, batch in sorted(state.batches.items()):
            counts = {"verified": 0, "verified-mismatch": 0, "couldnt-verify": 0}
            groups = 0
            try:
                for raw in state.results(batch_date):
                    groups += 1
                    counts[str(raw["triage"])] += 1
            except HTTPException:
                pass  # not yet run — surface zeros, the UI shows a hint
            payload.append(
                {
                    "batch": batch_date,
                    "entities": sorted(f.entity for f in batch.folders),
                    "groups": groups,
                    "verified": counts["verified"],
                    "verified_mismatch": counts["verified-mismatch"],
                    "couldnt_verify": counts["couldnt-verify"],
                    "warnings": [w.message for w in batch.warnings],
                }
            )
        return payload

    @app.get("/api/preflight/{batch}")
    def preflight(batch: str) -> dict[str, Any]:
        b = state._require_batch(batch)
        folders = []
        for folder in b.folders:
            report = pair_folder(state.ledger(batch, folder.entity))
            folders.append(report_to_dict(report) | {"blocking": report.blocking})
        return {"batch": batch, "folders": folders}

    @app.get("/api/groups/{batch}")
    def groups(batch: str) -> list[dict[str, Any]]:
        return state.results(batch)

    @app.get("/api/rows/{batch}/{entity}")
    def rows(batch: str, entity: str) -> list[dict[str, Any]]:
        return [_row_payload(row) for row in state.ledger(batch, entity).rows]

    @app.get("/api/pdf")
    def pdf(batch: str, member: str) -> Response:
        return Response(state.pdf_bytes(batch, member), media_type="application/pdf")

    @app.get("/api/render")
    def render(batch: str, member: str, page: int = 1) -> Response:
        data = state.pdf_bytes(batch, member)
        png = state.render_cache.page_png(data, pdf_sha256(data), page)
        return Response(png, media_type="image/png")

    @app.get("/api/tokens")
    def tokens(batch: str, member: str) -> list[dict[str, Any]]:
        """Every text token with its 0–1000 box — powers the selectable text
        layer over the viewer (native text on digital PDFs, OCR tokens on
        scans, so scanned invoices are copyable too)."""
        data = state.pdf_bytes(batch, member)
        return [
            {"text": t.text, "page": t.page, "bbox": list(t.bbox)}
            for t in state.all_tokens(data)
        ]

    @app.post("/api/decision")
    def decision(body: DecisionIn) -> dict[str, Any]:
        result = state.result(body.group_id)  # 404s on unknown group
        if body.action in ("use_pdf", "edit") and body.field in _FIELD_COLUMNS:
            if body.new_value is None:
                raise HTTPException(422, f"{body.action} needs new_value")
            _typed_new_value(body.field, body.new_value)  # validate early
        record = {
            "group_id": body.group_id,
            "field": body.field,
            "action": body.action,
            "new_value": body.new_value,
            "who": body.who,
            "ts": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        }
        state.decisions = [
            d
            for d in state.decisions
            if not (d["group_id"] == body.group_id and d["field"] == body.field)
        ] + [record]
        state.save_decisions()
        state.audit.append(
            who=body.who,
            group_id=body.group_id,
            field=body.field,
            action=body.action,
            old=str(result["verdicts"].get(body.field, {}).get("detail", "")),
            new=body.new_value or "",
            evidence_ref=f"artifacts/{body.group_id}",
        )
        # Each human decision updates three things at once (§11): the
        # corrections state (exported to Excel), the vendor template, and the
        # training dataset.
        if body.field == "vendor" and body.action in ("use_pdf", "edit") and body.new_value:
            state.templates.confirm_alias(str(result["payee_code"]), body.new_value)
        # Approving an AP-decoration invoice-# match teaches the template the
        # vendor's convention — later ones verify silently (§10).
        invoice_verdict = result["verdicts"].get("invoice_no", {})
        if (
            body.field == "invoice_no"
            and body.action == "keep_excel"
            and invoice_verdict.get("verdict") == "match"
            and invoice_verdict.get("detail") in ("punct", "paren-n", "dash-n")
        ):
            state.templates.confirm_deep_id_tier(str(result["payee_code"]))
        batch, entity, _ = body.group_id.split("/", 2)
        pdf_bytes = state.pdf_bytes(batch, str(result["pdf"]))
        state.dataset.record(
            result=result,
            sha=pdf_sha256(pdf_bytes),
            entity=entity,
            batch_date=batch,
            gold=True,
            correction=(
                {"field": body.field, "pre": "", "post": body.new_value}
                if body.new_value
                else None
            ),
        )
        return {"ok": True}

    @app.get("/api/decisions")
    def decisions() -> list[dict[str, Any]]:
        return state.decisions

    @app.get("/api/audit")
    def audit() -> list[dict[str, Any]]:
        return state.audit.records()

    @app.get("/api/bulk-approve/{batch}")
    def bulk_preview(batch: str, triage: str = "verified") -> dict[str, Any]:
        matching = [r for r in state.results(batch) if r["triage"] == triage]
        total = sum((Decimal(str(r["expected_total"])) for r in matching), Decimal(0))
        return {"count": len(matching), "total": str(total)}

    @app.post("/api/bulk-approve")
    def bulk_approve(body: BulkApproveIn) -> dict[str, Any]:
        matching = [r for r in state.results(body.batch) if r["triage"] == body.triage]
        for raw in matching:
            state.audit.append(
                who=body.who,
                group_id=str(raw["group_id"]),
                field="group",
                action="bulk_approve",
                old=str(raw["triage"]),
                new="approved",
                evidence_ref=f"artifacts/{raw['group_id']}",
            )
        total = sum((Decimal(str(r["expected_total"])) for r in matching), Decimal(0))
        return {"approved": len(matching), "total": str(total)}

    @app.post("/api/export")
    def export(body: ExportIn) -> dict[str, Any]:
        corrections: dict[tuple[str, str, str], list[Correction]] = {}
        for d in state.decisions:
            if d["action"] not in ("use_pdf", "edit") or d["field"] not in _FIELD_COLUMNS:
                continue
            batch, entity, invoice_no = str(d["group_id"]).split("/", 2)
            ledger = state.ledger(batch, entity)
            group_rows = [r for r in ledger.rows if r.invoice_no_raw == invoice_no]
            for row in group_rows:
                corrections.setdefault((batch, entity, row.workbook), []).append(
                    Correction(
                        row_idx=row.row_idx,
                        column=_FIELD_COLUMNS[d["field"]],
                        old=_old_typed(d["field"], row),
                        new=_typed_new_value(d["field"], str(d["new_value"])),
                        who=str(d["who"]),
                        decision_ref=f"decision:{d['group_id']}:{d['field']}",
                    )
                )
        workbooks = []
        for (batch, entity, workbook), items in corrections.items():
            b = state.batches[batch]
            folder = next(f for f in b.folders if f.entity == entity)
            member = next(
                name for name in folder.xlsx_names if name.rsplit("/", 1)[-1] == workbook
            )
            with zipfile.ZipFile(b.zip_path) as zf:
                xlsx_bytes = zf.read(member)
            out_path = state.out_dir / "corrected" / batch / entity / workbook
            write_corrections(xlsx_bytes, items, out_path)
            workbooks.append(
                {"workbook": workbook, "path": str(out_path), "corrections": len(items)}
            )
            for item in items:
                state.audit.append(
                    who=body.who,
                    group_id=f"{batch}/{entity}",
                    field=item.column,
                    action="write_back",
                    old=str(item.old),
                    new=str(item.new),
                    evidence_ref=item.decision_ref,
                )
        return {"workbooks": workbooks}

    ui_dist = Path(__file__).resolve().parent.parent.parent / "ui" / "dist"
    if ui_dist.is_dir():
        app.mount("/", StaticFiles(directory=ui_dist, html=True), name="ui")

    return app
