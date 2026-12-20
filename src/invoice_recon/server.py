"""Review API — visualization only (AP-confirmed: no write-back).

Serves batch sources (CLI zips plus uploads), per-folder merged rows (ledger
values beside the raw extracted PDF values, verdicts, and grounded boxes),
PDF bytes and supplemental token layers for the viewer, and on-demand
multi-engine region reads for the explanation panel. Verification runs in a
background worker (``jobs.py``); the UI polls progress via ``/api/sources``.

Security posture: loopback bind only (see ``cli.py``), every PDF request is
checked against the batch's member allow-list (no path traversal), upload
names are sanitized and size-capped, uploaded folders are packed into zips
that are only ever *read in memory* (nothing uploaded is extracted to disk or
executed), and responses carry hardening headers.
"""

from __future__ import annotations

import io
import json
import re
import shutil
import threading
import zipfile
from collections import OrderedDict
from pathlib import Path
from typing import Any, Awaitable, Callable

from fastapi import FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.staticfiles import StaticFiles

from .contentpair import stored_content_pairs
from .extract import Extraction, extract_native, pdf_sha256
from .invmatch import confirms_full_id, invoice_no_match
from .jobs import JobManager
from .ledger import FolderLedger, LedgerFormatError, LedgerRow, load_folder_ledger
from .pairing import PairingReport, build_groups, multi_pdf_failure, pair_folder
from .pipeline import build_alias_registry
from .tokens import Bbox, Token
from .zipwalk import Batch, EntityFolder, scan_batch

_MAX_FILE_BYTES = 500 * 1024 * 1024  # one zip or member file
_MAX_REQUEST_BYTES = 2 * 1024 * 1024 * 1024
_UPLOAD_CHUNK = 1 << 20

_SEGMENT_RE = re.compile(r"^[\w .()\-#&,'’+]+$")
_ENTITY_DIR_RE = re.compile(r"^\d{8}[A-Za-z]+Payable$")


def _safe_segments(path: str) -> list[str] | None:
    """Split a client-supplied relative path; None if any segment is unsafe."""
    parts = [p for p in path.replace("\\", "/").split("/") if p not in ("", ".")]
    if not parts or any(p == ".." or not _SEGMENT_RE.match(p) for p in parts):
        return None
    return parts


class ReviewState:
    def __init__(
        self,
        zip_paths: list[Path],
        out_dir: Path,
        data_dir: Path,
        cache_dir: Path | None,
    ) -> None:
        self.out_dir = out_dir
        self.data_dir = data_dir
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.jobs = JobManager(out_dir, cache_dir or out_dir / "cache")
        self._lock = threading.Lock()
        self.batches: dict[str, Batch] = {}  # keyed by source name (zip stem)
        self._by_date: dict[str, str] = {}  # batch_date -> source name
        self._ledgers: dict[tuple[str, str], FolderLedger] = {}
        self._aliases: dict[str, frozenset[str]] | None = None
        self._extractions: "OrderedDict[str, Extraction]" = OrderedDict()
        self._results_cache: dict[str, tuple[tuple[Any, ...], list[dict[str, Any]]]] = {}
        for path in [*zip_paths, *sorted(self.data_dir.glob("*.zip"))]:
            try:
                self.register(path, enqueue=False)
            except (ValueError, zipfile.BadZipFile) as exc:
                print(f"skipping {path.name}: {exc}")
        for batch in self.batches.values():
            self._enqueue(batch)

    # -- sources ------------------------------------------------------------

    def register(self, zip_path: Path, *, enqueue: bool = True) -> Batch:
        name = zip_path.stem
        batch = scan_batch(zip_path)
        if not batch.batch_date:
            raise ValueError("zip name must start with the MMDDYYYY batch date")
        with self._lock:
            if name in self.batches:
                raise ValueError(f"source {name!r} is already loaded")
            existing = self._by_date.get(batch.batch_date)
            if existing is not None:
                raise ValueError(
                    f"batch date {batch.batch_date} is already loaded from {existing!r}"
                )
            self.batches[name] = batch
            self._by_date[batch.batch_date] = name
            self._aliases = None  # a new source can add vendors
        if enqueue:
            self._enqueue(batch)
        return batch

    def _enqueue(self, batch: Batch) -> None:
        self.jobs.enqueue(
            batch,
            ledgers=lambda: [self.ledger(batch.batch_date, f.entity) for f in batch.folders],
            aliases=self.aliases,
        )

    def batch_by_date(self, batch_date: str) -> Batch:
        with self._lock:
            name = self._by_date.get(batch_date)
            if name is None:
                raise HTTPException(404, f"unknown batch {batch_date}")
            return self.batches[name]

    def is_deletable(self, batch: Batch) -> bool:
        """Only app-managed uploads may be removed — never zips preloaded
        from the command line (they are the user's own files)."""
        try:
            return batch.zip_path.resolve().parent == self.data_dir.resolve()
        except OSError:
            return False

    def remove(self, name: str) -> None:
        with self._lock:
            batch = self.batches.get(name)
        if batch is None:
            raise HTTPException(404, f"unknown source {name}")
        if not self.is_deletable(batch):
            raise HTTPException(403, f"{name} was preloaded from the command line — remove it there")
        with self._lock:
            self.batches.pop(name, None)
            self._by_date.pop(batch.batch_date, None)
            for key in [k for k in self._ledgers if k[0] == batch.batch_date]:
                self._ledgers.pop(key, None)
            self._results_cache.pop(batch.batch_date, None)
            self._aliases = None
        self.jobs.forget(batch.batch_date)
        batch.zip_path.unlink(missing_ok=True)
        # Artifacts are batch-scoped; render/OCR caches stay (sha-keyed,
        # shared across sources — a re-upload re-verifies fast).
        artifacts_dir = self.out_dir / "artifacts" / batch.batch_date
        if artifacts_dir.is_dir():
            shutil.rmtree(artifacts_dir, ignore_errors=True)

    def folder_of(self, batch_date: str, entity: str) -> EntityFolder:
        batch = self.batch_by_date(batch_date)
        folder = next((f for f in batch.folders if f.entity == entity), None)
        if folder is None:
            raise HTTPException(404, f"no folder {entity} in batch {batch_date}")
        return folder

    def ledger(self, batch_date: str, entity: str) -> FolderLedger:
        key = (batch_date, entity)
        with self._lock:
            cached = self._ledgers.get(key)
        if cached is not None:
            return cached
        loaded = load_folder_ledger(self.folder_of(batch_date, entity))
        with self._lock:
            return self._ledgers.setdefault(key, loaded)

    def pairing(self, batch_date: str, entity: str) -> PairingReport:
        """File-name tiers plus the stored tier-3 content pairs (ADR 0020) —
        those are found by the background job; until then the folder shows
        its leftovers as unmatched."""
        ledger = self.ledger(batch_date, entity)
        report = pair_folder(ledger)
        pairs = stored_content_pairs(
            report, build_groups(ledger), ledger.folder.zip_path, self.jobs.artifacts
        )
        return pair_folder(ledger, pairs) if pairs else report

    def aliases(self) -> dict[str, frozenset[str]]:
        """Corpus-wide alias registry over every loaded source (lazy — built
        on first verification; a new upload invalidates it). A folder whose
        ledger fails to load is skipped: one malformed upload must never
        poison verification of the other batches — its own job surfaces the
        failure."""
        with self._lock:
            if self._aliases is not None:
                return self._aliases
            batches = list(self.batches.values())
        ledgers: list[FolderLedger] = []
        for batch in batches:
            for folder in batch.folders:
                try:
                    ledgers.append(self.ledger(batch.batch_date, folder.entity))
                except (LedgerFormatError, HTTPException):
                    continue
        registry = build_alias_registry(ledgers)
        with self._lock:
            self._aliases = registry
        return registry

    # -- artifacts ----------------------------------------------------------

    def results(self, batch_date: str) -> list[dict[str, Any]]:
        """All persisted group results of a batch, cached per job snapshot."""
        snapshot = tuple(
            (self.jobs.statuses().get(batch_date) or {}).get(k)
            for k in ("state", "done")
        )
        with self._lock:
            cached = self._results_cache.get(batch_date)
            if cached is not None and cached[0] == snapshot:
                return cached[1]
        root = self.out_dir / "artifacts" / batch_date
        raws = (
            [
                json.loads(path.read_text(encoding="utf-8"))
                for path in sorted(root.rglob("*.result.json"))
            ]
            if root.is_dir()
            else []
        )
        with self._lock:
            self._results_cache[batch_date] = (snapshot, raws)
        return raws

    # -- PDF access (allow-listed) -------------------------------------------

    def pdf_bytes(self, batch_date: str, member: str) -> bytes:
        batch = self.batch_by_date(batch_date)
        allowed = {pdf for folder in batch.folders for pdf in folder.pdf_names}
        if member not in allowed:
            raise HTTPException(404, f"{member} is not a PDF of batch {batch_date}")
        with zipfile.ZipFile(batch.zip_path) as zf:
            return zf.read(member)

    def extraction(self, pdf_bytes: bytes) -> Extraction:
        sha = pdf_sha256(pdf_bytes)
        with self._lock:
            if sha in self._extractions:
                self._extractions.move_to_end(sha)
                return self._extractions[sha]
        extraction = extract_native(pdf_bytes)
        with self._lock:
            self._extractions[sha] = extraction
            while len(self._extractions) > 8:
                self._extractions.popitem(last=False)
        return extraction


# -- payload shaping ---------------------------------------------------------


def _row_payload(row: LedgerRow) -> dict[str, Any]:
    return {
        "workbook": row.workbook,
        "row_idx": row.row_idx,
        "invoice_no": row.invoice_no_raw,
        "amount": str(row.amount),
        "invoice_date": row.invoice_date.isoformat(),
        "vendor": row.vendor,
        "payee_code": row.payee_code,
        "property": row.property_,
        "expense_account": (
            str(row.expense_account) if row.expense_account is not None else None
        ),
    }


def _tokens_payload(state: ReviewState, batch_date: str, member: str) -> dict[str, Any]:
    """Supplemental selectable text, one token per OCR *line* (single-space
    word joins — selections copy like native text). Native text is never
    touched: on coherent pages only OCR lines that native text does not
    already cover survive (logos, images with text, handwriting); on
    image/garbled pages every OCR line is included and the client suppresses
    the native layer (garbled = selectable gibberish otherwise). Full-page
    OCR is precomputed during verification (ADR 0016) — reads here are cache
    hits except for never-verified PDFs."""
    pdf_data = state.pdf_bytes(batch_date, member)
    extraction = state.extraction(pdf_data)
    sha = extraction.pdf_sha256
    jobs = state.jobs
    reader = jobs.readers[0]
    pages: list[dict[str, Any]] = []
    tokens: list[dict[str, Any]] = []
    for page in extraction.pages:
        pages.append({"page": page.page, "kind": page.kind})
        png = jobs.render_cache.page_png(pdf_data, sha, page.page)
        lines = jobs.ocr_cache.read_page(reader, png, sha=sha, page=page.page)
        if page.kind == "text":
            native_boxes = [t.bbox for t in page.tokens]
            lines = tuple(
                line
                for line in lines
                if line.text.strip() and not _covered(line.bbox, native_boxes)
            )
        else:
            lines = tuple(line for line in lines if line.text.strip())
        tokens.extend(_token_payload(line) for line in lines)
    return {"pages": pages, "tokens": tokens}


def _token_payload(token: Any) -> dict[str, Any]:
    return {
        "text": token.text,
        "page": token.page,
        "bbox": list(token.bbox),
        "source": token.source,
        "conf": token.conf,
    }


def _covered(bbox: Bbox, native_boxes: list[Bbox], threshold: float = 0.5) -> bool:
    """True when native text already covers most of this OCR token's area."""
    area = max(1, (bbox[2] - bbox[0]) * (bbox[3] - bbox[1]))
    covered = 0
    for nb in native_boxes:
        w = min(bbox[2], nb[2]) - max(bbox[0], nb[0])
        h = min(bbox[3], nb[3]) - max(bbox[1], nb[1])
        if w > 0 and h > 0:
            covered += w * h
            if covered / area >= threshold:
                return True
    return False


async def _spool_upload(upload: UploadFile) -> bytes:
    chunks: list[bytes] = []
    size = 0
    while chunk := await upload.read(_UPLOAD_CHUNK):
        size += len(chunk)
        if size > _MAX_FILE_BYTES:
            raise HTTPException(413, f"{upload.filename}: file exceeds size limit")
        chunks.append(chunk)
    return b"".join(chunks)


def create_app(
    *,
    zip_paths: list[Path],
    out_dir: Path,
    data_dir: Path | None = None,
    cache_dir: Path | None = None,
) -> FastAPI:
    state = ReviewState(zip_paths, out_dir, data_dir or out_dir / "data", cache_dir)
    app = FastAPI(title="invoice-recon review", docs_url=None, redoc_url=None)

    @app.middleware("http")
    async def security_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("X-Frame-Options", "DENY")
        if response.headers.get("content-type", "").startswith("text/html"):
            response.headers.setdefault(
                "Content-Security-Policy",
                "default-src 'self'; img-src 'self' data: blob:; "
                "style-src 'self' 'unsafe-inline'; script-src 'self'; "
                "worker-src 'self' blob:; connect-src 'self'; "
                "object-src 'none'; frame-ancestors 'none'; base-uri 'self'",
            )
        return response

    @app.get("/api/sources")
    def sources() -> dict[str, Any]:
        statuses = state.jobs.statuses()
        payload = []
        for name in sorted(state.batches):
            batch = state.batches[name]
            triage_by_entity: dict[str, dict[str, int]] = {}
            # ADR 0020: groups the pipeline can't verify (no PDF, or rows that
            # disagree) need a human — they count as review; unmatched PDFs
            # are reported per folder. Ledgers are cached, pairing is cheap.
            unmatched: dict[str, int] = {}
            verifiable: set[tuple[str, str | None]] = set()
            for f in batch.folders:
                try:
                    report = state.pairing(batch.batch_date, f.entity)
                except LedgerFormatError:
                    continue
                unmatched[f.entity] = len(report.orphan_pdfs)
                unverifiable = sum(1 for g in report.groups if not g.verifiable)
                if unverifiable:
                    triage_by_entity.setdefault(f.entity, {"match": 0, "review": 0})[
                        "review"
                    ] += unverifiable
                verifiable.update(
                    (f"{batch.batch_date}/{f.entity}/{g.invoice_no_raw}", g.pdf)
                    for g in report.groups
                    if g.verifiable
                )
            for raw in state.results(batch.batch_date):
                if (str(raw["group_id"]), raw.get("pdf")) not in verifiable:
                    continue  # stale: a group no longer paired, or paired anew
                entity = str(raw["group_id"]).split("/")[1]
                counts = triage_by_entity.setdefault(entity, {"match": 0, "review": 0})
                # The UI's two-state rule: a group matches only when triage is
                # verified AND the vendor (a soft flag, excluded from pipeline
                # triage) matched at verified-band confidence — any red cell
                # means a human reviews.
                vendor = raw["verdicts"]["vendor"]
                clean = (
                    raw["triage"] == "verified"
                    and vendor["verdict"] == "match"
                    and float(vendor["confidence"]) >= 0.9
                )
                counts["match" if clean else "review"] += 1
            payload.append(
                {
                    "name": name,
                    "batch": batch.batch_date,
                    "deletable": state.is_deletable(batch),
                    "status": statuses.get(batch.batch_date)
                    or {"state": "queued", "done": 0, "total": 0},
                    "warnings": [w.message for w in batch.warnings],
                    "folders": [
                        {
                            "entity": f.entity,
                            "folder": f.folder,
                            "pdfs": len(f.pdf_names),
                            "workbooks": len(f.xlsx_names),
                            "counts": triage_by_entity.get(f.entity),
                            "unmatched_pdfs": unmatched.get(f.entity, 0),
                        }
                        for f in batch.folders
                    ],
                }
            )
        return {"sources": payload}

    @app.delete("/api/sources/{name}")
    def delete_source(name: str) -> dict[str, Any]:
        """Remove one *uploaded* source: its zip in the data dir, its
        registry entry, and its batch-scoped artifacts. Command-line
        preloaded zips are refused (403) — they are the user's own files."""
        state.remove(name)
        return {"removed": name}

    @app.get("/api/folder/{batch_date}/{entity}")
    def folder(batch_date: str, entity: str) -> dict[str, Any]:
        try:
            ledger = state.ledger(batch_date, entity)
        except LedgerFormatError as exc:
            raise HTTPException(422, str(exc)) from exc
        report = state.pairing(batch_date, entity)
        groups = build_groups(ledger)
        # Keyed by (group, PDF): a PDF verified for another record in an
        # earlier run (a content-matched swap) never shows up here.
        results_by_key = {
            (str(raw["group_id"]), raw.get("pdf")): raw for raw in state.results(batch_date)
        }
        group_rows = []
        ids = [p.invoice_no_raw for p in report.groups]
        for pairing in report.groups:
            group = groups[pairing.invoice_no_raw]
            gid = f"{batch_date}/{entity}/{pairing.invoice_no_raw}"
            raw = results_by_key.get((gid, pairing.pdf)) if pairing.verifiable else None
            group_rows.append(
                {
                    "group_id": gid,
                    "invoice_no": pairing.invoice_no_raw,
                    "payee_code": group.payee_code,
                    "pdf": pairing.pdf,
                    "pdf_name": pairing.pdf.rsplit("/", 1)[-1] if pairing.pdf else None,
                    "tier": pairing.tier,
                    "verifiable": pairing.verifiable,
                    "excel": {
                        "date": group.invoice_date.isoformat(),
                        "vendor": group.vendor,
                        "invoice_no": pairing.invoice_no_raw,
                        "amount": str(group.expected_total),
                    },
                    "rows": [_row_payload(row) for row in group.rows],
                    "result": _result_payload(raw),
                    "may_belong_to": _may_belong_to(pairing.invoice_no_raw, raw, ids),
                }
            )
        multi_pdf_text = {multi_pdf_failure(g, p) for g, p in report.multi_pdf_groups}
        return {
            "batch": batch_date,
            "entity": entity,
            "folder": ledger.folder.folder,
            "preflight": {
                "checksums": [
                    {
                        "workbook": c.workbook,
                        "ok": c.ok,
                        "expected": str(c.expected),
                        "cached": str(c.cached),
                    }
                    for c in report.checksums
                ],
                "orphan_pdfs": list(report.orphan_pdfs),
                "orphan_groups": list(report.orphan_groups),
                # Several-PDF records are shown grouped (multi_pdf_groups),
                # not as raw failure text.
                "hard_failures": [f for f in report.hard_failures if f not in multi_pdf_text],
                "multi_pdf_groups": [
                    {"invoice_no": gid, "pdfs": list(pdfs)}
                    for gid, pdfs in report.multi_pdf_groups
                ],
                "warnings": [
                    {"code": w.code, "message": w.message} for w in report.warnings
                ],
                "needs_attention": report.needs_attention,
            },
            "groups": group_rows,
        }

    @app.get("/api/pdf")
    def pdf(batch: str, member: str) -> Response:
        data = state.pdf_bytes(batch, member)
        filename = member.rsplit("/", 1)[-1].replace('"', "")
        return Response(
            data,
            media_type="application/pdf",
            headers={"Content-Disposition": f'inline; filename="{filename}"'},
        )

    @app.get("/api/tokens")
    def tokens(batch: str, member: str) -> dict[str, Any]:
        return _tokens_payload(state, batch, member)

    @app.get("/api/region-read")
    def region_read(
        batch: str, member: str, page: int, x0: int, y0: int, x1: int, y1: int
    ) -> dict[str, Any]:
        """What each reader sees inside one 0–1000 page region — the
        explanation panel's per-method evidence."""
        if not (0 <= x0 < x1 <= 1000 and 0 <= y0 < y1 <= 1000):
            raise HTTPException(422, "region must satisfy 0 <= x0 < x1 <= 1000 (and y likewise)")
        if page < 1:
            raise HTTPException(422, "page is 1-based")
        pdf_data = state.pdf_bytes(batch, member)
        extraction = state.extraction(pdf_data)
        if page > len(extraction.pages):
            raise HTTPException(422, f"page {page} out of range")
        pad = 6
        region: Bbox = (
            max(0, x0 - pad),
            max(0, y0 - pad),
            min(1000, x1 + pad),
            min(1000, y1 + pad),
        )
        native_tokens = sorted(
            (
                t
                for p in extraction.pages
                if p.page == page
                for t in p.tokens
                if t.bbox[0] < region[2]
                and region[0] < t.bbox[2]
                and t.bbox[1] < region[3]
                and region[1] < t.bbox[3]
            ),
            key=lambda t: (round(t.bbox[1] / 8), t.bbox[0]),
        )
        sha = extraction.pdf_sha256
        png = state.jobs.render_cache.page_png(pdf_data, sha, page)

        def _in_region(bbox: Bbox) -> bool:
            return (
                bbox[0] < region[2]
                and region[0] < bbox[2]
                and bbox[1] < region[3]
                and region[1] < bbox[3]
            )

        engines = []
        # Generic 'model-N' labels, not the engine names — the review app never
        # discloses which recognition stack it runs.
        for index, reader in enumerate(state.jobs.readers, start=1):
            # Prefer the full-page read the pipeline actually matched on: a fresh
            # crop of the tight box often reads *worse* (it loses surrounding
            # context), which would misrepresent why a value verified. Fall back
            # to a focused re-read only when the full page wasn't OCR'd (digital
            # docs) or placed nothing at this spot.
            tokens: tuple[Token, ...] = ()
            if state.jobs.ocr_cache.cached(sha=sha, page=page, source=reader.source):
                full = state.jobs.ocr_cache.read_page(reader, png, sha=sha, page=page)
                tokens = tuple(t for t in full if _in_region(t.bbox))
            if not tokens:
                tokens = state.jobs.ocr_cache.read_page(
                    reader, png, sha=sha, page=page, region=region
                )
            engines.append(
                {
                    "engine": f"model-{index}",
                    "text": " ".join(t.text for t in tokens).strip(),
                    "conf": min((t.conf for t in tokens if t.conf is not None), default=None),
                }
            )
        return {
            "native": {"text": " ".join(t.text for t in native_tokens).strip()},
            "engines": engines,
        }

    @app.post("/api/upload")
    async def upload(
        request: Request,
        files: list[UploadFile] = File(...),
        paths: str = Form("[]"),
    ) -> dict[str, Any]:
        declared = request.headers.get("content-length")
        if declared and int(declared) > _MAX_REQUEST_BYTES:
            raise HTTPException(413, "upload exceeds request size limit")
        try:
            rel_paths: list[str] = json.loads(paths)
        except json.JSONDecodeError as exc:
            raise HTTPException(422, f"paths is not valid JSON: {exc}") from exc
        if len(rel_paths) != len(files):
            raise HTTPException(422, "paths must parallel files")

        added: list[dict[str, Any]] = []
        errors: list[str] = []
        folder_members: dict[str, list[tuple[str, bytes]]] = {}
        for upload_file, rel_path in zip(files, rel_paths):
            segments = _safe_segments(rel_path or upload_file.filename or "")
            if segments is None:
                errors.append(f"rejected unsafe path {rel_path!r}")
                continue
            data = await _spool_upload(upload_file)
            if len(segments) == 1 and segments[0].lower().endswith(".zip"):
                if not zipfile.is_zipfile(io.BytesIO(data)):
                    errors.append(f"{segments[0]}: not a zip file")
                    continue
                target = state.data_dir / segments[0]
                if target.exists():
                    errors.append(f"{segments[0]}: a source with this name already exists")
                    continue
                target.write_bytes(data)
                try:
                    batch = state.register(target)
                except (ValueError, zipfile.BadZipFile) as exc:
                    target.unlink(missing_ok=True)
                    errors.append(f"{segments[0]}: {exc}")
                    continue
                added.append({"name": target.stem, "batch": batch.batch_date})
            elif len(segments) >= 2 and segments[-1].lower().endswith((".pdf", ".xlsx")):
                # A dropped extracted-zip folder: re-pack it into a zip so the
                # whole pipeline keeps its single read-in-memory input shape.
                if _ENTITY_DIR_RE.match(segments[0]):
                    segments = [f"{segments[0][:8]}Payables", *segments]
                folder_members.setdefault(segments[0], []).append(
                    ("/".join(segments), data)
                )
            else:
                errors.append(f"skipped {rel_path!r}: only .zip, .pdf and .xlsx are accepted")

        for top, members in folder_members.items():
            target = state.data_dir / f"{top}.zip"
            if target.exists():
                errors.append(f"{top}: a source with this name already exists")
                continue
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
                for member_name, data in members:
                    zf.writestr(member_name, data)
            target.write_bytes(buffer.getvalue())
            try:
                batch = state.register(target)
            except (ValueError, zipfile.BadZipFile) as exc:
                target.unlink(missing_ok=True)
                errors.append(f"{top}: {exc}")
                continue
            added.append({"name": target.stem, "batch": batch.batch_date})

        return {"added": added, "errors": errors}

    ui_dist = Path(__file__).resolve().parent.parent.parent / "ui" / "dist"
    if ui_dist.is_dir():
        app.mount("/", StaticFiles(directory=ui_dist, html=True), name="ui")

    return app


def _may_belong_to(own_id: str, raw: dict[str, Any] | None, ids: list[str]) -> str | None:
    """The one other record of the folder whose full invoice number this PDF
    prints under an invoice label, when it doesn't print its own — a hint the
    two files may be swapped (ADR 0020). Suggest only: never re-pairs."""
    if raw is None:
        return None
    number = raw["verdicts"]["invoice_no"]
    printed = number.get("text")
    if not printed or number["verdict"] == "match":
        return None
    printed = printed.lstrip("#")
    hits = [
        other
        for other in ids
        if other != own_id and confirms_full_id("match", invoice_no_match(other, printed))
    ]
    return hits[0] if len(hits) == 1 else None


def _result_payload(raw: dict[str, Any] | None) -> dict[str, Any] | None:
    if raw is None:
        return None
    return {
        "route": raw["route"],
        "triage": raw["triage"],
        "ladder_step": raw["amount_ladder_step"],
        "verdicts": raw["verdicts"],
        "evidence": raw.get("evidence", {}),
    }
