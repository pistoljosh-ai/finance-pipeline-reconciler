"""Messy GL and revenue ingestion, trimming, dates, signs, and deduplication."""

from decimal import Decimal
from pathlib import Path

from reconciler.engine import open_warehouse
from tests.conftest import write_mini_dataset


def test_gl_trims_dedupes_and_normalizes_dates_and_signs(tmp_path: Path) -> None:
    write_mini_dataset(tmp_path)
    conn = open_warehouse(tmp_path)
    try:
        raw_count = conn.execute("SELECT COUNT(*) FROM raw_gl_journal").fetchone()[0]
        staged = conn.execute(
            """
            SELECT journal_id, posting_date, branch_code, account_code,
                   debit_amount, credit_amount, net_amount, period
            FROM stg_gl_journal
            ORDER BY journal_id
            """
        ).fetchall()
    finally:
        conn.close()

    assert raw_count == 5  # includes one exact duplicate
    assert len(staged) == 4  # duplicate collapsed
    by_id = {row[0]: row for row in staged}

    labor_week_1 = by_id["JE-1"]
    assert str(labor_week_1[1]) == "2026-10-05"
    assert labor_week_1[2] == "BR-101"
    assert labor_week_1[6] == Decimal("80.25")

    labor_week_2 = by_id["JE-2"]
    assert str(labor_week_2[1]) == "2026-10-12"
    assert labor_week_2[3] == "5000"
    assert labor_week_2[6] == Decimal("40.25")  # signed_amount encoding

    materials = by_id["JE-3"]
    assert str(materials[1]) == "2026-10-20"
    assert materials[4] == Decimal("40.25")  # negative credit normalized to debit
    assert materials[6] == Decimal("40.25")

    revenue_control = by_id["JE-4"]
    assert revenue_control[5] == Decimal("300.00")  # negative debit normalized to credit
    assert revenue_control[6] == Decimal("-300.00")
    assert revenue_control[7] == "2026-10"


def test_revenue_subledger_excludes_voids_and_duplicate_invoices(tmp_path: Path) -> None:
    write_mini_dataset(tmp_path)
    conn = open_warehouse(tmp_path)
    try:
        rows = conn.execute(
            """
            SELECT invoice_id, period, branch_code, net_revenue, status
            FROM stg_revenue_subledger
            ORDER BY invoice_id
            """
        ).fetchall()
        total = conn.execute(
            "SELECT CAST(SUM(net_revenue) AS DECIMAL(18, 2)) FROM stg_revenue_subledger"
        ).fetchone()[0]
    finally:
        conn.close()

    assert [row[0] for row in rows] == ["INV-1", "INV-2"]
    assert rows[0][1] == "2026-10"
    assert rows[1][1] == "2026-10"  # 2026/10 normalized
    assert rows[0][2] == "BR-101"
    assert total == Decimal("300.00")


def test_mart_uses_subledger_revenue_and_gl_expenses(tmp_path: Path) -> None:
    canonical = write_mini_dataset(tmp_path)
    conn = open_warehouse(tmp_path)
    try:
        rows = conn.execute(
            """
            SELECT branch_code, period, pnl_category, amount
            FROM mart_branch_pnl
            ORDER BY pnl_category
            """
        ).fetchall()
    finally:
        conn.close()

    actual = {(row[0], row[1], row[2]): row[3] for row in rows}
    assert actual == canonical
    assert all(isinstance(amount, Decimal) for amount in actual.values())
