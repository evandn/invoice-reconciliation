"""Review API tests over one batch (04172026: credit memo + HGR subset).

The server is visualization-only (AP-confirmed): no decision, export, or
write-back endpoints exist. Artifacts are pre-built with ``run_headless`` so
the background worker finds every group cached and settles quickly.
"""

import io
import json
import time
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from invoice_recon.pipeline import run_headless

CACHE = Path(__file__).parent / ".cache"
BATCH = "04172026"


@pytest.fixture(scope="module")
def api(corpus_zips: list[Path], tmp_path_factory: pytest.TempPathFactory) -> TestClient:
    from invoice_recon.server import create_app

    out = tmp_path_factory.mktemp("review-out")
    zip_path = next(p for p in corpus_zips if p.name.startswith(BATCH))
    run_headless([zip_path], out_dir=out, cache_dir=CACHE)
    app = create_app(zip_paths=[zip_path], out_dir=out, cache_dir=CACHE)
    return TestClient(app)


def _wait_done(api: TestClient, batch: str = BATCH, timeout: float = 120.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        source = next(
            s for s in api.get("/api/sources").json()["sources"] if s["batch"] == batch
        )
        if source["status"]["state"] in ("done", "error"):
            return source
        time.sleep(0.2)
    raise AssertionError("background verification did not settle in time")


def _memo_group(api: TestClient) -> dict:
    payload = api.get(f"/api/folder/{BATCH}/ARE").json()
    return next(g for g in payload["groups"] if g["invoice_no"] == "109678")


def test_ui_served_statically(api: TestClient) -> None:
    response = api.get("/")
    assert response.status_code == 200
    assert "Invoice Reconciliation" in response.text  # built index.html (title)


def test_security_headers(api: TestClient) -> None:
    page = api.get("/")
    assert page.headers["x-content-type-options"] == "nosniff"
    assert "content-security-policy" in page.headers
    data = api.get("/api/sources")
    assert data.headers["x-content-type-options"] == "nosniff"


def test_sources_lists_folders_and_settles_done(api: TestClient) -> None:
    source = _wait_done(api)
    assert source["name"] == f"{BATCH}Payables"
    assert source["status"]["state"] == "done"
    entities = {f["entity"] for f in source["folders"]}
    assert "ARE" in entities and "AGR" in entities
    are = next(f for f in source["folders"] if f["entity"] == "ARE")
    assert are["pdfs"] > 0 and are["workbooks"] >= 1
    # Two-state counts: match requires triage verified AND vendor matched.
    assert set(are["counts"]) == {"match", "review"}
    assert are["counts"]["match"] + are["counts"]["review"] == are["pdfs"]
    assert are["unmatched_pdfs"] == 0


def test_folder_rows_merge_excel_and_extracted(api: TestClient) -> None:
    _wait_done(api)
    payload = api.get(f"/api/folder/{BATCH}/ARE").json()
    assert payload["preflight"]["needs_attention"] is False
    assert payload["preflight"]["orphan_pdfs"] == []
    assert all(g["verifiable"] for g in payload["groups"])
    assert payload["preflight"]["hard_failures"] == []

    memo = _memo_group(api)
    assert memo["excel"]["amount"] == "-6225.18"  # credit memo, negative Σ
    assert memo["pdf_name"] == "201685HGR109678.pdf"
    result = memo["result"]
    assert result is not None
    amount = result["verdicts"]["amount"]
    assert amount["verdict"] == "match"
    assert amount["bbox"] is not None
    assert amount["text"], "raw extracted amount span accompanies the verdict"


def test_subset_group_reports_mismatch_with_line_evidence(api: TestClient) -> None:
    # ADR 0018/0019: the subset-shaped HGR group is a verified mismatch — the
    # assigned total is the extracted value, and the pays-N-of-M subset
    # reconciliation rides along as the explanation.
    _wait_done(api)
    payload = api.get(f"/api/folder/{BATCH}/AGR").json()
    subset = next(g for g in payload["groups"] if g["invoice_no"] == "109680")
    assert subset["result"]["ladder_step"] == 3
    verdict = subset["result"]["verdicts"]["amount"]
    assert verdict["verdict"] == "mismatch"
    assert "pays 7 of" in verdict["detail"]
    # Every ledger row amount grounds as an Excel hit on the printed lines.
    assert len(verdict["excel_hits"]) == len(subset["rows"])


def test_pdf_bytes_served_with_filename(api: TestClient) -> None:
    memo = _memo_group(api)
    response = api.get("/api/pdf", params={"batch": BATCH, "member": memo["pdf"]})
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert "201685HGR109678.pdf" in response.headers["content-disposition"]
    assert response.content[:5] == b"%PDF-"


def test_pdf_member_allow_list_blocks_traversal(api: TestClient) -> None:
    for member in ("../../etc/passwd", "nope.pdf", "04172026Payables/x/../y.pdf"):
        response = api.get("/api/pdf", params={"batch": BATCH, "member": member})
        assert response.status_code == 404


def test_tokens_are_supplemental_line_level_and_bounded(api: TestClient) -> None:
    memo = _memo_group(api)
    payload = api.get(
        "/api/tokens", params={"batch": BATCH, "member": memo["pdf"]}
    ).json()
    # Per-page kinds let the client suppress the native layer on garbled pages.
    assert payload["pages"][0]["kind"] == "text"
    tokens = payload["tokens"]
    # Digital PDF: native selection comes from PDF.js untouched; the endpoint
    # returns only OCR lines that native text does NOT cover (logo regions),
    # all in 0–1000 space.
    assert all(0 <= v <= 1000 for t in tokens for v in t["bbox"])
    assert all(t["source"] != "native" for t in tokens)
    # The HGR wordmark logo is not native text — it must be selectable.
    assert any("hodgdon" in t["text"].lower() for t in tokens)


def test_region_read_reports_all_readers(api: TestClient) -> None:
    _wait_done(api)
    memo = _memo_group(api)
    amount = memo["result"]["verdicts"]["amount"]
    x0, y0, x1, y1 = amount["bbox"]
    payload = api.get(
        "/api/region-read",
        params={
            "batch": BATCH,
            "member": memo["pdf"],
            "page": amount["page"],
            "x0": x0,
            "y0": y0,
            "x1": x1,
            "y1": y1,
        },
    ).json()
    assert "6,225.18" in payload["native"]["text"].replace(" ", "")
    # Generic 'model-N' labels only — the API never names the recognition stack.
    engines = {e["engine"] for e in payload["engines"]}
    assert engines == {"model-1", "model-2"}


def test_region_read_validates_bounds(api: TestClient) -> None:
    memo = _memo_group(api)
    response = api.get(
        "/api/region-read",
        params={
            "batch": BATCH,
            "member": memo["pdf"],
            "page": 1,
            "x0": 900,
            "y0": 0,
            "x1": 100,
            "y1": 50,
        },
    )
    assert response.status_code == 422


def test_upload_rejects_unsafe_and_non_zip(api: TestClient) -> None:
    result = api.post(
        "/api/upload",
        files=[("files", ("evil.zip", b"not a zip", "application/zip"))],
        data={"paths": json.dumps(["../../evil.zip"])},
    ).json()
    assert result["added"] == []
    assert any("unsafe" in e for e in result["errors"])

    result = api.post(
        "/api/upload",
        files=[("files", ("fake.zip", b"not a zip", "application/zip"))],
        data={"paths": json.dumps(["fake.zip"])},
    ).json()
    assert result["added"] == []
    assert any("not a zip" in e for e in result["errors"])


def test_upload_rejects_duplicate_batch_date(api: TestClient) -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr(f"{BATCH}Payables/{BATCH}XYZPayable/placeholder.pdf", b"%PDF-1.4")
    result = api.post(
        "/api/upload",
        files=[("files", ("04172026Other.zip", buffer.getvalue(), "application/zip"))],
        data={"paths": json.dumps(["04172026Other.zip"])},
    ).json()
    assert result["added"] == []
    assert any("already loaded" in e for e in result["errors"])


def test_decision_endpoints_are_gone(api: TestClient) -> None:
    # AP confirmed visualization-only — the mutation surface must not exist.
    assert api.post("/api/decision", json={}).status_code in (404, 405)
    assert api.post("/api/export", json={}).status_code in (404, 405)
    assert api.post("/api/bulk-approve", json={}).status_code in (404, 405)


def test_delete_refuses_preloaded_and_unknown_sources(api: TestClient) -> None:
    # The corpus zip came from the command line — the app must not delete it.
    source = api.get("/api/sources").json()["sources"][0]
    assert source["deletable"] is False
    assert api.delete(f"/api/sources/{source['name']}").status_code == 403
    assert api.delete("/api/sources/NoSuchSource").status_code == 404


def test_uploaded_source_is_deletable_after_confirmation_flow(api: TestClient) -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("12312099Payables/12312099TSTPayable/placeholder.pdf", b"%PDF-1.4")
    uploaded = api.post(
        "/api/upload",
        files=[("files", ("12312099Payables.zip", buffer.getvalue(), "application/zip"))],
        data={"paths": json.dumps(["12312099Payables.zip"])},
    ).json()
    assert uploaded["added"] == [{"name": "12312099Payables", "batch": "12312099"}]
    source = next(
        s for s in api.get("/api/sources").json()["sources"] if s["batch"] == "12312099"
    )
    assert source["deletable"] is True

    response = api.delete("/api/sources/12312099Payables")
    assert response.status_code == 200
    names = {s["name"] for s in api.get("/api/sources").json()["sources"]}
    assert "12312099Payables" not in names
    # Removed for real: the name is free for a fresh upload again.
    assert api.delete("/api/sources/12312099Payables").status_code == 404
