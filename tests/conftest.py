"""Shared fixtures and a miniature synthetic dataset builder."""

from __future__ import annotations

import csv
from decimal import Decimal
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_DATA = REPO_ROOT / "data" / "sample"


@pytest.fixture
def repo_root() -> Path:
    return REPO_ROOT


@pytest.fixture
def sample_data_dir() -> Path:
    return SAMPLE_DATA


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_mini_dataset(
    data_dir: Path,
    *,
    legacy_overrides: dict[tuple[str, str, str], Decimal | None] | None = None,
    extra_legacy_rows: list[dict[str, str]] | None = None,
    omit_legacy_keys: set[tuple[str, str, str]] | None = None,
) -> dict[tuple[str, str, str], Decimal]:
    """Write a one-branch dataset with messy encodings and a controllable baseline.

    Canonical signed P&L:
      Service Revenue         300.00
      Direct Labor           -120.50
      Materials & Supplies    -40.25
    """
    data_dir.mkdir(parents=True, exist_ok=True)
    write_csv(
        data_dir / "chart_of_accounts.csv",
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
                "account_code": "4000",
                "account_name": "Service Revenue",
                "pnl_category": "Service Revenue",
                "pnl_section": "REVENUE",
                "normal_balance": "CREDIT",
                "include_in_pnl": "true",
            },
            {
                "account_code": "5000",
                "account_name": "Direct Labor",
                "pnl_category": "Direct Labor",
                "pnl_section": "EXPENSE",
                "normal_balance": "DEBIT",
                "include_in_pnl": "true",
            },
            {
                "account_code": "5100",
                "account_name": "Materials & Supplies",
                "pnl_category": "Materials & Supplies",
                "pnl_section": "EXPENSE",
                "normal_balance": "DEBIT",
                "include_in_pnl": "true",
            },
        ],
    )
    write_csv(
        data_dir / "branch_hierarchy.csv",
        ["branch_code", "branch_name", "region", "district", "is_active"],
        [
            {
                "branch_code": "BR-101",
                "branch_name": "Northline Metro",
                "region": "Northeast",
                "district": "District A",
                "is_active": "true",
            }
        ],
    )
    gl_rows = [
        {
            "journal_id": "JE-1",
            "line_number": "1",
            "posting_date": "2026-10-05",
            "branch_code": " BR-101 ",
            "account_code": "5000",
            "memo": " Labor week 1 ",
            "debit_amount": "80.25",
            "credit_amount": "0.00",
            "signed_amount": "",
            "source_system": "GLCORE",
        },
        {
            "journal_id": "JE-1",
            "line_number": "1",
            "posting_date": "2026-10-05",
            "branch_code": " BR-101 ",
            "account_code": "5000",
            "memo": " Labor week 1 ",
            "debit_amount": "80.25",
            "credit_amount": "0.00",
            "signed_amount": "",
            "source_system": "GLCORE",
        },
        {
            "journal_id": "JE-2",
            "line_number": "1",
            "posting_date": "10/12/2026",
            "branch_code": "br-101",
            "account_code": " 5000",
            "memo": "Labor week 2",
            "debit_amount": "",
            "credit_amount": "",
            "signed_amount": "40.25",
            "source_system": "GLCORE",
        },
        {
            "journal_id": "JE-3",
            "line_number": "1",
            "posting_date": " 2026-10-20 ",
            "branch_code": "BR-101",
            "account_code": "5100",
            "memo": "Materials",
            "debit_amount": "0.00",
            "credit_amount": "-40.25",
            "signed_amount": "",
            "source_system": "GLCORE",
        },
        {
            "journal_id": "JE-4",
            "line_number": "1",
            "posting_date": "10/28/2026",
            "branch_code": "BR-101",
            "account_code": "4000",
            "memo": "GL revenue control",
            "debit_amount": "-300.00",
            "credit_amount": "0.00",
            "signed_amount": "",
            "source_system": "GLCORE",
        },
    ]
    write_csv(
        data_dir / "gl_journal_raw.csv",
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
        data_dir / "revenue_subledger_raw.csv",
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
        [
            {
                "invoice_id": "INV-1",
                "invoice_date": "10/04/2026",
                "branch_code": " BR-101",
                "invoice_period": "2026-10",
                "revenue_type": "service",
                "gross_amount": " 180.00",
                "tax_amount": "0.00",
                "status": "PAID",
            },
            {
                "invoice_id": "INV-1",
                "invoice_date": "10/04/2026",
                "branch_code": " BR-101",
                "invoice_period": "2026-10",
                "revenue_type": "service",
                "gross_amount": " 180.00",
                "tax_amount": "0.00",
                "status": "PAID",
            },
            {
                "invoice_id": "INV-2",
                "invoice_date": "2026-10-18",
                "branch_code": "BR-101 ",
                "invoice_period": "2026/10",
                "revenue_type": "SERVICE",
                "gross_amount": "120.00",
                "tax_amount": "0.00",
                "status": "POSTED",
            },
            {
                "invoice_id": "INV-VOID",
                "invoice_date": "2026-10-19",
                "branch_code": "BR-101",
                "invoice_period": "2026-10",
                "revenue_type": "SERVICE",
                "gross_amount": "999.00",
                "tax_amount": "0.00",
                "status": "VOID",
            },
        ],
    )

    canonical = {
        ("BR-101", "2026-10", "Service Revenue"): Decimal("300.00"),
        ("BR-101", "2026-10", "Direct Labor"): Decimal("-120.50"),
        ("BR-101", "2026-10", "Materials & Supplies"): Decimal("-40.25"),
    }
    overrides = legacy_overrides or {}
    omitted = omit_legacy_keys or set()
    legacy_rows: list[dict[str, str]] = []
    for key, amount in canonical.items():
        if key in omitted:
            continue
        if key in overrides:
            override = overrides[key]
            if override is None:
                continue
            amount = override
        branch, period, category = key
        legacy_rows.append(
            {
                "branch_code": branch,
                "period": period,
                "pnl_category": category,
                "amount": f"{amount:.2f}",
            }
        )
    if extra_legacy_rows:
        legacy_rows.extend(extra_legacy_rows)
    write_csv(
        data_dir / "legacy_branch_pnl_baseline.csv",
        ["branch_code", "period", "pnl_category", "amount"],
        legacy_rows,
    )
    return canonical
