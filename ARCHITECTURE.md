# Architecture

Northstar Field Services is a fictional multi-branch operations company. This repository shows how a slow spreadsheet close can be replaced by a modular SQL/Python pipeline, then proven to the penny against the legacy workbook **before** cutover.

All figures, branch names, and source extracts in `data/sample/` are synthetic.

## Parallel-run cutover validation

Finance systems cutovers fail when the new pipeline is trusted before it has been compared with the process people already sign. The control used here is a **parallel run**:

1. Keep the legacy branch P&L workbook as the baseline for the same close periods.
2. Rebuild the same grain from source systems: branch × period × P&L category.
3. Full-outer-join the two results and classify every line to the penny.
4. Hold cutover until material variances and missing lines have a documented disposition.
5. Gate CI / release with `--strict`, which returns a non-zero exit code when blocking exceptions remain.

Rounding differences inside the configured tolerance (`--rounding-tolerance`, default `$0.02`) are visible in the exception log and do not, by themselves, fail the cutover gate. Anything above that tolerance is a `MATERIAL_VARIANCE`. The `--material-threshold` (default `$1.00`) marks the executive brief's material flag for ranking and sign-off.

```text
Legacy workbook  ──┐
                   ├── 04_reconcile_parity  ──► variance brief / exceptions / JSON
New mart P&L     ──┘         │
                             └── --strict exit code for CI
```

## Data flow

| Stage | Object | Responsibility |
| --- | --- | --- |
| Extract | `gl_journal_raw.csv` | Messy GL export: mixed dates, whitespace, duplicate rows, debit/credit sign variants |
| Extract | `revenue_subledger_raw.csv` | Billing feed with branch codes, invoice periods, voids |
| Reference | `chart_of_accounts.csv` | Account → P&L category, section, normal balance |
| Reference | `branch_hierarchy.csv` | Active branches and regions |
| Baseline | `legacy_branch_pnl_baseline.csv` | Simulated manual report used as the parallel-run control |
| Stage | `sql/01_stg_gl_journal.sql` | Trim, dedupe, date-normalize, `DECIMAL(18,2)` net amounts |
| Stage | `sql/02_stg_revenue_subledger.sql` | Trim, dedupe, drop voids, map revenue type → P&L category |
| Mart | `sql/03_mart_branch_pnl.sql` | Branch × period × category rollup |
| Reconcile | `sql/04_reconcile_parity.sql` | Full outer join, penny variance, status classification |

Revenue on the mart comes from the billing subledger (operational source of truth). Expenses come from the cleaned GL, mapped through the chart of accounts. GL revenue postings are staged for lineage and are **not** double-counted on the mart. Suspense account `9000` is excluded from P&L. Branches missing from the active hierarchy, such as retired `BR-109`, never enter the mart.

## Sign convention and money

- Staging GL `net_amount` is debit-positive (`debit − credit`).
- Mart `amount` is signed P&L: revenue positive, expenses negative. `SUM(amount)` is operating profit.
- Every money column is `DECIMAL(18,2)`. Python uses `decimal.Decimal`. Binary floats are not used for classification or reporting.
- Variance is always `new_amount − legacy_amount`.

## Status model

| Status | Rule |
| --- | --- |
| `MATCH` | Both sides present and variance = `0.00` |
| `ROUNDING_DELTA` | Both sides present and `0 < \|variance\| ≤ rounding_tolerance` |
| `MATERIAL_VARIANCE` | Both sides present and `\|variance\| > rounding_tolerance` |
| `MISSING_IN_NEW` | Legacy line has no mart counterpart |
| `MISSING_IN_LEGACY` | Mart line has no legacy counterpart |

The committed sample baseline matches the clean pipeline on most rows and injects four controlled exceptions so a first CLI run demonstrates detection without extra setup:

- `$0.01` rounding delta on `BR-103` / `2026-11` / Materials & Supplies
- Material variance on `BR-105` / `2026-12` / Direct Labor (legacy workbook applied a `1.10` burden factor)
- Missing legacy line: `BR-108` / `2026-12` / Contract Revenue
- Missing new line: retired branch `BR-109` still present on the legacy workbook

## Runtime

`reconciler.engine` loads CSVs into an in-memory DuckDB database, executes the four SQL models in order, and returns classified rows. `reconciler.reports` writes:

- `out/variance_brief.md` — executive summary and cutover verdict
- `out/exceptions.csv` — accounting sign-off log
- `out/reconciliation_summary.json` — machine-readable audit for CI

SQL lives in modular `.sql` files and uses ANSI-style CTEs, `CASE`, `CAST`, and windowed `ROW_NUMBER()` deduplication. Date parsing uses DuckDB `strptime` for `MM/DD/YYYY`; the same models can be adapted to Postgres `to_date` if the warehouse changes.

## Regenerating sample data

```bash
python scripts/generate_sample_data.py --out-dir data/sample
```

The generator is seeded (`20261228`) so the committed extracts stay reproducible.
