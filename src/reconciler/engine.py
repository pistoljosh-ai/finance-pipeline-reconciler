"""DuckDB execution engine for staging, mart build, and parity reconciliation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb

from reconciler.config import SQL_FILES, ReconConfig, resolve_sql_dir, validate_data_dir
from reconciler.money import ZERO, to_money

COMPANY_NAME = "Northstar Field Services"

BLOCKING_STATUSES = ("MATERIAL_VARIANCE", "MISSING_IN_NEW", "MISSING_IN_LEGACY")


@dataclass(frozen=True)
class ReconciliationResult:
    """In-memory result of a pipeline run, before artifacts are written."""

    company: str
    generated_at: str
    data_dir: str
    sql_dir: str
    config: ReconConfig
    rows: list[dict[str, Any]]
    summary: dict[str, Any]

    @property
    def exceptions(self) -> list[dict[str, Any]]:
        return [row for row in self.rows if row["status"] != "MATCH"]

    @property
    def cutover_ready(self) -> bool:
        return bool(self.summary["cutover_ready"])

    def exit_code(self) -> int:
        if self.config.strict and not self.cutover_ready:
            return 1
        return 0


def _csv_path(data_dir: Path, name: str) -> str:
    return str((data_dir / name).resolve())


def _load_sources(conn: duckdb.DuckDBPyConnection, data_dir: Path, config: ReconConfig) -> None:
    conn.execute(
        """
        CREATE OR REPLACE TABLE raw_gl_journal AS
        SELECT * FROM read_csv(?, header = TRUE, all_varchar = TRUE)
        """,
        [_csv_path(data_dir, "gl_journal_raw.csv")],
    )
    conn.execute(
        """
        CREATE OR REPLACE TABLE raw_revenue_subledger AS
        SELECT * FROM read_csv(?, header = TRUE, all_varchar = TRUE)
        """,
        [_csv_path(data_dir, "revenue_subledger_raw.csv")],
    )
    conn.execute(
        """
        CREATE OR REPLACE TABLE chart_of_accounts AS
        SELECT
            TRIM(account_code) AS account_code,
            TRIM(account_name) AS account_name,
            TRIM(pnl_category) AS pnl_category,
            UPPER(TRIM(pnl_section)) AS pnl_section,
            UPPER(TRIM(normal_balance)) AS normal_balance,
            CASE
                WHEN UPPER(TRIM(CAST(include_in_pnl AS VARCHAR))) IN ('TRUE', 'T', '1', 'YES')
                    THEN TRUE
                ELSE FALSE
            END AS include_in_pnl
        FROM read_csv(?, header = TRUE, all_varchar = TRUE)
        """,
        [_csv_path(data_dir, "chart_of_accounts.csv")],
    )
    conn.execute(
        """
        CREATE OR REPLACE TABLE branch_hierarchy AS
        SELECT
            UPPER(TRIM(branch_code)) AS branch_code,
            TRIM(branch_name) AS branch_name,
            TRIM(region) AS region,
            TRIM(district) AS district,
            CASE
                WHEN UPPER(TRIM(CAST(is_active AS VARCHAR))) IN ('TRUE', 'T', '1', 'YES')
                    THEN TRUE
                ELSE FALSE
            END AS is_active
        FROM read_csv(?, header = TRUE, all_varchar = TRUE)
        """,
        [_csv_path(data_dir, "branch_hierarchy.csv")],
    )
    conn.execute(
        """
        CREATE OR REPLACE TABLE legacy_branch_pnl_baseline AS
        SELECT
            UPPER(TRIM(branch_code)) AS branch_code,
            TRIM(period) AS period,
            TRIM(pnl_category) AS pnl_category,
            CAST(TRIM(amount) AS DECIMAL(18, 2)) AS amount
        FROM read_csv(?, header = TRUE, all_varchar = TRUE)
        """,
        [_csv_path(data_dir, "legacy_branch_pnl_baseline.csv")],
    )
    conn.execute(
        """
        CREATE OR REPLACE TABLE recon_config AS
        SELECT
            CAST(? AS DECIMAL(18, 2)) AS rounding_tolerance,
            CAST(? AS DECIMAL(18, 2)) AS material_threshold
        """,
        [str(config.rounding_tolerance), str(config.material_threshold)],
    )


def _execute_sql_models(conn: duckdb.DuckDBPyConnection, sql_dir: Path) -> None:
    for filename in SQL_FILES:
        sql_path = sql_dir / filename
        sql_text = sql_path.read_text(encoding="utf-8")
        conn.execute(sql_text)


def _fetch_rows(conn: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    result = conn.execute(
        """
        SELECT
            branch_code,
            branch_name,
            region,
            period,
            pnl_category,
            pnl_section,
            legacy_amount,
            new_amount,
            variance,
            abs_variance,
            status,
            is_material
        FROM reconcile_parity
        ORDER BY
            CASE status
                WHEN 'MATERIAL_VARIANCE' THEN 1
                WHEN 'MISSING_IN_NEW' THEN 2
                WHEN 'MISSING_IN_LEGACY' THEN 3
                WHEN 'ROUNDING_DELTA' THEN 4
                ELSE 5
            END,
            abs_variance DESC,
            branch_code,
            period,
            pnl_category
        """
    )
    columns = [col[0] for col in result.description]
    rows: list[dict[str, Any]] = []
    for raw in result.fetchall():
        row = dict(zip(columns, raw, strict=True))
        for key in ("legacy_amount", "new_amount", "variance", "abs_variance"):
            if row[key] is not None:
                row[key] = to_money(row[key])
        row["is_material"] = bool(row["is_material"])
        rows.append(row)
    return rows


def _summarize(rows: list[dict[str, Any]], config: ReconConfig) -> dict[str, Any]:
    status_counts = {
        "MATCH": 0,
        "ROUNDING_DELTA": 0,
        "MATERIAL_VARIANCE": 0,
        "MISSING_IN_NEW": 0,
        "MISSING_IN_LEGACY": 0,
    }
    net_delta = ZERO
    abs_delta = ZERO
    for row in rows:
        status_counts[row["status"]] = status_counts.get(row["status"], 0) + 1
        net_delta += row["variance"]
        abs_delta += row["abs_variance"]

    rows_checked = len(rows)
    match_count = status_counts["MATCH"]
    within_policy = match_count + status_counts["ROUNDING_DELTA"]
    match_rate = (
        (Decimal(match_count) / Decimal(rows_checked) * Decimal("100")).quantize(Decimal("0.01"))
        if rows_checked
        else ZERO
    )
    policy_rate = (
        (Decimal(within_policy) / Decimal(rows_checked) * Decimal("100")).quantize(Decimal("0.01"))
        if rows_checked
        else ZERO
    )
    blocking = sum(status_counts[status] for status in BLOCKING_STATUSES)
    material_exceptions = [
        row
        for row in rows
        if row["status"] in BLOCKING_STATUSES or row["is_material"]
    ]
    cutover_ready = blocking == 0
    verdict = (
        "READY FOR CUTOVER"
        if cutover_ready
        else "NOT READY — material variances or missing lines require finance sign-off"
    )
    return {
        "rows_checked": rows_checked,
        "match_count": match_count,
        "match_rate_pct": match_rate,
        "within_policy_count": within_policy,
        "within_policy_rate_pct": policy_rate,
        "total_net_delta": net_delta,
        "total_abs_delta": abs_delta,
        "status_counts": status_counts,
        "blocking_exception_count": blocking,
        "material_exception_count": len(material_exceptions),
        "cutover_ready": cutover_ready,
        "cutover_verdict": verdict,
        "rounding_tolerance": config.rounding_tolerance,
        "material_threshold": config.material_threshold,
        "strict": config.strict,
    }


def open_warehouse(
    data_dir: Path | str,
    config: ReconConfig | None = None,
    sql_dir: Path | str | None = None,
) -> duckdb.DuckDBPyConnection:
    """Load sources, execute SQL models, and return an open in-memory connection."""
    data_path = Path(data_dir)
    validate_data_dir(data_path)
    resolved_sql = resolve_sql_dir(Path(sql_dir) if sql_dir is not None else None)
    recon_config = config or ReconConfig()
    conn = duckdb.connect(database=":memory:")
    _load_sources(conn, data_path, recon_config)
    _execute_sql_models(conn, resolved_sql)
    return conn


def run_reconciliation(
    data_dir: Path | str,
    config: ReconConfig | None = None,
    sql_dir: Path | str | None = None,
) -> ReconciliationResult:
    """Execute the SQL models and return classified parity rows plus summary metrics."""
    data_path = Path(data_dir)
    validate_data_dir(data_path)
    resolved_sql = resolve_sql_dir(Path(sql_dir) if sql_dir is not None else None)
    recon_config = config or ReconConfig()

    conn = open_warehouse(data_path, recon_config, resolved_sql)
    try:
        rows = _fetch_rows(conn)
    finally:
        conn.close()

    summary = _summarize(rows, recon_config)
    return ReconciliationResult(
        company=COMPANY_NAME,
        generated_at=datetime.now(UTC).replace(microsecond=0).isoformat(),
        data_dir=str(data_path),
        sql_dir=str(resolved_sql),
        config=recon_config,
        rows=rows,
        summary=summary,
    )
