"""Runtime configuration for parity classification and cutover gating."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from reconciler.money import to_money

DEFAULT_ROUNDING_TOLERANCE = Decimal("0.02")
DEFAULT_MATERIAL_THRESHOLD = Decimal("1.00")

REQUIRED_DATA_FILES = (
    "gl_journal_raw.csv",
    "revenue_subledger_raw.csv",
    "chart_of_accounts.csv",
    "branch_hierarchy.csv",
    "legacy_branch_pnl_baseline.csv",
)

SQL_FILES = (
    "01_stg_gl_journal.sql",
    "02_stg_revenue_subledger.sql",
    "03_mart_branch_pnl.sql",
    "04_reconcile_parity.sql",
)


@dataclass(frozen=True)
class ReconConfig:
    """Tolerance policy applied during parallel-run parity checks."""

    rounding_tolerance: Decimal = DEFAULT_ROUNDING_TOLERANCE
    material_threshold: Decimal = DEFAULT_MATERIAL_THRESHOLD
    strict: bool = False

    def __post_init__(self) -> None:
        rounding = to_money(self.rounding_tolerance)
        material = to_money(self.material_threshold)
        object.__setattr__(self, "rounding_tolerance", rounding)
        object.__setattr__(self, "material_threshold", material)
        if rounding < Decimal("0.00"):
            raise ValueError("rounding_tolerance must be >= 0.00")
        if material < Decimal("0.00"):
            raise ValueError("material_threshold must be >= 0.00")
        if material < rounding:
            raise ValueError("material_threshold must be >= rounding_tolerance")


def resolve_sql_dir(explicit: Path | None = None) -> Path:
    """Locate the modular SQL directory from an explicit path, cwd, or source tree."""
    candidates: list[Path] = []
    if explicit is not None:
        candidates.append(explicit)
    candidates.append(Path.cwd() / "sql")
    package_path = Path(__file__).resolve()
    for parent in package_path.parents:
        candidates.append(parent / "sql")
    for candidate in candidates:
        if (candidate / SQL_FILES[0]).is_file():
            return candidate
    raise FileNotFoundError(
        "Could not locate sql/ models. Run from the repository root or pass --sql-dir."
    )


def validate_data_dir(data_dir: Path) -> None:
    missing = [name for name in REQUIRED_DATA_FILES if not (data_dir / name).is_file()]
    if missing:
        joined = ", ".join(missing)
        raise FileNotFoundError(f"Data directory {data_dir} is missing: {joined}")
