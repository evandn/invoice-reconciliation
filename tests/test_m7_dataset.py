"""M7 — §11 dataset capture: every human decision persists a labeled example."""

import json
from decimal import Decimal
from pathlib import Path

from invoice_recon.dataset import DatasetStore
from invoice_recon.verify import FieldVerdict, GroupResult


def _result() -> GroupResult:
    return GroupResult(
        group_id="04172026/ARE/109678",
        invoice_no_raw="109678",
        payee_code="hod001",
        vendor="Hodgdon Group Realty, Inc.",
        pdf="04172026Payables/04172026AREPayable/201685HGR109678.pdf",
        route="digital",
        expected_total=Decimal("-6225.18"),
        verdicts={
            "amount": FieldVerdict("match", 0.98, "group-total (credit memo)", 1, (700, 800, 900, 830)),
            "invoice_no": FieldVerdict("match", 0.98, "exact", 1, (100, 50, 200, 70)),
        },
        amount_ladder_step=1,
        triage="verified",
    )


def test_decision_persists_gold_record(tmp_path: Path) -> None:
    store = DatasetStore(tmp_path / "dataset")
    uid = store.record(
        result=_result(),
        sha="abc123",
        entity="ARE",
        batch_date="04172026",
        gold=True,
        correction={"field": "amount", "pre": "-6225.18", "post": "-6225.20"},
    )
    annotation = json.loads(
        (tmp_path / "dataset" / "annotations" / f"{uid}.json").read_text()
    )
    assert annotation["payee_code"] == "hod001"
    assert annotation["source_kind"] == "digital"
    assert annotation["fields"]["amount"]["bbox"] == [700, 800, 900, 830]
    assert annotation["correction"] == {
        "field": "amount",
        "pre": "-6225.18",
        "post": "-6225.20",
    }
    assert annotation["gold"] is True

    target = json.loads((tmp_path / "dataset" / "targets" / f"{uid}.json").read_text())
    assert target["invoice_no"] == "109678"
    assert target["amount"] == "-6225.18"

    manifest = (tmp_path / "dataset" / "manifest.jsonl").read_text().splitlines()
    assert len(manifest) == 1
    assert json.loads(manifest[0])["uid"] == uid

    # Append-only: a second record adds a line, never rewrites.
    store.record(result=_result(), sha="abc123", entity="ARE", batch_date="04172026", gold=False)
    assert len((tmp_path / "dataset" / "manifest.jsonl").read_text().splitlines()) == 2
