-- 03_mart_branch_pnl.sql
-- Branch × period × P&L category rollup.
--
-- Source-of-truth split used by Northstar Field Services FP&A:
--   * Revenue categories come from the billing subledger (operational source).
--   * Expense categories come from the cleaned GL journal, mapped through
--     the chart of accounts.
--   * Only branches present on the active branch hierarchy are reported.
--
-- Sign convention: revenue is positive, expenses are negative, so
-- SUM(amount) equals branch operating profit. All money is DECIMAL(18,2).

CREATE OR REPLACE TABLE mart_branch_pnl AS
WITH expense_lines AS (
    SELECT
        g.branch_code,
        h.branch_name,
        h.region,
        g.period,
        c.pnl_category,
        c.pnl_section,
        CAST(
            -SUM(
                CASE
                    WHEN c.normal_balance = 'DEBIT' THEN g.net_amount
                    ELSE CAST(-g.net_amount AS DECIMAL(18, 2))
                END
            ) AS DECIMAL(18, 2)
        ) AS amount
    FROM stg_gl_journal g
    INNER JOIN chart_of_accounts c
        ON g.account_code = c.account_code
    INNER JOIN branch_hierarchy h
        ON g.branch_code = h.branch_code
    WHERE c.include_in_pnl = TRUE
      AND c.pnl_section = 'EXPENSE'
      AND h.is_active = TRUE
    GROUP BY
        g.branch_code,
        h.branch_name,
        h.region,
        g.period,
        c.pnl_category,
        c.pnl_section
),
revenue_lines AS (
    SELECT
        r.branch_code,
        h.branch_name,
        h.region,
        r.period,
        r.pnl_category,
        'REVENUE' AS pnl_section,
        CAST(SUM(r.net_revenue) AS DECIMAL(18, 2)) AS amount
    FROM stg_revenue_subledger r
    INNER JOIN branch_hierarchy h
        ON r.branch_code = h.branch_code
    WHERE h.is_active = TRUE
      AND r.pnl_category <> 'Unmapped Revenue'
    GROUP BY
        r.branch_code,
        h.branch_name,
        h.region,
        r.period,
        r.pnl_category
)
SELECT
    branch_code,
    branch_name,
    region,
    period,
    pnl_category,
    pnl_section,
    amount
FROM expense_lines
UNION ALL
SELECT
    branch_code,
    branch_name,
    region,
    period,
    pnl_category,
    pnl_section,
    amount
FROM revenue_lines;
