"""M5 — append-only audit JSONL (§2 AuditRecord, §5.3)."""

from pathlib import Path

from invoice_recon.audit import AuditLog


def test_audit_log_appends_and_replays(tmp_path: Path) -> None:
    log = AuditLog(tmp_path / "audit.jsonl")
    log.append(
        who="evan",
        group_id="04012026/AFI/3772",
        field="amount",
        action="use_pdf",
        old="1234.00",
        new="1243.00",
        evidence_ref="artifacts/04012026/AFI/abc.result.json",
    )
    log.append(
        who="evan",
        group_id="04012026/AFI/3772",
        field="amount",
        action="edit",
        old="1243.00",
        new="1240.00",
        evidence_ref="artifacts/04012026/AFI/abc.result.json",
    )
    records = log.records()
    assert len(records) == 2  # append-only: both survive, in order
    assert records[0]["action"] == "use_pdf"
    assert records[1]["action"] == "edit"
    assert all(r["ts"] for r in records)
    # Raw file is one JSON object per line.
    lines = (tmp_path / "audit.jsonl").read_text().splitlines()
    assert len(lines) == 2
