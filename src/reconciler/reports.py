"""Write executive, accounting, and machine-readable reconciliation artifacts."""

from __future__ import annotations

import csv
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

from reconciler.engine import ReconciliationResult
from reconciler.money import format_money, money_to_str

EXCEPTION_FIELDS = (
    "branch_code",
    "branch_name",
    "region",
    "period",
    "pnl_category",
    "pnl_section",
    "legacy_amount",
    "new_amount",
    "variance",
    "abs_variance",
    "status",
    "is_material",
    "notes",
)

STATUS_NOTES = {
    "ROUNDING_DELTA": "Within configured rounding tolerance; document and accept or true-up.",
    "MATERIAL_VARIANCE": (
        "Absolute variance exceeds rounding tolerance; investigate before cutover."
    ),
    "MISSING_IN_NEW": "Line exists on the legacy baseline only; confirm mapping or retirement.",
    "MISSING_IN_LEGACY": (
        "Line exists on the new mart only; confirm the legacy workbook omitted it."
    ),
}


def _json_default(value: object) -> object:
    if isinstance(value, Decimal):
        return money_to_str(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def write_exceptions_csv(path: Path, exceptions: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=EXCEPTION_FIELDS)
        writer.writeheader()
        for row in exceptions:
            writer.writerow(
                {
                    "branch_code": row["branch_code"],
                    "branch_name": row["branch_name"] or "",
                    "region": row["region"] or "",
                    "period": row["period"],
                    "pnl_category": row["pnl_category"],
                    "pnl_section": row["pnl_section"],
                    "legacy_amount": money_to_str(row["legacy_amount"]) or "",
                    "new_amount": money_to_str(row["new_amount"]) or "",
                    "variance": money_to_str(row["variance"]),
                    "abs_variance": money_to_str(row["abs_variance"]),
                    "status": row["status"],
                    "is_material": str(row["is_material"]).lower(),
                    "notes": STATUS_NOTES.get(row["status"], ""),
                }
            )


def write_summary_json(path: Path, result: ReconciliationResult) -> None:
    payload = {
        "company": result.company,
        "generated_at": result.generated_at,
        "data_dir": result.data_dir,
        "sql_dir": result.sql_dir,
        "tolerances": {
            "rounding_tolerance": money_to_str(result.config.rounding_tolerance),
            "material_threshold": money_to_str(result.config.material_threshold),
        },
        "strict": result.config.strict,
        "summary": result.summary,
        "exceptions": [
            {
                "branch_code": row["branch_code"],
                "period": row["period"],
                "pnl_category": row["pnl_category"],
                "legacy_amount": money_to_str(row["legacy_amount"]),
                "new_amount": money_to_str(row["new_amount"]),
                "variance": money_to_str(row["variance"]),
                "status": row["status"],
                "is_material": row["is_material"],
            }
            for row in result.exceptions
        ],
    }
    path.write_text(
        json.dumps(payload, indent=2, default=_json_default) + "\n",
        encoding="utf-8",
    )


def _markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    line = "| " + " | ".join(headers) + " |"
    sep = "| " + " | ".join("---" for _ in headers) + " |"
    body = ["| " + " | ".join(row) + " |" for row in rows]
    return "\n".join([line, sep, *body])


def render_variance_brief(result: ReconciliationResult) -> str:
    summary = result.summary
    counts = summary["status_counts"]
    material_rows = [
        row
        for row in result.rows
        if row["status"] in {"MATERIAL_VARIANCE", "MISSING_IN_NEW", "MISSING_IN_LEGACY"}
        or row["is_material"]
    ]
    top_rows = material_rows[:10]
    exception_table_rows = [
        [
            row["branch_code"],
            row["period"],
            row["pnl_category"],
            format_money(row["legacy_amount"]),
            format_money(row["new_amount"]),
            format_money(row["variance"]),
            row["status"],
        ]
        for row in top_rows
    ]
    if not exception_table_rows:
        exception_table_rows = [["—", "—", "—", "—", "—", "—", "None"]]

    rounding_rows = [row for row in result.exceptions if row["status"] == "ROUNDING_DELTA"]
    rounding_table = [
        [
            row["branch_code"],
            row["period"],
            row["pnl_category"],
            format_money(row["legacy_amount"]),
            format_money(row["new_amount"]),
            format_money(row["variance"]),
        ]
        for row in rounding_rows
    ]

    lines = [
        f"# {result.company} — Branch P&L Parallel-Run Variance Brief",
        "",
        f"**Generated:** {result.generated_at}  ",
        f"**Data directory:** `{result.data_dir}`  ",
        f"**Rounding tolerance:** {format_money(result.config.rounding_tolerance)}  ",
        f"**Material threshold:** {format_money(result.config.material_threshold)}  ",
        f"**Strict gating:** {'on' if result.config.strict else 'off'}  ",
        f"**Cutover readiness:** {summary['cutover_verdict']}",
        "",
        "## Summary metrics",
        "",
        _markdown_table(
            ["Metric", "Value"],
            [
                ["Rows checked", str(summary["rows_checked"])],
                ["Penny matches", str(summary["match_count"])],
                ["Match rate", f"{summary['match_rate_pct']}%"],
                ["Within policy (match + rounding)", f"{summary['within_policy_rate_pct']}%"],
                ["Total net delta (new − legacy)", format_money(summary["total_net_delta"])],
                ["Total absolute delta", format_money(summary["total_abs_delta"])],
                ["MATCH", str(counts["MATCH"])],
                ["ROUNDING_DELTA", str(counts["ROUNDING_DELTA"])],
                ["MATERIAL_VARIANCE", str(counts["MATERIAL_VARIANCE"])],
                ["MISSING_IN_NEW", str(counts["MISSING_IN_NEW"])],
                ["MISSING_IN_LEGACY", str(counts["MISSING_IN_LEGACY"])],
            ],
        ),
        "",
        "## Top material exceptions",
        "",
        (
            "These lines block cutover until FP&A and accounting sign off. "
            "Variance is new pipeline minus legacy baseline."
        ),
        "",
        _markdown_table(
            [
                "Branch",
                "Period",
                "P&L category",
                "Legacy",
                "New",
                "Variance",
                "Status",
            ],
            exception_table_rows,
        ),
        "",
        "## Rounding deltas",
        "",
    ]
    if rounding_table:
        lines.append(
            _markdown_table(
                ["Branch", "Period", "P&L category", "Legacy", "New", "Variance"],
                rounding_table,
            )
        )
    else:
        lines.append("No rounding deltas were detected.")
    lines.extend(
        [
            "",
            "## Cutover readiness verdict",
            "",
            summary["cutover_verdict"] + ".",
            "",
            (
                "Parallel-run policy: penny `MATCH` rows and `ROUNDING_DELTA` rows inside "
                f"{format_money(result.config.rounding_tolerance)} may proceed. "
                "`MATERIAL_VARIANCE`, `MISSING_IN_NEW`, and `MISSING_IN_LEGACY` require "
                "documented disposition before the spreadsheet process is retired."
            ),
            "",
            "Artifacts: `exceptions.csv` (accounting sign-off log) and "
            "`reconciliation_summary.json` (CI / automation audit).",
            "",
        ]
    )
    return "\n".join(lines)


def write_variance_brief(path: Path, result: ReconciliationResult) -> None:
    path.write_text(render_variance_brief(result), encoding="utf-8")


def write_artifacts(out_dir: Path | str, result: ReconciliationResult) -> dict[str, Path]:
    output = Path(out_dir)
    output.mkdir(parents=True, exist_ok=True)
    paths = {
        "variance_brief": output / "variance_brief.md",
        "exceptions": output / "exceptions.csv",
        "summary": output / "reconciliation_summary.json",
    }
    write_variance_brief(paths["variance_brief"], result)
    write_exceptions_csv(paths["exceptions"], result.exceptions)
    write_summary_json(paths["summary"], result)
    return paths
