"""CLI exit codes and end-to-end artifact generation."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from reconciler.cli import main
from tests.conftest import SAMPLE_DATA, write_mini_dataset


def test_cli_writes_all_artifacts_for_matching_mini_dataset(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    out_dir = tmp_path / "out"
    write_mini_dataset(data_dir)
    code = main(["run", "--data-dir", str(data_dir), "--out-dir", str(out_dir)])
    assert code == 0
    brief = (out_dir / "variance_brief.md").read_text(encoding="utf-8")
    exceptions = (out_dir / "exceptions.csv").read_text(encoding="utf-8")
    summary = json.loads((out_dir / "reconciliation_summary.json").read_text(encoding="utf-8"))
    assert "Northstar Field Services" in brief
    assert "READY FOR CUTOVER" in brief
    assert "Match rate" in brief
    assert exceptions.splitlines()[0].startswith("branch_code,")
    assert summary["summary"]["cutover_ready"] is True
    assert summary["summary"]["rows_checked"] == 3
    assert summary["summary"]["total_net_delta"] == "0.00"


def test_cli_non_strict_returns_zero_even_with_material_variance(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    out_dir = tmp_path / "out"
    write_mini_dataset(
        data_dir,
        legacy_overrides={
            ("BR-101", "2026-10", "Direct Labor"): Decimal("-200.00"),
        },
    )
    code = main(["run", "--data-dir", str(data_dir), "--out-dir", str(out_dir)])
    assert code == 0
    summary = json.loads((out_dir / "reconciliation_summary.json").read_text(encoding="utf-8"))
    assert summary["summary"]["status_counts"]["MATERIAL_VARIANCE"] == 1
    assert summary["summary"]["cutover_ready"] is False


def test_cli_strict_returns_nonzero_on_material_variance(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    out_dir = tmp_path / "out"
    write_mini_dataset(
        data_dir,
        legacy_overrides={
            ("BR-101", "2026-10", "Direct Labor"): Decimal("-200.00"),
        },
    )
    code = main(
        ["run", "--data-dir", str(data_dir), "--out-dir", str(out_dir), "--strict"]
    )
    assert code == 1


def test_cli_strict_accepts_rounding_only(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    out_dir = tmp_path / "out"
    write_mini_dataset(
        data_dir,
        legacy_overrides={
            ("BR-101", "2026-10", "Materials & Supplies"): Decimal("-40.24"),
        },
    )
    code = main(
        [
            "run",
            "--data-dir",
            str(data_dir),
            "--out-dir",
            str(out_dir),
            "--strict",
            "--rounding-tolerance",
            "0.02",
        ]
    )
    assert code == 0


def test_cli_sample_run_detects_controlled_exceptions(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    code = main(["run", "--data-dir", str(SAMPLE_DATA), "--out-dir", str(out_dir)])
    assert code == 0
    brief = (out_dir / "variance_brief.md").read_text(encoding="utf-8")
    exceptions = (out_dir / "exceptions.csv").read_text(encoding="utf-8")
    summary = json.loads((out_dir / "reconciliation_summary.json").read_text(encoding="utf-8"))
    counts = summary["summary"]["status_counts"]
    assert counts["ROUNDING_DELTA"] == 1
    assert counts["MATERIAL_VARIANCE"] == 1
    assert counts["MISSING_IN_NEW"] == 1
    assert counts["MISSING_IN_LEGACY"] == 1
    assert counts["MATCH"] >= 200
    assert "NOT READY" in brief
    assert "ROUNDING_DELTA" in exceptions
    assert "MATERIAL_VARIANCE" in exceptions
    assert "MISSING_IN_NEW" in exceptions
    assert "MISSING_IN_LEGACY" in exceptions
    assert summary["company"] == "Northstar Field Services"


def test_cli_strict_sample_fails_cutover_gate(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    code = main(
        ["run", "--data-dir", str(SAMPLE_DATA), "--out-dir", str(out_dir), "--strict"]
    )
    assert code == 1


def test_python_m_reconciler_help() -> None:
    try:
        main(["--help"])
    except SystemExit as exc:
        assert exc.code == 0
