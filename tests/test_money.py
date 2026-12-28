"""Exact DECIMAL / penny arithmetic."""

from decimal import Decimal

import duckdb
import pytest

from reconciler.money import format_money, to_money


def test_to_money_quantizes_to_pennies() -> None:
    assert to_money("10.1") == Decimal("10.10")
    assert to_money("10.125") == Decimal("10.13")
    assert to_money(Decimal("-0.01")) == Decimal("-0.01")


def test_decimal_sum_avoids_float_drift() -> None:
    pennies = [Decimal("0.10")] * 10
    assert sum(pennies, Decimal("0.00")) == Decimal("1.00")
    assert to_money("0.10") + to_money("0.20") == Decimal("0.30")


def test_duckdb_decimal_addition_is_exact() -> None:
    conn = duckdb.connect(":memory:")
    total = conn.execute(
        """
        SELECT CAST(SUM(amount) AS DECIMAL(18, 2))
        FROM (
            SELECT CAST('0.10' AS DECIMAL(18, 2)) AS amount
            UNION ALL SELECT CAST('0.20' AS DECIMAL(18, 2))
            UNION ALL SELECT CAST('0.30' AS DECIMAL(18, 2))
        )
        """
    ).fetchone()[0]
    conn.close()
    assert total == Decimal("0.60")
    assert isinstance(total, Decimal)


def test_format_money_uses_two_decimals() -> None:
    assert format_money(Decimal("1234.5")) == "$1,234.50"
    assert format_money(Decimal("-12.3")) == "-$12.30"
    assert format_money(None) == "—"


def test_to_money_rejects_garbage() -> None:
    with pytest.raises(ValueError):
        to_money("not-a-number")
