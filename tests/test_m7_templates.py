"""M7 — per-payee-code template memory (§10): T23 alias-quieting,
subset_billing learning, versioning."""

import zipfile
from pathlib import Path

from invoice_recon.ledger import FolderLedger
from invoice_recon.templates import TemplateStore


def test_template_round_trip_and_versioning(tmp_path: Path) -> None:
    store = TemplateStore(tmp_path)
    t0 = store.load("hod001")
    assert t0.invoices_seen == 0 and t0.version == 0

    store.record_verified(
        "hod001", vendor_ledger_name="Hodgdon Group Realty, Inc.", subset_billing=True
    )
    t1 = store.load("hod001")
    assert t1.invoices_seen == 1
    assert t1.subset_billing
    assert "Hodgdon Group Realty, Inc." in t1.vendor_ledger_names
    assert t1.version == 1

    reloaded = TemplateStore(tmp_path).load("hod001")
    assert reloaded.subset_billing and reloaded.version == 1


def test_t23_alias_quieting(
    corpus_ledgers: dict[str, FolderLedger], tmp_path: Path
) -> None:
    """Wendt vs printed *Hidden Eye*: informational flag once; after the human
    confirms the alias, the same invoice verifies silently (spec §10, T23)."""
    from invoice_recon.extract import extract_native
    from invoice_recon.fields import FieldCandidates
    from invoice_recon.pairing import build_groups, pair_folder
    from invoice_recon.vendor import alias_variants
    from invoice_recon.verify import _verify_vendor

    hes_folder = next(
        (key, led)
        for key, led in corpus_ledgers.items()
        if any(r.payee_code == "hes001" for r in led.rows)
    )
    key, ledger = hes_folder
    report = pair_folder(ledger)
    groups = build_groups(ledger)
    pairing = next(
        g for g in report.groups if groups[g.invoice_no_raw].payee_code == "hes001"
    )
    assert pairing.pdf is not None
    with zipfile.ZipFile(ledger.folder.zip_path) as zf:
        cands = FieldCandidates(extract_native(zf.read(pairing.pdf)))
    group = groups[pairing.invoice_no_raw]

    store = TemplateStore(tmp_path)
    ledger_aliases = alias_variants(group.vendor)

    # First occurrence: ledger says Wendt, PDF prints Hidden Eye → soft flag.
    before = _verify_vendor(
        group, ledger_aliases | store.aliases_for("hes001"), cands, None
    )
    assert before.verdict == "unverified"

    # Human confirms the printed name as an alias for the code.
    store.confirm_alias("hes001", "Hidden Eye")

    after = _verify_vendor(
        group, ledger_aliases | store.aliases_for("hes001"), cands, None
    )
    assert after.verdict == "match"  # silent from now on


def test_subset_billing_learned_quiets_flag(tmp_path: Path) -> None:
    store = TemplateStore(tmp_path)
    assert not store.load("hod001").subset_billing  # first occurrence → soft flag
    store.record_verified("hod001", subset_billing=True)
    assert store.load("hod001").subset_billing  # auto-quiet from now on
