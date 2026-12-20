"""ADR 0020 end to end, on doctored copies of the synthetic demo batch.

Corpus-free: the fixture zips are built from ``demo/08182026Payables.zip`` (the
committed synthetic batch), keeping only its CST folder and changing file names
the way real batches go wrong:

* ``08182026`` (confirmed guess): Harborview's PDF loses the ``HW`` of
  ``HW448120`` from its file name; the PDF itself prints ``HW448120``.
  Juniper's PDF (``417408``) is removed, so that record has no PDF; an extra
  PDF that no ledger row names is added; and a second file ending in ``73102``
  makes that record match two PDFs.
* ``08192026`` (wrong file name): the file named for Harborview
  (``…Ser448120.pdf``) is really Lakeshore's invoice (``30518``), and
  Lakeshore's own PDF is removed. Content pairs it with Lakeshore — the record
  it prints — and Harborview is left without a PDF.
* ``08202026`` (swapped contents): Lakeshore's and Copper State's files keep
  their correct names but hold each other's invoice. File names pair them, so
  nothing re-pairs; each record gets a hint naming the record its PDF prints.

Each problem must show up on its own item while every other record verifies.
"""

import csv
import time
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from invoice_recon.pipeline import RunSummary, run_headless

DEMO = Path(__file__).resolve().parent.parent / "demo" / "08182026Payables.zip"
CST = "08182026Payables/08182026CSTPayable/"
HARBORVIEW = CST + "cstcalgbHarborviewWasteSerHW448120.pdf"
HARBORVIEW_GUESS = CST + "cstcalgbHarborviewWasteSer448120.pdf"
LAKESHORE = CST + "cstcalgbLakeshoreWindowCle30518.pdf"
COPPER_STATE = CST + "cstnvlasCopperStatePlumbin31902.pdf"
JUNIPER = CST + "cstnvlasJuniperPressureWas417408.pdf"
SILVER_FORK = CST + "cstnvlasSilverForkPoolServ73155.pdf"
ALIEN = CST + "cstnvlasSilverForkPoolServ73199.pdf"
SILVER_FORK_102 = CST + "cstnvhenSilverForkPoolServ73102.pdf"
DUPLICATE = CST + "cstnvhenSilverForkCopy73102.pdf"


def _doctor(dest: Path, date: str, plan: dict[str, str | None]) -> Path:
    """Copy the demo's CST folder into ``dest/<date>Payables.zip``.

    ``plan`` maps a target member name to the demo member whose bytes it gets;
    demo members not used as a source are copied as they are, except those
    mapped to ``None`` (removed)."""
    out = dest / f"{date}Payables.zip"
    with zipfile.ZipFile(DEMO) as src, zipfile.ZipFile(out, "w") as dst:
        members = [n for n in src.namelist() if n.startswith(CST) and not n.endswith("/")]
        removed = {k for k, v in plan.items() if v is None}
        renamed_sources = {v for v in plan.values() if v is not None}
        for name in members:
            if name in removed or name in renamed_sources:
                continue
            dst.writestr(name.replace("08182026", date), src.read(name))
        for target, source in plan.items():
            if source is not None:
                dst.writestr(target.replace("08182026", date), src.read(source))
    return out


@pytest.fixture(scope="module")
def zips(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path, Path]:
    if not DEMO.exists():
        pytest.skip("demo batch not present")
    root = tmp_path_factory.mktemp("doctored")
    confirmed = _doctor(
        root,
        "08182026",
        {
            HARBORVIEW: None,
            HARBORVIEW_GUESS: HARBORVIEW,
            JUNIPER: None,
            ALIEN: SILVER_FORK,
            SILVER_FORK: SILVER_FORK,
            DUPLICATE: SILVER_FORK_102,
            SILVER_FORK_102: SILVER_FORK_102,
        },
    )
    unconfirmed = _doctor(
        root,
        "08192026",
        {HARBORVIEW: None, LAKESHORE: None, HARBORVIEW_GUESS: LAKESHORE},
    )
    swapped = _doctor(root, "08202026", {LAKESHORE: COPPER_STATE, COPPER_STATE: LAKESHORE})
    return confirmed, unconfirmed, swapped


@pytest.fixture(scope="module")
def headless(
    zips: tuple[Path, Path, Path], tmp_path_factory: pytest.TempPathFactory
) -> tuple[RunSummary, Path]:
    out = tmp_path_factory.mktemp("out")
    summary = run_headless(list(zips), out_dir=out, cache_dir=out / "cache")
    return summary, out


def _csv(out: Path, date: str) -> list[dict[str, str]]:
    with (out / "report" / f"{date}.csv").open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def test_headless_verifies_everything_else(headless: tuple[RunSummary, Path]) -> None:
    summary, _ = headless
    # 11 CST groups each: 08182026 has one record with no PDF and one with
    # two; 08192026 has one with no PDF; 08202026 pairs all 11 by file name.
    assert summary.groups == 9 + 10 + 11
    assert summary.unmatched_pdfs == 1  # the alien PDF
    assert summary.unpaired_groups == 3  # Juniper, Silver Fork 73102 / Lakeshore
    assert summary.verified + summary.verified_mismatch + summary.couldnt_verify == 30


def test_headless_report_rows(headless: tuple[RunSummary, Path]) -> None:
    _, out = headless
    rows = _csv(out, "08182026")
    by_triage: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        by_triage.setdefault(row["triage"], []).append(row)
    assert [r["pdf"] for r in by_triage["UNMATCHED-PDF"]] == [ALIEN]
    assert [r["invoice_no"] for r in by_triage["NO-PDF"]] == ["417408"]
    assert [r["invoice_no"] for r in by_triage["MULTIPLE-PDFS"]] == ["73102"]
    harborview = next(r for r in rows if r["invoice_no"] == "HW448120")
    assert harborview["pdf"] == HARBORVIEW_GUESS
    assert harborview["triage"] == "verified"  # the PDF prints HW448120


def test_misnamed_file_pairs_with_the_record_it_prints(
    headless: tuple[RunSummary, Path],
) -> None:
    _, out = headless
    rows = _csv(out, "08192026")
    lakeshore = next(r for r in rows if r["invoice_no"] == "30518")
    assert lakeshore["pdf"] == HARBORVIEW_GUESS.replace("08182026", "08192026")
    assert lakeshore["triage"] == "verified"
    assert [r["invoice_no"] for r in rows if r["triage"] == "NO-PDF"] == ["HW448120"]


def test_content_pairs_are_stored_and_resumed(
    zips: tuple[Path, Path, Path], headless: tuple[RunSummary, Path]
) -> None:
    first, out = headless
    assert (out / "artifacts" / "08182026" / "CST" / "content-pairs.json").exists()
    # A second run reads them back: same pairing, nothing re-verified.
    second = run_headless(list(zips), out_dir=out, cache_dir=out / "cache")
    assert second.groups == first.groups
    assert second.resumed == second.groups


@pytest.fixture(scope="module")
def api(zips: tuple[Path, Path, Path], headless: tuple[RunSummary, Path]) -> TestClient:
    from invoice_recon.server import create_app

    _, out = headless
    app = create_app(zip_paths=list(zips), out_dir=out, cache_dir=out / "cache")
    client = TestClient(app)
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        sources = client.get("/api/sources").json()["sources"]
        if all(s["status"]["state"] in ("done", "error") for s in sources):
            return client
        time.sleep(0.2)
    raise AssertionError("background verification did not settle in time")


def test_api_sources_counts(api: TestClient) -> None:
    sources = {s["batch"]: s for s in api.get("/api/sources").json()["sources"]}
    for date, unmatched in (("08182026", 1), ("08192026", 0)):
        source = sources[date]
        assert source["status"]["state"] == "done"
        assert source["status"]["unmatched_pdfs"] == unmatched
        (cst,) = source["folders"]
        assert cst["unmatched_pdfs"] == unmatched
        # Every record is counted once: the one without a PDF is a review item.
        assert cst["counts"]["match"] + cst["counts"]["review"] == 11


def test_api_folder_payload_confirmed(api: TestClient) -> None:
    payload = api.get("/api/folder/08182026/CST").json()
    assert payload["preflight"]["needs_attention"] is True
    assert payload["preflight"]["orphan_pdfs"] == [ALIEN]
    # The several-PDF record comes structured, not as raw failure text.
    (multi,) = payload["preflight"]["multi_pdf_groups"]
    assert multi["invoice_no"] == "73102"
    assert set(multi["pdfs"]) == {SILVER_FORK_102, DUPLICATE}
    assert payload["preflight"]["hard_failures"] == []
    groups = {g["invoice_no"]: g for g in payload["groups"]}
    juniper = groups["417408"]
    assert juniper["verifiable"] is False and juniper["pdf"] is None
    harborview = groups["HW448120"]
    assert harborview["verifiable"] is True and harborview["tier"] == "guess"
    evidence = harborview["result"]["evidence"]
    assert evidence["pairing_tier"] == "guess"
    assert evidence["guess_confirmed"] is True
    assert groups["73102"]["verifiable"] is False and groups["73102"]["pdf"] is None
    assert all(g["verifiable"] for k, g in groups.items() if k not in ("417408", "73102"))


def test_api_folder_payload_misnamed_file(api: TestClient) -> None:
    payload = api.get("/api/folder/08192026/CST").json()
    groups = {g["invoice_no"]: g for g in payload["groups"]}
    assert groups["30518"]["tier"] == "guess"
    assert groups["30518"]["result"]["evidence"]["guess_confirmed"] is True
    assert groups["HW448120"]["pdf"] is None


def test_api_hints_at_swapped_files(api: TestClient) -> None:
    payload = api.get("/api/folder/08202026/CST").json()
    hints = {g["invoice_no"]: g["may_belong_to"] for g in payload["groups"]}
    assert hints.pop("30518") == "31902"
    assert hints.pop("31902") == "30518"
    assert set(hints.values()) == {None}  # nobody else gets a hint


def test_api_serves_pdfs_offered_for_a_manual_check(api: TestClient) -> None:
    for member in (ALIEN, DUPLICATE):
        response = api.get("/api/pdf", params={"batch": "08182026", "member": member})
        assert response.status_code == 200
        assert response.content.startswith(b"%PDF")
