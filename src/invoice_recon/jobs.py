"""Background verification jobs for the review server.

A single worker thread processes queued batches FIFO — the OCR engines are
memory-heavy, and serializing them keeps a desktop deploy predictable. The UI
polls per-batch progress through ``/api/sources``. Artifacts make every job
resumable: a group whose current-version artifact exists is never re-verified
(spec §5.3).
"""

from __future__ import annotations

import queue
import threading
import traceback
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .artifacts import ArtifactStore
from .extract import pdf_sha256
from .ledger import FolderLedger
from .ocrcache import OcrCache
from .pairing import build_groups
from .pipeline import (
    _LazyReader,
    ensure_supplemental_ocr,
    pair_with_content,
    verify_paired_group,
)
from .render import RenderCache
from .templates import TemplateStore
from .zipwalk import Batch


@dataclass
class JobStatus:
    state: str = "queued"  # queued | processing | done | error
    done: int = 0
    total: int = 0
    unmatched_pdfs: int = 0  # PDFs with no ledger group (surfaced, never blocking)
    error: str | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "state": self.state,
            "done": self.done,
            "total": self.total,
            "unmatched_pdfs": self.unmatched_pdfs,
            "error": self.error,
        }


LedgerLoader = Callable[[], list[FolderLedger]]
AliasProvider = Callable[[], dict[str, frozenset[str]]]


class JobManager:
    def __init__(self, out_dir: Path, cache_dir: Path) -> None:
        self.artifacts = ArtifactStore(out_dir / "artifacts")
        self.render_cache = RenderCache(cache_dir / "renders", dpi=200)
        self.ocr_cache = OcrCache(cache_dir / "ocr")
        self.templates = TemplateStore(out_dir / "templates")
        self.readers = (_LazyReader("rapidocr"), _LazyReader("tesseract"))
        self._queue: "queue.Queue[tuple[Batch, LedgerLoader, AliasProvider]]" = queue.Queue()
        self._statuses: dict[str, JobStatus] = {}
        self._lock = threading.Lock()
        self._worker: threading.Thread | None = None

    def statuses(self) -> dict[str, dict[str, object]]:
        with self._lock:
            return {batch: status.as_dict() for batch, status in self._statuses.items()}

    def forget(self, batch_date: str) -> None:
        """Drop a removed source's status. A job already mid-flight for it
        may still error against the vanished zip — that error lands in a
        forgotten status entry and is never surfaced."""
        with self._lock:
            self._statuses.pop(batch_date, None)

    def enqueue(self, batch: Batch, ledgers: LedgerLoader, aliases: AliasProvider) -> None:
        """Queue one batch unless it is already queued or running."""
        with self._lock:
            current = self._statuses.get(batch.batch_date)
            if current is not None and current.state in ("queued", "processing"):
                return
            self._statuses[batch.batch_date] = JobStatus()
        self._queue.put((batch, ledgers, aliases))
        self._ensure_worker()

    def mark_done(self, batch_date: str, total: int) -> None:
        """Record a batch whose artifacts were already complete at startup."""
        with self._lock:
            self._statuses.setdefault(
                batch_date, JobStatus(state="done", done=total, total=total)
            )

    def _ensure_worker(self) -> None:
        with self._lock:
            if self._worker is None or not self._worker.is_alive():
                self._worker = threading.Thread(
                    target=self._run, name="verify-worker", daemon=True
                )
                self._worker.start()

    def _run(self) -> None:
        while True:
            batch, ledgers, aliases = self._queue.get()
            status = self._statuses[batch.batch_date]
            try:
                self._process(batch, ledgers, aliases, status)
                status.state = "done"
            except Exception as exc:  # surfaced to the UI, never silently lost
                traceback.print_exc()
                status.state = "error"
                status.error = f"{type(exc).__name__}: {exc}"
            finally:
                self._queue.task_done()

    def _process(
        self,
        batch: Batch,
        ledger_loader: LedgerLoader,
        alias_provider: AliasProvider,
        status: JobStatus,
    ) -> None:
        status.state = "processing"
        ledgers = ledger_loader()
        aliases = alias_provider()
        # Tier 3 (by content) reads leftover PDFs: done here, before the
        # count, and stored per folder for the views (ADR 0020).
        reports = [
            pair_with_content(
                ledger,
                artifacts=self.artifacts,
                aliases=aliases,
                templates=self.templates,
                render_cache=self.render_cache,
                ocr_cache=self.ocr_cache,
                readers=self.readers,
            )
            for ledger in ledgers
        ]
        # ADR 0020: no folder-level gate — every verifiable group verifies;
        # unmatched PDFs and groups without a PDF are surfaced by the folder view.
        status.total = sum(1 for r in reports for g in r.groups if g.verifiable)
        status.unmatched_pdfs = sum(len(r.orphan_pdfs) for r in reports)
        for ledger, report in zip(ledgers, reports):
            groups = build_groups(ledger)
            with zipfile.ZipFile(ledger.folder.zip_path) as zf:
                for pairing in report.groups:
                    if not pairing.verifiable or pairing.pdf is None:
                        continue
                    pdf_bytes = zf.read(pairing.pdf)
                    sha = pdf_sha256(pdf_bytes)
                    # Viewer text layer must be instant (ADR 0016) — run even
                    # for resumed groups; fully cached PDFs cost a stat() each.
                    ensure_supplemental_ocr(
                        pdf_bytes, sha, self.render_cache, self.ocr_cache, self.readers[0]
                    )
                    gid = f"{report.batch}/{report.entity}/{pairing.invoice_no_raw}"
                    cached = self.artifacts.load_result_raw(report.batch, report.entity, sha, gid)
                    if cached is None:
                        group = groups[pairing.invoice_no_raw]
                        result = verify_paired_group(
                            batch=report.batch,
                            entity=report.entity,
                            pdf_member=pairing.pdf,
                            invoice_no_raw=pairing.invoice_no_raw,
                            group=group,
                            pdf_bytes=pdf_bytes,
                            sha=sha,
                            aliases=aliases.get(group.payee_code, frozenset()),
                            templates=self.templates,
                            render_cache=self.render_cache,
                            ocr_cache=self.ocr_cache,
                            readers=self.readers,
                            pairing_tier=pairing.tier,
                        )
                        self.artifacts.save_result(report.batch, report.entity, sha, result)
                        if result.triage == "verified":
                            self.templates.record_verified(
                                group.payee_code,
                                vendor_ledger_name=group.vendor,
                                subset_billing=result.amount_ladder_step == 2,
                            )
                    status.done += 1
                # Unmatched PDFs open in the viewer for a human to check: warm
                # their text layer too (ADR 0016). Best-effort and isolated —
                # an unreadable unmatched PDF must never fail the batch.
                for orphan in report.orphan_pdfs:
                    try:
                        orphan_bytes = zf.read(orphan)
                        ensure_supplemental_ocr(
                            orphan_bytes,
                            pdf_sha256(orphan_bytes),
                            self.render_cache,
                            self.ocr_cache,
                            self.readers[0],
                        )
                    except Exception:  # noqa: BLE001 — logged, batch continues
                        traceback.print_exc()
