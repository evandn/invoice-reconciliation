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
    assert hod.subset_billing  # 109680 verified at ladder step 2 in this batch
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


def test_dataset_and_templates_from_server_decision(
    batch_out: Path, corpus_zips: list[Path]
) -> None:
    from fastapi.testclient import TestClient

    from invoice_recon.server import create_app

    zip_path = next(p for p in corpus_zips if p.name.startswith("04172026"))
    app = create_app(zip_paths=[zip_path], out_dir=batch_out, cache_dir=CACHE)
    client = TestClient(app)

    groups = client.get("/api/groups/04172026").json()
    target = groups[0]
    response = client.post(
        "/api/decision",
        json={
            "group_id": target["group_id"],
            "field": "date",
            "action": "keep_excel",
            "who": "evan",
        },
    )
    assert response.status_code == 200

    manifest = batch_out / "dataset" / "manifest.jsonl"
    assert manifest.exists()
    record = json.loads(manifest.read_text().splitlines()[-1])
    assert record["gold"] is True
    assert record["payee_code"] == target["payee_code"]
