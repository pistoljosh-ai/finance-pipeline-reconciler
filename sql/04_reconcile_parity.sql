-- 04_reconcile_parity.sql
-- Full outer join of the new branch P&L mart against the legacy baseline.
-- Variance is exact penny arithmetic: new_amount − legacy_amount.
--
-- Status classification (tolerances come from recon_config):
--   MATCH              both sides present and variance = 0.00
--   ROUNDING_DELTA     both sides present and 0 < |variance| <= rounding_tolerance
--   MATERIAL_VARIANCE  both sides present and |variance| > rounding_tolerance
--   MISSING_IN_NEW     legacy row has no matching mart row
--   MISSING_IN_LEGACY  mart row has no matching legacy row

CREATE OR REPLACE TABLE reconcile_parity AS
WITH joined AS (
    SELECT
        COALESCE(n.branch_code, l.branch_code) AS branch_code,
        COALESCE(n.branch_name, h.branch_name) AS branch_name,
        COALESCE(n.region, h.region, 'UNMAPPED') AS region,
        COALESCE(n.period, l.period) AS period,
        COALESCE(n.pnl_category, l.pnl_category) AS pnl_category,
        COALESCE(n.pnl_section, 'UNKNOWN') AS pnl_section,
        l.amount AS legacy_amount,
        n.amount AS new_amount,
        CAST(
            COALESCE(n.amount, CAST(0 AS DECIMAL(18, 2)))
            - COALESCE(l.amount, CAST(0 AS DECIMAL(18, 2)))
            AS DECIMAL(18, 2)
        ) AS variance
    FROM mart_branch_pnl n
    FULL OUTER JOIN legacy_branch_pnl_baseline l
        ON n.branch_code = l.branch_code
       AND n.period = l.period
       AND n.pnl_category = l.pnl_category
    LEFT JOIN branch_hierarchy h
        ON COALESCE(n.branch_code, l.branch_code) = h.branch_code
)
SELECT
    j.branch_code,
    j.branch_name,
    j.region,
    j.period,
    j.pnl_category,
    j.pnl_section,
    j.legacy_amount,
    j.new_amount,
    j.variance,
    CAST(ABS(j.variance) AS DECIMAL(18, 2)) AS abs_variance,
    CASE
        WHEN j.new_amount IS NULL THEN 'MISSING_IN_NEW'
        WHEN j.legacy_amount IS NULL THEN 'MISSING_IN_LEGACY'
        WHEN j.variance = CAST(0 AS DECIMAL(18, 2)) THEN 'MATCH'
        WHEN ABS(j.variance) <= cfg.rounding_tolerance THEN 'ROUNDING_DELTA'
        ELSE 'MATERIAL_VARIANCE'
    END AS status,
    CASE
        WHEN j.new_amount IS NULL OR j.legacy_amount IS NULL THEN TRUE
        WHEN ABS(j.variance) >= cfg.material_threshold THEN TRUE
        ELSE FALSE
    END AS is_material,
    cfg.rounding_tolerance,
    cfg.material_threshold
FROM joined j
CROSS JOIN recon_config cfg;
