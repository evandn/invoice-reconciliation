"""M0 — corpus stats CLI reproduces the structural rows of spec §3.1."""

from pathlib import Path

from invoice_recon.stats import compute_stats, format_stats

from conftest import is_spec_batch


def _spec_zips(zips: list[Path]) -> list[Path]:
    return [p for p in zips if is_spec_batch(p.name[:8])]


def test_stats_reproduce_spec_3_1(corpus_zips: list[Path]) -> None:
    stats = compute_stats(_spec_zips(corpus_zips))
    assert stats.batches == 26
    assert stats.entity_folders == 129
    assert stats.workbooks == 132
    assert stats.supplements == 3
    assert stats.ledger_rows == 1603
    assert stats.pdfs == 1266
    assert stats.rows_per_batch == (14, 142)
    assert stats.pdfs_per_batch == (11, 117)
    assert set(stats.entities) == {"AFI", "AGR", "ARE", "SLF", "SWF", "KWF"}
    # 172/174 measured on the corpus during M0 — spec v4 said 171/173, off by
    # one; the corpus wins (spec §0.1.7). See spec §3.1 correction note.
    assert stats.payee_codes == 172
    assert stats.vendor_strings == 174
    assert stats.checksums_ok == 132
    assert stats.warning_count == 2  # the 04212026 workbook-name mismatches


def test_stats_render_as_text(corpus_zips: list[Path]) -> None:
    text = format_stats(compute_stats(_spec_zips(corpus_zips)))
    assert "26" in text and "1,603" in text and "1,266" in text
