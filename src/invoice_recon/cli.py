"""Command-line interface: `invoice-recon stats` and `invoice-recon preflight`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .dupstore import DuplicateStore
from .preflight import chronological, preflight_zip, record_duplicates, summarize
from .pairing import report_to_dict
from .stats import compute_stats, format_stats


def _zip_paths(paths: list[Path]) -> list[Path]:
    zips: list[Path] = []
    for path in paths:
        if path.is_dir():
            zips.extend(sorted(path.glob("*.zip")))
        else:
            zips.append(path)
    return zips


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="invoice-recon",
        description="Verify accounts-payable Excel ledgers against source invoice PDFs.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    stats = sub.add_parser(
        "stats", help="corpus stats (spec §3.1) for batch zips, read in place"
    )
    stats.add_argument(
        "paths",
        nargs="+",
        type=Path,
        help="batch zips and/or directories containing them",
    )
    preflight = sub.add_parser(
        "preflight",
        help="pre-flight report per batch (spec §4 Stage 0.6, ADR 0020): pairing, "
        "orphans, checksums, cross-batch duplicates",
    )
    preflight.add_argument("paths", nargs="+", type=Path)
    preflight.add_argument(
        "--json", action="store_true", help="emit the PairingReport JSON contract"
    )
    preflight.add_argument(
        "--state",
        type=Path,
        default=None,
        help="path to the persistent cross-batch duplicate store (JSON)",
    )
    run = sub.add_parser(
        "run",
        help="headless end-to-end verification (Stage 8): reports, artifacts, "
        "resumable, zero egress",
    )
    run.add_argument("paths", nargs="+", type=Path)
    run.add_argument("--out", type=Path, required=True, help="outputs directory")
    run.add_argument(
        "--cache", type=Path, default=None, help="render/OCR cache (default: <out>/cache)"
    )
    serve = sub.add_parser(
        "serve",
        help="review UI (visualization only): file list, spreadsheet, PDF "
        "viewer; accepts zip/folder uploads and verifies them in the background",
    )
    serve.add_argument(
        "paths",
        nargs="*",
        type=Path,
        default=[],
        help="optional batch zips/directories to preload (uploads work without them)",
    )
    serve.add_argument("--out", type=Path, required=True, help="outputs directory")
    serve.add_argument(
        "--data", type=Path, default=None, help="uploaded sources dir (default: <out>/data)"
    )
    serve.add_argument("--cache", type=Path, default=None)
    serve.add_argument("--port", type=int, default=8177)
    calibrate = sub.add_parser(
        "calibrate", help="confidence calibration report over run artifacts (§8)"
    )
    calibrate.add_argument("paths", nargs="*", type=Path, default=[])
    calibrate.add_argument("--out", type=Path, required=True, help="outputs directory")
    args = parser.parse_args(argv)

    if args.command == "calibrate":
        from .calibrate import calibration_rows, write_calibration_report

        report_path = args.out / "report" / "calibration.csv"
        write_calibration_report(args.out, report_path)
        for row in calibration_rows(args.out):
            print(f"{row['field']:12} {row['band']:24} {row['verdict']:16} {row['count']}")
        print(f"written: {report_path}")
        return 0

    zips = _zip_paths(args.paths)
    if not zips and args.command != "serve":
        print("no batch zips found", file=sys.stderr)
        return 2

    if args.command == "stats":
        print(format_stats(compute_stats(zips)))
        return 0
    if args.command == "run":
        from .pipeline import run_headless

        summary = run_headless(zips, out_dir=args.out, cache_dir=args.cache)
        print(
            f"{summary.batches} batches, {summary.groups} groups: "
            f"{summary.verified} verified, {summary.verified_mismatch} mismatches, "
            f"{summary.couldnt_verify} for review "
            f"({summary.resumed} resumed, {summary.unmatched_pdfs} unmatched PDFs, "
            f"{summary.unpaired_groups} groups not verified)"
        )
        for gid in summary.mismatched_groups:
            print(f"  MISMATCH: {gid}")
        needs_attention = (
            summary.unmatched_pdfs or summary.unpaired_groups or summary.duplicate_flags
        )
        return 1 if needs_attention else 0
    if args.command == "serve":
        import uvicorn

        from .server import create_app

        app = create_app(
            zip_paths=zips, out_dir=args.out, data_dir=args.data, cache_dir=args.cache
        )
        print(f"review UI: http://127.0.0.1:{args.port}/  (local only — zero egress)")
        uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
        return 0
    return _run_preflight(zips, emit_json=args.json, state=args.state)


def _run_preflight(zips: list[Path], *, emit_json: bool, state: Path | None) -> int:
    reports = chronological([r for z in zips for r in preflight_zip(z)])
    store = DuplicateStore(state)
    attention = False
    payload = []
    for report in reports:
        duplicate_flags = record_duplicates(report, store)
        attention = attention or report.needs_attention or bool(duplicate_flags)
        if emit_json:
            payload.append(report_to_dict(report) | {"duplicate_flags": duplicate_flags})
        else:
            print(summarize(report, duplicate_flags))
    if emit_json:
        print(json.dumps(payload, indent=1))
    if state is not None:
        store.save()
    return 1 if attention else 0


if __name__ == "__main__":
    sys.exit(main())
