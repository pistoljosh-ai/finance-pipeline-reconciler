"""Command-line interface for the branch P&L reconciler."""

from __future__ import annotations

import argparse
import sys
from decimal import Decimal
from pathlib import Path

from reconciler.config import (
    DEFAULT_MATERIAL_THRESHOLD,
    DEFAULT_ROUNDING_TOLERANCE,
    ReconConfig,
)
from reconciler.engine import run_reconciliation
from reconciler.money import format_money
from reconciler.reports import write_artifacts


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="reconcile",
        description=(
            "Build the Northstar Field Services branch P&L from messy source extracts "
            "and prove penny-level parity against the legacy baseline."
        ),
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Run the pipeline and write artifacts")
    run_parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path("data/sample"),
        help="Directory containing source CSVs (default: data/sample)",
    )
    run_parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("out"),
        help="Directory for variance brief, exceptions, and JSON summary (default: out)",
    )
    run_parser.add_argument(
        "--sql-dir",
        type=Path,
        default=None,
        help="Directory containing modular SQL models (default: ./sql)",
    )
    run_parser.add_argument(
        "--rounding-tolerance",
        type=Decimal,
        default=DEFAULT_ROUNDING_TOLERANCE,
        help="Absolute variance at or below this amount is ROUNDING_DELTA (default: 0.02)",
    )
    run_parser.add_argument(
        "--material-threshold",
        type=Decimal,
        default=DEFAULT_MATERIAL_THRESHOLD,
        help="Absolute variance at or above this amount is flagged material (default: 1.00)",
    )
    run_parser.add_argument(
        "--strict",
        action="store_true",
        help="Return exit code 1 when material variances or missing lines are present",
    )
    return parser


def _print_run_summary(result, paths: dict[str, Path]) -> None:
    summary = result.summary
    counts = summary["status_counts"]
    print(f"{result.company} parallel-run reconciliation")
    print(f"Rows checked:     {summary['rows_checked']}")
    print(f"Match rate:       {summary['match_rate_pct']}%")
    print(f"Total net delta:  {format_money(summary['total_net_delta'])}")
    print(
        "Status counts:    "
        f"MATCH={counts['MATCH']}  "
        f"ROUNDING_DELTA={counts['ROUNDING_DELTA']}  "
        f"MATERIAL_VARIANCE={counts['MATERIAL_VARIANCE']}  "
        f"MISSING_IN_NEW={counts['MISSING_IN_NEW']}  "
        f"MISSING_IN_LEGACY={counts['MISSING_IN_LEGACY']}"
    )
    print(f"Cutover verdict:  {summary['cutover_verdict']}")
    print(f"Wrote {paths['variance_brief']}")
    print(f"Wrote {paths['exceptions']}")
    print(f"Wrote {paths['summary']}")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command != "run":
        parser.error(f"Unknown command: {args.command}")

    try:
        config = ReconConfig(
            rounding_tolerance=args.rounding_tolerance,
            material_threshold=args.material_threshold,
            strict=args.strict,
        )
        result = run_reconciliation(
            data_dir=args.data_dir,
            config=config,
            sql_dir=args.sql_dir,
        )
        paths = write_artifacts(args.out_dir, result)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    _print_run_summary(result, paths)
    return result.exit_code()
