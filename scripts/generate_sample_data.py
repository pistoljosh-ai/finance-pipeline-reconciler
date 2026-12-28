#!/usr/bin/env python3
"""Generate synthetic Northstar Field Services source extracts and a legacy baseline.

All figures are fictional. The generator writes messy operational feeds plus a
legacy branch P&L baseline that matches the clean pipeline to the penny on most
rows, with a controlled set of exceptions for the reconciler to detect.
"""

from __future__ import annotations

import argparse
import csv
import random
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

SEED = 20261228
PENNY = Decimal("0.01")
PERIODS = ("2026-10", "2026-11", "2026-12")

BRANCHES = (
    ("BR-101", "Northline Metro", "Northeast", "District A"),
    ("BR-102", "Harbor Point", "Northeast", "District A"),
    ("BR-103", "Lakeshore", "Midwest", "District B"),
    ("BR-104", "Prairie Junction", "Midwest", "District B"),
    ("BR-105", "Gulf Coast", "South", "District C"),
    ("BR-106", "Piedmont", "South", "District C"),
    ("BR-107", "Cascade", "West", "District D"),
    ("BR-108", "Desert Ridge", "West", "District D"),
)

CHART_OF_ACCOUNTS = (
    ("4000", "Service Revenue", "Service Revenue", "REVENUE", "CREDIT", "true"),
    ("4100", "Parts Revenue", "Parts Revenue", "REVENUE", "CREDIT", "true"),
    ("4200", "Contract Revenue", "Contract Revenue", "REVENUE", "CREDIT", "true"),
    ("5000", "Direct Labor", "Direct Labor", "EXPENSE", "DEBIT", "true"),
    ("5100", "Materials & Supplies", "Materials & Supplies", "EXPENSE", "DEBIT", "true"),
    ("5200", "Subcontractors", "Subcontractors", "EXPENSE", "DEBIT", "true"),
    ("6000", "Fleet & Vehicles", "Fleet & Vehicles", "EXPENSE", "DEBIT", "true"),
    ("6100", "Occupancy", "Occupancy", "EXPENSE", "DEBIT", "true"),
    ("6200", "Other Operating", "Other Operating", "EXPENSE", "DEBIT", "true"),
    ("9000", "Suspense Clearing", "Suspense Clearing", "BALANCE_SHEET", "DEBIT", "false"),
)

EXPENSE_ACCOUNTS = (
    ("5000", "Direct Labor"),
    ("5100", "Materials & Supplies"),
    ("5200", "Subcontractors"),
    ("6000", "Fleet & Vehicles"),
    ("6100", "Occupancy"),
    ("6200", "Other Operating"),
)

REVENUE_TYPES = (
    ("SERVICE", "Service Revenue", "4000"),
    ("PARTS", "Parts Revenue", "4100"),
    ("CONTRACT", "Contract Revenue", "4200"),
)

# Controlled exceptions injected into the legacy baseline.
ROUNDING_KEY = ("BR-103", "2026-11", "Materials & Supplies")
MATERIAL_KEY = ("BR-105", "2026-12", "Direct Labor")
MISSING_IN_LEGACY_KEY = ("BR-108", "2026-12", "Contract Revenue")
MISSING_IN_NEW_ROW = {
    "branch_code": "BR-109",
    "period": "2026-12",
    "pnl_category": "Other Operating",
    "amount": Decimal("-412.50"),
}


def money(cents: int) -> Decimal:
    return (Decimal(cents) / Decimal(100)).quantize(PENNY)


def q2(value: Decimal) -> Decimal:
    return value.quantize(PENNY, rounding=ROUND_HALF_UP)


def iso_or_us(rng: random.Random, year: int, month: int, day: int) -> str:
    if rng.random() < 0.5:
        stamp = f"{year:04d}-{month:02d}-{day:02d}"
    else:
        stamp = f"{month:02d}/{day:02d}/{year:04d}"
    pad = rng.choice(("", "", " ", "  "))
    trail = rng.choice(("", "", " "))
    return f"{pad}{stamp}{trail}"


def messy_code(rng: random.Random, value: str) -> str:
    text = value
    if rng.random() < 0.25:
        text = text.lower()
    if rng.random() < 0.35:
        text = f" {text}"
    if rng.random() < 0.35:
        text = f"{text} "
    return text


def messy_amount(rng: random.Random, value: Decimal) -> str:
    text = f"{value:.2f}"
    if rng.random() < 0.2:
        text = f" {text}"
    if rng.random() < 0.2:
        text = f"{text} "
    return text


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def build_canonical(rng: random.Random) -> tuple[
    dict[tuple[str, str, str], Decimal],
    list[dict[str, object]],
    list[dict[str, object]],
]:
    """Return signed P&L amounts plus the clean GL and invoice facts."""
    pnl: dict[tuple[str, str, str], Decimal] = defaultdict(lambda: Decimal("0.00"))
    gl_facts: list[dict[str, object]] = []
    invoices: list[dict[str, object]] = []
    journal_seq = 10000
    invoice_seq = 50000

    for branch_code, _name, _region, _district in BRANCHES:
        for period in PERIODS:
            year = int(period[:4])
            month = int(period[5:7])
            for account_code, category in EXPENSE_ACCOUNTS:
                line_count = 3
                category_total = Decimal("0.00")
                for line_idx in range(line_count):
                    journal_seq += 1
                    day = 3 + line_idx * 8
                    amount = money(rng.randint(18_000, 240_000))
                    category_total += amount
                    gl_facts.append(
                        {
                            "journal_id": f"JE-{journal_seq}",
                            "line_number": 1,
                            "year": year,
                            "month": month,
                            "day": day,
                            "branch_code": branch_code,
                            "account_code": account_code,
                            "memo": f"{category} posting {branch_code} {period}",
                            "debit": amount,
                            "credit": Decimal("0.00"),
                            "source_system": "GLCORE",
                        }
                    )
                pnl[(branch_code, period, category)] = -category_total

            # GL revenue postings exist for lineage; the mart sources revenue
            # from the billing subledger, which is generated independently below.
            for _revenue_type, category, account_code in REVENUE_TYPES:
                journal_seq += 1
                gl_facts.append(
                    {
                        "journal_id": f"JE-{journal_seq}",
                        "line_number": 1,
                        "year": year,
                        "month": month,
                        "day": 28,
                        "branch_code": branch_code,
                        "account_code": account_code,
                        "memo": f"{category} GL control {branch_code} {period}",
                        "debit": Decimal("0.00"),
                        "credit": money(rng.randint(50_000, 180_000)),
                        "source_system": "GLCORE",
                    }
                )

            # One suspense posting per branch-period; excluded from the P&L mart.
            journal_seq += 1
            gl_facts.append(
                {
                    "journal_id": f"JE-{journal_seq}",
                    "line_number": 1,
                    "year": year,
                    "month": month,
                    "day": 15,
                    "branch_code": branch_code,
                    "account_code": "9000",
                    "memo": f"Suspense clearing {branch_code} {period}",
                    "debit": money(rng.randint(1_000, 9_000)),
                    "credit": Decimal("0.00"),
                    "source_system": "GLCORE",
                }
            )

            for revenue_type, category, _account in REVENUE_TYPES:
                category_total = Decimal("0.00")
                for inv_idx in range(4):
                    invoice_seq += 1
                    day = 4 + inv_idx * 6
                    gross = money(rng.randint(22_000, 160_000))
                    tax = q2(gross * Decimal("0.00"))
                    net = gross - tax
                    category_total += net
                    invoices.append(
                        {
                            "invoice_id": f"INV-{invoice_seq}",
                            "year": year,
                            "month": month,
                            "day": day,
                            "branch_code": branch_code,
                            "period": period,
                            "revenue_type": revenue_type,
                            "gross": gross,
                            "tax": tax,
                            "status": "PAID" if inv_idx % 2 == 0 else "POSTED",
                        }
                    )
                pnl[(branch_code, period, category)] = category_total

            # Voided invoices must not affect the mart.
            invoice_seq += 1
            invoices.append(
                {
                    "invoice_id": f"INV-{invoice_seq}",
                    "year": year,
                    "month": month,
                    "day": 18,
                    "branch_code": branch_code,
                    "period": period,
                    "revenue_type": "SERVICE",
                    "gross": money(rng.randint(10_000, 40_000)),
                    "tax": Decimal("0.00"),
                    "status": "VOID",
                }
            )

    return pnl, gl_facts, invoices


def encode_gl_row(rng: random.Random, fact: dict[str, object], encoding: str) -> dict[str, str]:
    debit = fact["debit"]
    credit = fact["credit"]
    assert isinstance(debit, Decimal)
    assert isinstance(credit, Decimal)
    signed = debit - credit
    row = {
        "journal_id": messy_code(rng, str(fact["journal_id"])),
        "line_number": str(fact["line_number"]),
        "posting_date": iso_or_us(rng, int(fact["year"]), int(fact["month"]), int(fact["day"])),
        "branch_code": messy_code(rng, str(fact["branch_code"])),
        "account_code": messy_code(rng, str(fact["account_code"])),
        "memo": f" {fact['memo']} " if rng.random() < 0.4 else str(fact["memo"]),
        "debit_amount": "",
        "credit_amount": "",
        "signed_amount": "",
        "source_system": str(fact["source_system"]),
    }
    if encoding == "signed":
        row["signed_amount"] = messy_amount(rng, signed)
    elif encoding == "neg_credit_as_debit" and credit > 0:
        row["debit_amount"] = messy_amount(rng, -credit)
        row["credit_amount"] = "0.00"
    elif encoding == "neg_debit_as_credit" and debit > 0:
        row["debit_amount"] = "0.00"
        row["credit_amount"] = messy_amount(rng, -debit)
    else:
        row["debit_amount"] = messy_amount(rng, debit)
        row["credit_amount"] = messy_amount(rng, credit)
    return row


def encode_invoice(rng: random.Random, fact: dict[str, object]) -> dict[str, str]:
    period = str(fact["period"])
    period_text = period.replace("-", "/") if rng.random() < 0.3 else period
    return {
        "invoice_id": messy_code(rng, str(fact["invoice_id"])),
        "invoice_date": iso_or_us(rng, int(fact["year"]), int(fact["month"]), int(fact["day"])),
        "branch_code": messy_code(rng, str(fact["branch_code"])),
        "invoice_period": messy_code(rng, period_text),
        "revenue_type": messy_code(rng, str(fact["revenue_type"])),
        "gross_amount": messy_amount(rng, fact["gross"]),  # type: ignore[arg-type]
        "tax_amount": messy_amount(rng, fact["tax"]),  # type: ignore[arg-type]
        "status": messy_code(rng, str(fact["status"])),
    }


def build_legacy_baseline(
    pnl: dict[tuple[str, str, str], Decimal],
) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    material_true = pnl[MATERIAL_KEY]
    # Legacy workbook applied a 1.10 burden factor to Gulf Coast December labor.
    material_legacy = q2(material_true * Decimal("1.10"))

    for key in sorted(pnl):
        if key == MISSING_IN_LEGACY_KEY:
            continue
        amount = pnl[key]
        if key == ROUNDING_KEY:
            amount = amount + Decimal("0.01")
        elif key == MATERIAL_KEY:
            amount = material_legacy
        branch_code, period, category = key
        rows.append(
            {
                "branch_code": branch_code,
                "period": period,
                "pnl_category": category,
                "amount": f"{amount:.2f}",
            }
        )

    rows.append(
        {
            "branch_code": MISSING_IN_NEW_ROW["branch_code"],
            "period": MISSING_IN_NEW_ROW["period"],
            "pnl_category": MISSING_IN_NEW_ROW["pnl_category"],
            "amount": f"{MISSING_IN_NEW_ROW['amount']:.2f}",
        }
    )
    return rows


def generate(out_dir: Path) -> None:
    rng = random.Random(SEED)
    pnl, gl_facts, invoices = build_canonical(rng)

    gl_rows: list[dict[str, str]] = []
    encodings = ("standard", "signed", "neg_credit_as_debit", "neg_debit_as_credit")
    for index, fact in enumerate(gl_facts):
        encoding = encodings[index % len(encodings)]
        gl_rows.append(encode_gl_row(rng, fact, encoding))

    duplicate_count = 18
    for row in gl_rows[:duplicate_count]:
        gl_rows.append(dict(row))
    rng.shuffle(gl_rows)

    invoice_rows = [encode_invoice(rng, fact) for fact in invoices]
    invoice_rows.append(dict(invoice_rows[0]))
    rng.shuffle(invoice_rows)

    write_csv(
        out_dir / "chart_of_accounts.csv",
        [
            "account_code",
            "account_name",
            "pnl_category",
            "pnl_section",
            "normal_balance",
            "include_in_pnl",
        ],
        [
            {
                "account_code": code,
                "account_name": name,
                "pnl_category": category,
                "pnl_section": section,
                "normal_balance": balance,
                "include_in_pnl": include,
            }
            for code, name, category, section, balance, include in CHART_OF_ACCOUNTS
        ],
    )
    write_csv(
        out_dir / "branch_hierarchy.csv",
        ["branch_code", "branch_name", "region", "district", "is_active"],
        [
            {
                "branch_code": code,
                "branch_name": name,
                "region": region,
                "district": district,
                "is_active": "true",
            }
            for code, name, region, district in BRANCHES
        ],
    )
    write_csv(
        out_dir / "gl_journal_raw.csv",
        [
            "journal_id",
            "line_number",
            "posting_date",
            "branch_code",
            "account_code",
            "memo",
            "debit_amount",
            "credit_amount",
            "signed_amount",
            "source_system",
        ],
        gl_rows,
    )
    write_csv(
        out_dir / "revenue_subledger_raw.csv",
        [
            "invoice_id",
            "invoice_date",
            "branch_code",
            "invoice_period",
            "revenue_type",
            "gross_amount",
            "tax_amount",
            "status",
        ],
        invoice_rows,
    )
    write_csv(
        out_dir / "legacy_branch_pnl_baseline.csv",
        ["branch_code", "period", "pnl_category", "amount"],
        build_legacy_baseline(pnl),
    )

    print(f"Wrote synthetic sample data to {out_dir}")
    print(f"Canonical P&L lines: {len(pnl)}")
    print(f"GL journal rows (with duplicates): {len(gl_rows)}")
    print(f"Revenue subledger rows (with duplicate/voids): {len(invoice_rows)}")
    print("Injected exceptions:")
    print(f"  ROUNDING_DELTA     {ROUNDING_KEY}  +0.01 on legacy")
    print(f"  MATERIAL_VARIANCE  {MATERIAL_KEY}  legacy × 1.10 burden factor")
    print(f"  MISSING_IN_LEGACY  {MISSING_IN_LEGACY_KEY}")
    print(
        "  MISSING_IN_NEW     "
        f"({MISSING_IN_NEW_ROW['branch_code']}, {MISSING_IN_NEW_ROW['period']}, "
        f"{MISSING_IN_NEW_ROW['pnl_category']})"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("data/sample"),
        help="Output directory for sample CSVs (default: data/sample)",
    )
    args = parser.parse_args()
    generate(args.out_dir)


if __name__ == "__main__":
    main()
