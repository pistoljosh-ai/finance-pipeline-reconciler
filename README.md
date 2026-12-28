# finance-pipeline-reconciler

Penny-level parallel-run reconciliation for a branch P&L. This repository turns a slow spreadsheet close into an inspectable SQL/Python pipeline and proves the new numbers against a legacy baseline **before** cutover.

The operating company is fictional: **Northstar Field Services**, with branches `BR-101` … `BR-108`. Every figure in `data/sample/` is synthetic.

Built for data / finance systems, FP&A operations, and solutions architecture review. Runtime is a CLI, DuckDB, and modular SQL — not a dashboard project.

## Why this exists

Manual branch P&L packs drift: mixed date formats, duplicate journal rows, debit/credit sign variants, and spreadsheet formulas that no longer match source systems. The safe modernization pattern is:

1. Rebuild the mart from GL + billing + mapping tables.
2. Run the new pipeline **in parallel** with the legacy workbook.
3. Classify every branch × period × P&L line to the penny.
4. Cut over only after material exceptions are dispositioned.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the cutover methodology.

## Data flow

```mermaid
flowchart LR
  GL["gl_journal_raw.csv"] --> STG1["01_stg_gl_journal"]
  REV["revenue_subledger_raw.csv"] --> STG2["02_stg_revenue_subledger"]
  COA["chart_of_accounts.csv"] --> MART["03_mart_branch_pnl"]
  HIER["branch_hierarchy.csv"] --> MART
  STG1 --> MART
  STG2 --> MART
  MART --> REC["04_reconcile_parity"]
  LEG["legacy_branch_pnl_baseline.csv"] --> REC
  REC --> BRIEF["variance_brief.md"]
  REC --> EXC["exceptions.csv"]
  REC --> JSON["reconciliation_summary.json"]
```

## Quickstart

Requires Python 3.11+.

```bash
pip install -e ".[dev]"
pytest
ruff check
reconcile run --data-dir data/sample --out-dir out
```

Equivalent module invocation:

```bash
python -m reconciler run --data-dir data/sample --out-dir out
```

On interpreters where the launcher is `python3`, use `python3 -m reconciler ...`.

CI / cutover gating:

```bash
reconcile run --data-dir data/sample --out-dir out \
  --rounding-tolerance 0.02 \
  --material-threshold 1.00 \
  --strict
```

`--strict` returns exit code `1` when `MATERIAL_VARIANCE`, `MISSING_IN_NEW`, or `MISSING_IN_LEGACY` rows are present. Rounding deltas inside tolerance do not fail the gate.

Regenerate the committed synthetic extracts:

```bash
python scripts/generate_sample_data.py --out-dir data/sample
```

## Sample CLI output

Running the sample data produces a brief that is **not** cutover-ready, because the legacy baseline contains controlled exceptions:

```text
Northstar Field Services parallel-run reconciliation
Rows checked:     217
Match rate:       98.16%
Total net delta:  $5,139.52
Status counts:    MATCH=213  ROUNDING_DELTA=1  MATERIAL_VARIANCE=1  MISSING_IN_NEW=1  MISSING_IN_LEGACY=1
Cutover verdict:  NOT READY — material variances or missing lines require finance sign-off
```

| Branch | Period | P&L category | Legacy | New | Variance | Status |
| --- | --- | --- | --- | --- | --- | --- |
| BR-105 | 2026-12 | Direct Labor | -$4,593.37 | -$4,175.79 | $417.58 | `MATERIAL_VARIANCE` |
| BR-109 | 2026-12 | Other Operating | -$412.50 | — | $412.50 | `MISSING_IN_NEW` |
| BR-108 | 2026-12 | Contract Revenue | — | $4,309.45 | $4,309.45 | `MISSING_IN_LEGACY` |
| BR-103 | 2026-11 | Materials & Supplies | -$5,434.81 | -$5,434.82 | -$0.01 | `ROUNDING_DELTA` |

The Direct Labor variance is the legacy `1.10` burden-factor error. The `$0.01` materials line is a rounding delta inside the default `$0.02` tolerance.

Exact dollar amounts are produced by `reconcile run` and written to `out/variance_brief.md`. Generated `out/` files are gitignored.

## Status classification

| Status | Meaning |
| --- | --- |
| `MATCH` | New mart and legacy baseline agree to the penny |
| `ROUNDING_DELTA` | Non-zero variance within `--rounding-tolerance` |
| `MATERIAL_VARIANCE` | Variance above rounding tolerance |
| `MISSING_IN_NEW` | Legacy line absent from the new mart |
| `MISSING_IN_LEGACY` | New mart line absent from the legacy baseline |

Variance is always `new − legacy`, computed as `DECIMAL(18,2)`.

## Repository layout

```text
data/sample/                 Synthetic source extracts and legacy baseline
scripts/generate_sample_data.py
sql/                         Modular DuckDB / ANSI-style models
src/reconciler/              CLI, DuckDB engine, Decimal helpers, reports
tests/                       pytest coverage for ingestion, parity, and CLI
ARCHITECTURE.md              Parallel-run cutover validation
```

## License

MIT © Joshua Lawson
