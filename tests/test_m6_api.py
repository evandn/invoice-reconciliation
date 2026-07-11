"""M6 — review API over one batch (04172026: credit memo + HGR subset)."""

import json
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


def test_ui_served_statically(api: TestClient) -> None:
    response = api.get("/")
    assert response.status_code == 200
    assert "invoice-recon review" in response.text  # built index.html


def test_batches_summary(api: TestClient) -> None:
    payload = api.get("/api/batches").json()
    assert len(payload) == 1
    batch = payload[0]
    assert batch["batch"] == BATCH
    assert batch["groups"] > 0
    assert batch["verified"] + batch["verified_mismatch"] + batch["couldnt_verify"] == batch["groups"]


def test_preflight_screen_data(api: TestClient) -> None:
    payload = api.get(f"/api/preflight/{BATCH}").json()
    entities = {folder["entity"] for folder in payload["folders"]}
    assert "ARE" in entities and "AGR" in entities
    for folder in payload["folders"]:
        assert folder["hard_failures"] == []
        assert "checksum" in folder


def test_group_results_include_fixtures(api: TestClient) -> None:
    groups = api.get(f"/api/groups/{BATCH}").json()
    by_id = {g["group_id"]: g for g in groups}
    memo = by_id[f"{BATCH}/ARE/109678"]
    assert memo["expected_total"] == "-6225.18"  # credit memo renders as negative
    subset = by_id[f"{BATCH}/AGR/109680"]
    assert subset["amount_ladder_step"] == 2
    assert "pays 7 of" in subset["verdicts"]["amount"]["detail"]


def test_ledger_rows_for_split_view(api: TestClient) -> None:
    rows = api.get(f"/api/rows/{BATCH}/ARE").json()
    assert rows
    memo_rows = [r for r in rows if r["invoice_no_raw"] == "109678"]
    assert len(memo_rows) == 1
    assert memo_rows[0]["amount"] == "-6225.18"
    assert memo_rows[0]["row_idx"] >= 3


def test_pdf_bytes_served(api: TestClient) -> None:
    groups = api.get(f"/api/groups/{BATCH}").json()
    memo = next(g for g in groups if g["group_id"].endswith("/109678"))
    response = api.get("/api/pdf", params={"batch": BATCH, "member": memo["pdf"]})
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content[:5] == b"%PDF-"


def test_tokens_endpoint_powers_text_layer(api: TestClient) -> None:
    groups = api.get(f"/api/groups/{BATCH}").json()
    memo = next(g for g in groups if g["group_id"].endswith("/109678"))
    tokens = api.get(
        "/api/tokens", params={"batch": BATCH, "member": memo["pdf"]}
    ).json()
    assert tokens, "digital PDF yields native tokens"
    assert all(0 <= v <= 1000 for t in tokens for v in t["bbox"])
    assert any("109678" in t["text"] for t in tokens)


def test_render_png_served(api: TestClient) -> None:
    groups = api.get(f"/api/groups/{BATCH}").json()
    memo = next(g for g in groups if g["group_id"].endswith("/109678"))
    response = api.get(
        "/api/render", params={"batch": BATCH, "member": memo["pdf"], "page": 1}
    )
    assert response.status_code == 200
    assert response.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_decision_lands_in_audit_and_state(api: TestClient) -> None:
    group_id = f"{BATCH}/ARE/109678"
    response = api.post(
        "/api/decision",
        json={
            "group_id": group_id,
            "field": "date",
            "action": "keep_excel",
            "who": "evan",
        },
    )
    assert response.status_code == 200
    decisions = api.get("/api/decisions").json()
    assert any(d["group_id"] == group_id and d["field"] == "date" for d in decisions)
    audit = api.get("/api/audit").json()
    assert any(r["group_id"] == group_id and r["action"] == "keep_excel" for r in audit)


def test_bulk_approve_returns_count_and_sum(api: TestClient) -> None:
    preview = api.get(f"/api/bulk-approve/{BATCH}", params={"triage": "verified"}).json()
    assert preview["count"] > 0
    assert "total" in preview  # count-and-sum confirm (§4 Stage 7)
    confirmed = api.post(
        "/api/bulk-approve",
        json={"batch": BATCH, "triage": "verified", "who": "evan"},
    ).json()
    assert confirmed["approved"] == preview["count"]
    audit = api.get("/api/audit").json()
    approvals = [r for r in audit if r["action"] == "bulk_approve"]
    assert len(approvals) == preview["count"]


def test_edit_decision_then_export_writes_corrected_workbook(api: TestClient) -> None:
    group_id = f"{BATCH}/ARE/109678"
    rows = api.get(f"/api/rows/{BATCH}/ARE").json()
    memo_row = next(r for r in rows if r["invoice_no_raw"] == "109678")
    response = api.post(
        "/api/decision",
        json={
            "group_id": group_id,
            "field": "amount",
            "action": "edit",
            "new_value": "-6225.20",
            "who": "evan",
        },
    )
    assert response.status_code == 200

    export = api.post("/api/export", json={"who": "evan"}).json()
    assert export["workbooks"], "export produced corrected workbooks"
    corrected = next(
        w for w in export["workbooks"] if w["workbook"] == memo_row["workbook"]
    )
    path = Path(corrected["path"])
    assert path.exists()

    import io

    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(path.read_bytes()))
    cell = wb["Sheet1"].cell(row=memo_row["row_idx"], column=12)  # L = Amount
    assert cell.value == -6225.20
    assert cell.comment is not None
