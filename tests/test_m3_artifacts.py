"""§5.3 — per-stage artifacts persist and reload keyed by (batch, entity, sha)."""

from decimal import Decimal
from pathlib import Path

from invoice_recon.artifacts import ArtifactStore
from invoice_recon.verify import FieldVerdict, GroupResult


def test_result_artifact_round_trip(tmp_path: Path) -> None:
    result = GroupResult(
        group_id="04012026/AFI/3772",
        invoice_no_raw="3772",
        payee_code="bar002",
        vendor="Barrett's Landscape",
        pdf="04012026Payables/04012026AFIPayable/x3772.pdf",
        route="digital",
        expected_total=Decimal("1234.56"),
        verdicts={
            "amount": FieldVerdict("match", 0.98, "group-total", 1, (10, 20, 30, 40))
        },
        amount_ladder_step=1,
        triage="verified",
    )
    store = ArtifactStore(tmp_path)
    store.save_result("04012026", "AFI", "abc123", result)

    raw = store.load_result_raw("04012026", "AFI", "abc123")
    assert raw is not None
    assert raw["expected_total"] == "1234.56"  # Decimal → string (§2)
    assert raw["verdicts"]["amount"]["verdict"] == "match"
    assert store.load_result_raw("04012026", "AFI", "missing") is None
