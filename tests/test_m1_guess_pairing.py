"""ADR 0020 — the guess pairing tier and per-group verifiability (corpus-free).

When file names leave a record and a PDF unmatched (AP dropped the id's letters,
``IN50410`` → ``…Acme50410.pdf``; a typo; swapped files), tier 3
pairs them by content: the PDF prints the full id and the amount or vendor
agrees, one-to-one, between what tiers 1–2 left on *both* sides. Verification
is faked here; the integration tests run it for real.
"""

import zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path

from invoice_recon.artifacts import ArtifactStore
from invoice_recon.contentpair import (
    find_content_pairs,
    resolve_content_pairs,
    stored_content_pairs,
)
from invoice_recon.invmatch import confirms_full_id
from invoice_recon.ledger import FolderLedger, LedgerRow, ParsedWorkbook, WorkbookChecksum
from invoice_recon.pairing import PairingReport, build_groups, pair_folder
from invoice_recon.verify import FieldVerdict, GroupResult
from invoice_recon.zipwalk import EntityFolder

FOLDER = "01052026XYZPayable"


def _row(idx: int, invoice_no: str, amount: str = "100.00", vendor: str = "Acme") -> LedgerRow:
    return LedgerRow(
        workbook=f"{FOLDER}.xlsx",
        row_idx=idx,
        location=None,
        city_raw=None,
        st=None,
        invoice_date=date(2026, 12, 14),
        vendor_raw=vendor,
        payee_code_raw="acm001",
        property_raw="xyzabcde",
        expense_account="71305-000",
        batch_no=None,
        invoice_no_raw=invoice_no,
        amount=Decimal(amount),
        control=None,
        batch=None,
        unlabeled=(),
    )


def _ledger(ids: list[str], pdfs: list[str], rows: list[LedgerRow] | None = None) -> FolderLedger:
    rows = rows if rows is not None else [_row(i + 3, gid) for i, gid in enumerate(ids)]
    total = sum((r.amount for r in rows), Decimal(0))
    folder = EntityFolder(
        zip_path=Path("01052026Payables.zip"),
        batch_date="01052026",
        folder=FOLDER,
        folder_date="01052026",
        entity="XYZ",
        xlsx_names=(f"01052026Payables/{FOLDER}/{FOLDER}.xlsx",),
        pdf_names=tuple(f"01052026Payables/{FOLDER}/{p}" for p in pdfs),
    )
    workbook = ParsedWorkbook(
        member_name=folder.xlsx_names[0],
        workbook=f"{FOLDER}.xlsx",
        is_supplement=False,
        rows=tuple(rows),
        total_row_idx=len(rows) + 3,
        checksum=WorkbookChecksum(
            workbook=f"{FOLDER}.xlsx",
            expected=total,
            cached=total,
            ok=True,
            exact=True,
            formula="=SUM(L3:L9)",
            formula_ok=True,
        ),
    )
    return FolderLedger(folder=folder, workbooks=(workbook,))


def _member(name: str) -> str:
    return f"01052026Payables/{FOLDER}/{name}"


def _pairs_of(report: PairingReport) -> dict[str, tuple[str | None, str]]:
    return {
        g.invoice_no_raw: (g.pdf.rsplit("/", 1)[-1] if g.pdf else None, g.tier)
        for g in report.groups
    }


# -- applying content pairs (pure) -------------------------------------------


def test_content_pair_applies_as_guess() -> None:
    ledger = _ledger(
        ["IN50410", "71001"], ["xyzabcdeAcme50410.pdf", "xyzabcdeBirch71001.pdf"]
    )
    assert pair_folder(ledger).orphan_groups == ("IN50410",)  # file names alone
    report = pair_folder(ledger, {"IN50410": _member("xyzabcdeAcme50410.pdf")})
    assert _pairs_of(report) == {
        "IN50410": ("xyzabcdeAcme50410.pdf", "guess"),
        "71001": ("xyzabcdeBirch71001.pdf", "exact"),
    }
    assert report.orphan_pdfs == () and report.orphan_groups == ()
    assert not report.needs_attention  # a guess is shown per record, not as a problem


def test_stale_content_pair_never_overrides_a_file_name_match() -> None:
    ledger = _ledger(["71001", "71002"], ["xyzabcdeBirch71001.pdf"])
    report = pair_folder(
        ledger,
        {"71001": _member("other.pdf"), "71002": _member("xyzabcdeBirch71001.pdf")},
    )
    assert _pairs_of(report) == {
        "71001": ("xyzabcdeBirch71001.pdf", "exact"),
        "71002": (None, "none"),
    }


# -- finding content pairs ----------------------------------------------------


def _verdict(verdict: str, detail: str = "") -> FieldVerdict:
    return FieldVerdict(verdict, 0.95 if verdict == "match" else 0.3, detail)  # type: ignore[arg-type]


def _result(
    gid: str, number: str | None = "exact", amount: str = "match", vendor: str = "unverified"
) -> GroupResult:
    return GroupResult(
        group_id=f"01052026/XYZ/{gid}",
        invoice_no_raw=gid,
        payee_code="acm001",
        vendor="Acme",
        pdf="x.pdf",
        route="digital",
        expected_total=Decimal("100.00"),
        verdicts={
            "invoice_no": _verdict("match", number) if number else _verdict("unverified"),
            "amount": _verdict(amount),
            "date": _verdict("match"),
            "vendor": _verdict(vendor),
        },
        amount_ladder_step=1,
        triage="verified",
    )


def _zip(tmp_path: Path, pdfs: list[str]) -> zipfile.ZipFile:
    path = tmp_path / "01052026Payables.zip"
    with zipfile.ZipFile(path, "w") as zf:
        for name in pdfs:
            zf.writestr(_member(name), f"%PDF {name}")
    return zipfile.ZipFile(path)


def _find(
    tmp_path: Path, ids: list[str], pdfs: list[str], prints: dict[str, GroupResult]
) -> dict[str, str]:
    """Content pairs where ``prints[(pdf)]`` says what verifying ``gid``
    against that PDF finds (default: nothing)."""
    ledger = _ledger(ids, pdfs)
    zf = _zip(tmp_path, pdfs)

    def verify(gid: str, member: str, data: bytes, sha: str) -> GroupResult:
        return prints.get(f"{gid}@{fileName(member)}", _result(gid, number=None, amount="mismatch"))

    found = find_content_pairs(pair_folder(ledger), build_groups(ledger), zf, verify)
    return {gid: fileName(pdf) for gid, (pdf, _, _) in found.items()}


def fileName(member: str) -> str:
    return member.rsplit("/", 1)[-1]


def test_content_match_needs_full_id_and_amount_or_vendor(tmp_path: Path) -> None:
    pdfs = ["a.pdf", "b.pdf", "c.pdf", "d.pdf"]
    ids = ["IN50410", "IN50411", "IN50412", "IN50413"]
    found = _find(
        tmp_path,
        ids,
        pdfs,
        {
            "IN50410@a.pdf": _result("IN50410"),  # id + amount
            "IN50411@b.pdf": _result("IN50411", amount="mismatch", vendor="match"),
            "IN50412@c.pdf": _result("IN50412", amount="mismatch"),  # id alone
            "IN50413@d.pdf": _result("IN50413", number="prefix"),  # letters dropped
        },
    )
    assert found == {"IN50410": "a.pdf", "IN50411": "b.pdf"}


def test_content_match_resolves_swapped_file_names(tmp_path: Path) -> None:
    # Each file is named for the other record; content decides.
    found = _find(
        tmp_path,
        ["IN50411", "IN50412"],
        ["xyzabcdeAcme50411.pdf", "xyzabcdeAcme50412.pdf"],
        {
            "IN50411@xyzabcdeAcme50412.pdf": _result("IN50411"),
            "IN50412@xyzabcdeAcme50411.pdf": _result("IN50412"),
        },
    )
    assert found == {
        "IN50411": "xyzabcdeAcme50412.pdf",
        "IN50412": "xyzabcdeAcme50411.pdf",
    }


def test_content_match_is_one_to_one(tmp_path: Path) -> None:
    # Two PDFs pass for one record → neither pairs.
    assert _find(
        tmp_path,
        ["IN50410"],
        ["a.pdf", "b.pdf"],
        {"IN50410@a.pdf": _result("IN50410"), "IN50410@b.pdf": _result("IN50410")},
    ) == {}
    # One PDF passes for two records → neither pairs.
    assert _find(
        tmp_path,
        ["IN50410", "IN50411"],
        ["a.pdf"],
        {"IN50410@a.pdf": _result("IN50410"), "IN50411@a.pdf": _result("IN50411")},
    ) == {}


def test_short_ids_are_never_content_matched(tmp_path: Path) -> None:
    # `92` prints in addresses and quantities: too short to trust.
    assert _find(tmp_path, ["92"], ["a.pdf"], {"92@a.pdf": _result("92")}) == {}


def test_an_unreadable_pdf_pairs_with_nothing(tmp_path: Path) -> None:
    ledger = _ledger(["IN50410", "IN50411"], ["bad.pdf", "good.pdf"])
    zf = _zip(tmp_path, ["bad.pdf", "good.pdf"])

    def verify(gid: str, member: str, data: bytes, sha: str) -> GroupResult:
        if member.endswith("bad.pdf"):
            raise ValueError("broken PDF")
        return _result(gid) if gid == "IN50411" else _result(gid, number=None)

    found = find_content_pairs(pair_folder(ledger), build_groups(ledger), zf, verify)
    assert {gid: fileName(pdf) for gid, (pdf, _, _) in found.items()} == {"IN50411": "good.pdf"}


def test_content_pairs_are_stored_and_reused(tmp_path: Path) -> None:
    ledger = _ledger(["IN50410"], ["xyzabcdeAcme50410.pdf"])
    zf = _zip(tmp_path, ["xyzabcdeAcme50410.pdf"])
    store = ArtifactStore(tmp_path / "artifacts")
    calls: list[str] = []

    def verify(gid: str, member: str, data: bytes, sha: str) -> GroupResult:
        calls.append(gid)
        return _result(gid)

    report, groups = pair_folder(ledger), build_groups(ledger)
    first = resolve_content_pairs(report, groups, zf, store, verify)
    again = resolve_content_pairs(report, groups, zf, store, verify)
    assert first == again == {"IN50410": _member("xyzabcdeAcme50410.pdf")}
    assert calls == ["IN50410"]  # the second call read nothing
    assert stored_content_pairs(report, groups, tmp_path / "01052026Payables.zip", store) == first


def test_orphans_surface_without_stopping_other_groups() -> None:
    ledger = _ledger(
        ["71001", "71002"],
        ["xyzabcdeBirch71001.pdf", "xyzabcdeCedar9988123.pdf"],
    )
    report = pair_folder(ledger)
    assert report.needs_attention
    assert report.orphan_groups == ("71002",)
    assert report.orphan_pdfs == (f"01052026Payables/{FOLDER}/xyzabcdeCedar9988123.pdf",)
    verifiable = {g.invoice_no_raw: g.verifiable for g in report.groups}
    assert verifiable == {"71001": True, "71002": False}


def test_heterogeneous_group_is_not_verifiable() -> None:
    rows = [_row(3, "71001", vendor="Acme"), _row(4, "71001", vendor="Other Co")]
    report = pair_folder(_ledger([], ["xyzabcdeBirch71001.pdf"], rows=rows))
    (group,) = report.groups
    assert group.pdf is not None and not group.verifiable
    assert report.needs_attention and report.hard_failures


def test_record_claimed_by_two_pdfs_is_not_an_orphan() -> None:
    # Both stems end in the id: a hard failure for a human, not "no PDF".
    pdfs = ["xyzabcdeBirch71001.pdf", "xyzabcdeCopy71001.pdf", "xyzabcdeEdge71002.pdf"]
    report = pair_folder(_ledger(["71001", "71002"], pdfs))
    groups = {g.invoice_no_raw: g for g in report.groups}
    assert groups["71001"].pdf is None and not groups["71001"].verifiable
    assert "71001" not in report.orphan_groups
    assert any("multiple PDFs" in f for f in report.hard_failures)
    ((gid, claimed),) = report.multi_pdf_groups
    assert gid == "71001" and len(claimed) == 2
    assert groups["71002"].verifiable


def test_only_tiers_that_keep_the_letters_confirm_a_guess() -> None:
    assert confirms_full_id("match", "exact")
    assert confirms_full_id("match", "case")
    assert confirms_full_id("match", "separator")  # IN-50410 printed
    assert not confirms_full_id("match", "prefix")  # INV stripped — letters unproven
    assert not confirms_full_id("match", "leading-zero")
    assert not confirms_full_id("unverified", "ledger id not found in PDF")
