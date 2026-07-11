"""Command-line interface. M0 ships `invoice-recon stats`."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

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
    args = parser.parse_args(argv)

    zips = _zip_paths(args.paths)
    if not zips:
        print("no batch zips found", file=sys.stderr)
        return 2
    print(format_stats(compute_stats(zips)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
