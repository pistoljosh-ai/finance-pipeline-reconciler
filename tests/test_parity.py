"""Parity classification for every recon status."""

from decimal import Decimal
from pathlib import Path

from reconciler.config import ReconConfig
from reconciler.engine import run_reconciliation
from tests.conftest import write_mini_dataset


def _status_map(
    data_dir: Path, config: ReconConfig | None = None
) -> dict[tuple[str, str, str], str]:
    result = run_reconciliation(data_dir, config=config)
    return {
        (row["branch_code"], row["period"], row["pnl_category"]): row["status"]
        for row in result.rows
    }


def test_match_when_legacy_equals_new_to_the_penny(tmp_path: Path) -> None:
    write_mini_dataset(tmp_path)
    result = run_reconciliation(tmp_path)
    assert result.summary["status_counts"]["MATCH"] == 3
    assert result.summary["rows_checked"] == 3
    assert result.cutover_ready is True
    assert all(row["variance"] == Decimal("0.00") for row in result.rows)
    assert all(isinstance(row["new_amount"], Decimal) for row in result.rows)


def test_rounding_delta_within_tolerance(tmp_path: Path) -> None:
    write_mini_dataset(
        tmp_path,
        legacy_overrides={
            ("BR-101", "2026-10", "Materials & Supplies"): Decimal("-40.24"),
        },
    )
    result = run_reconciliation(tmp_path, config=ReconConfig(rounding_tolerance=Decimal("0.02")))
    statuses = {row["pnl_category"]: row for row in result.rows}
    materials = statuses["Materials & Supplies"]
    assert materials["status"] == "ROUNDING_DELTA"
    assert materials["variance"] == Decimal("-0.01")
    assert result.cutover_ready is True


def test_material_variance_above_tolerance(tmp_path: Path) -> None:
    write_mini_dataset(
        tmp_path,
        legacy_overrides={
            ("BR-101", "2026-10", "Direct Labor"): Decimal("-132.55"),  # 1.10 × -120.50
        },
    )
    result = run_reconciliation(tmp_path)
    labor = next(row for row in result.rows if row["pnl_category"] == "Direct Labor")
    assert labor["status"] == "MATERIAL_VARIANCE"
    assert labor["variance"] == Decimal("12.05")
    assert labor["is_material"] is True
    assert result.cutover_ready is False


def test_missing_in_legacy(tmp_path: Path) -> None:
    write_mini_dataset(
        tmp_path,
        omit_legacy_keys={("BR-101", "2026-10", "Service Revenue")},
    )
    statuses = _status_map(tmp_path)
    assert statuses[("BR-101", "2026-10", "Service Revenue")] == "MISSING_IN_LEGACY"


def test_missing_in_new(tmp_path: Path) -> None:
    write_mini_dataset(
        tmp_path,
        extra_legacy_rows=[
            {
                "branch_code": "BR-109",
                "period": "2026-10",
                "pnl_category": "Other Operating",
                "amount": "-412.50",
            }
        ],
    )
    result = run_reconciliation(tmp_path)
    missing = next(row for row in result.rows if row["branch_code"] == "BR-109")
    assert missing["status"] == "MISSING_IN_NEW"
    assert missing["legacy_amount"] == Decimal("-412.50")
    assert missing["new_amount"] is None
    assert missing["variance"] == Decimal("412.50")


def test_rounding_tolerance_is_configurable(tmp_path: Path) -> None:
    write_mini_dataset(
        tmp_path,
        legacy_overrides={
            ("BR-101", "2026-10", "Service Revenue"): Decimal("300.03"),
        },
    )
    tight = run_reconciliation(tmp_path, config=ReconConfig(rounding_tolerance=Decimal("0.02")))
    loose = run_reconciliation(
        tmp_path,
        config=ReconConfig(
            rounding_tolerance=Decimal("0.05"),
            material_threshold=Decimal("1.00"),
        ),
    )
    tight_row = next(row for row in tight.rows if row["pnl_category"] == "Service Revenue")
    loose_row = next(row for row in loose.rows if row["pnl_category"] == "Service Revenue")
    assert tight_row["status"] == "MATERIAL_VARIANCE"
    assert loose_row["status"] == "ROUNDING_DELTA"
