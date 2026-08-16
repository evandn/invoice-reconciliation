"""M7 — calibration report + template learning during a headless run."""

import json
from pathlib import Path

import pytest

from invoice_recon.calibrate import calibration_rows, write_calibration_report
from invoice_recon.pipeline import run_headless
from invoice_recon.templates import TemplateStore

CACHE = Path(__file__).parent / ".cache"


@pytest.fixture(scope="module")
def batch_out(corpus_zips: list[Path], tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("m7-out")
    zip_path = next(p for p in corpus_zips if p.name.startswith("04172026"))
    run_headless([zip_path], out_dir=out, cache_dir=CACHE)
    return out


def test_templates_learned_from_run(batch_out: Path) -> None:
    store = TemplateStore(batch_out / "templates")
    hod = store.load("hod001")
    assert hod.invoices_seen > 0
    # Subset-shaped HGR groups are verified mismatches under ADR 0019 (and
    # step-2 landings couldn't-verify under ADR 0018); templates learn only
    # from triage == "verified", so subset_billing is no longer machine-
    # learned either way — the flag survives as documentation only.
    assert not hod.subset_billing
    assert "Hodgdon Group Realty, Inc." in hod.vendor_ledger_names


def test_calibration_report(batch_out: Path) -> None:
    rows = calibration_rows(batch_out)
    fields = {r["field"] for r in rows}
    assert {"amount", "invoice_no", "date", "vendor"} <= fields
    verified_band = [
        r for r in rows if r["band"].startswith("verified") and r["field"] == "amount"
    ]
    assert sum(r["count"] for r in verified_band) > 0

    report = batch_out / "report" / "calibration.csv"
    write_calibration_report(batch_out, report)
    header = report.read_text().splitlines()[0]
    assert header == "field,band,verdict,count"


# The server-decision → dataset test was removed with the decision endpoints:
# the AP team confirmed the tool is visualization-only, so human corrections
# (and the dataset/template hooks they fed) no longer flow through the API.
# Template learning from the automatic tier is covered above.
