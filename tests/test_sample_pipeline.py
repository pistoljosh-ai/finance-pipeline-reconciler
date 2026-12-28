"""Committed sample data exercises the full parallel-run path."""

from decimal import Decimal
from pathlib import Path

from reconciler.engine import open_warehouse, run_reconciliation
from tests.conftest import SAMPLE_DATA


def test_sample_files_exist() -> None:
    expected = [
        "gl_journal_raw.csv",
        "revenue_subledger_raw.csv",
        "chart_of_accounts.csv",
        "branch_hierarchy.csv",
        "legacy_branch_pnl_baseline.csv",
    ]
    for name in expected:
        assert (SAMPLE_DATA / name).is_file(), name


def test_sample_gl_contains_messy_traits() -> None:
    text = (SAMPLE_DATA / "gl_journal_raw.csv").read_text(encoding="utf-8")
    assert "/" in text  # MM/DD/YYYY dates
    assert "2026-" in text  # ISO dates
    lines = text.strip().splitlines()
    assert len(lines) > len(set(lines))  # exact duplicate rows


def test_sample_pipeline_classifies_controlled_exceptions() -> None:
    result = run_reconciliation(SAMPLE_DATA)
    by_status = {}
    for row in result.rows:
        by_status.setdefault(row["status"], []).append(row)

    rounding = by_status["ROUNDING_DELTA"]
    material = by_status["MATERIAL_VARIANCE"]
    missing_legacy = by_status["MISSING_IN_LEGACY"]
    missing_new = by_status["MISSING_IN_NEW"]

    assert len(rounding) == 1
    assert rounding[0]["branch_code"] == "BR-103"
    assert rounding[0]["period"] == "2026-11"
    assert rounding[0]["pnl_category"] == "Materials & Supplies"
    assert rounding[0]["abs_variance"] == Decimal("0.01")

    assert len(material) == 1
    assert material[0]["branch_code"] == "BR-105"
    assert material[0]["period"] == "2026-12"
    assert material[0]["pnl_category"] == "Direct Labor"
    assert material[0]["abs_variance"] >= Decimal("1.00")

    assert len(missing_legacy) == 1
    assert missing_legacy[0]["branch_code"] == "BR-108"
    assert missing_legacy[0]["pnl_category"] == "Contract Revenue"

    assert len(missing_new) == 1
    assert missing_new[0]["branch_code"] == "BR-109"

    assert result.summary["match_rate_pct"] > Decimal("95.00")
    assert result.cutover_ready is False


def test_sample_staging_row_counts_drop_duplicates_and_voids() -> None:
    conn = open_warehouse(SAMPLE_DATA)
    try:
        raw_gl = conn.execute("SELECT COUNT(*) FROM raw_gl_journal").fetchone()[0]
        stg_gl = conn.execute("SELECT COUNT(*) FROM stg_gl_journal").fetchone()[0]
        raw_rev = conn.execute("SELECT COUNT(*) FROM raw_revenue_subledger").fetchone()[0]
        stg_rev = conn.execute("SELECT COUNT(*) FROM stg_revenue_subledger").fetchone()[0]
        void_left = conn.execute(
            "SELECT COUNT(*) FROM stg_revenue_subledger WHERE status = 'VOID'"
        ).fetchone()[0]
    finally:
        conn.close()

    assert stg_gl < raw_gl
    assert stg_rev < raw_rev
    assert void_left == 0


def test_sample_mart_amounts_are_decimal(tmp_path: Path) -> None:
    conn = open_warehouse(SAMPLE_DATA)
    try:
        amount = conn.execute("SELECT amount FROM mart_branch_pnl LIMIT 1").fetchone()[0]
        types = conn.execute(
            "SELECT typeof(amount) FROM mart_branch_pnl LIMIT 1"
        ).fetchone()[0]
    finally:
        conn.close()
    assert isinstance(amount, Decimal)
    assert "DECIMAL" in str(types).upper()
