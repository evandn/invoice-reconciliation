"""M5 — T28 (headless, zero egress) + §5.3 resumability."""

import socket
from pathlib import Path

import pytest

from invoice_recon.pipeline import run_headless

from conftest import is_spec_batch

CACHE = Path(__file__).parent / ".cache"


def test_t28_headless_run_no_egress(
    corpus_zips: list[Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_egress(*args: object, **kwargs: object) -> None:
        raise AssertionError("network egress attempted during headless run (T28)")

    monkeypatch.setattr(socket, "create_connection", no_egress)
    monkeypatch.setattr(socket.socket, "connect", no_egress)

    out = tmp_path / "outputs"
    spec_zips = [p for p in corpus_zips if is_spec_batch(p.name[:8])]
    summary = run_headless(spec_zips, out_dir=out, cache_dir=CACHE)

    assert summary.batches == 26
    assert summary.folders == 129
    assert summary.groups == 1266
    assert summary.unmatched_pdfs == 0
    assert summary.unpaired_groups == 0
    assert summary.duplicate_flags == 0
    assert summary.verified + summary.verified_mismatch + summary.couldnt_verify == 1266
    # The residue is small and every mismatch is a real, grounded discrepancy
    # (the 13 HGR keying-error amount mismatches of ADR 0019 plus the genuine
    # date mismatches).
    assert summary.verified_mismatch <= 25
    assert summary.verified >= 1100

    reports = sorted((out / "report").glob("*.csv"))
    assert len(reports) == 26
    assert (out / "summary.json").exists()
    assert (out / "artifacts").is_dir()

    # Resumability (§5.3): a second run re-verifies nothing.
    second = run_headless(spec_zips, out_dir=out, cache_dir=CACHE)
    assert second.resumed == 1266
    assert second.groups == 1266
