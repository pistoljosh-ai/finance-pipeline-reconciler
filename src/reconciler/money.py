"""Exact penny arithmetic helpers. Never use binary floats for money."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

PENNY = Decimal("0.01")
ZERO = Decimal("0.00")


def to_money(value: object) -> Decimal:
    """Parse a value into a quantized DECIMAL(18,2) amount."""
    if value is None or value == "":
        return ZERO
    if isinstance(value, Decimal):
        amount = value
    else:
        try:
            amount = Decimal(str(value).strip())
        except (InvalidOperation, AttributeError) as exc:
            raise ValueError(f"Cannot parse money value: {value!r}") from exc
    return amount.quantize(PENNY, rounding=ROUND_HALF_UP)


def format_money(value: Decimal | None) -> str:
    """Format a signed amount for executive reporting."""
    if value is None:
        return "—"
    amount = to_money(value)
    sign = "-" if amount < ZERO else ""
    quantized = abs(amount)
    return f"{sign}${quantized:,.2f}"


def money_to_str(value: Decimal | None) -> str | None:
    """Serialize money as a two-decimal string for JSON/CSV."""
    if value is None:
        return None
    return f"{to_money(value):.2f}"
