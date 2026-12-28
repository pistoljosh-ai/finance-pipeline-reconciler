-- 02_stg_revenue_subledger.sql
-- Clean the billing / revenue subledger:
--   * trim and case-normalize branch and status codes
--   * normalize mixed invoice dates
--   * keep posted / paid invoices only (voids and cancellations drop out)
--   * collapse duplicate invoice_id rows
--   * cast money to DECIMAL(18,2); P&L revenue is gross minus tax

CREATE OR REPLACE TABLE stg_revenue_subledger AS
WITH trimmed AS (
    SELECT
        TRIM(invoice_id) AS invoice_id,
        TRIM(invoice_date) AS invoice_date_raw,
        UPPER(TRIM(branch_code)) AS branch_code,
        TRIM(invoice_period) AS invoice_period_raw,
        UPPER(TRIM(revenue_type)) AS revenue_type,
        NULLIF(TRIM(gross_amount), '') AS gross_raw,
        NULLIF(TRIM(tax_amount), '') AS tax_raw,
        UPPER(TRIM(status)) AS status
    FROM raw_revenue_subledger
    WHERE TRIM(COALESCE(invoice_id, '')) <> ''
),
deduped AS (
    SELECT
        invoice_id,
        invoice_date_raw,
        branch_code,
        invoice_period_raw,
        revenue_type,
        gross_raw,
        tax_raw,
        status
    FROM (
        SELECT
            trimmed.*,
            ROW_NUMBER() OVER (
                PARTITION BY invoice_id
                ORDER BY invoice_date_raw, gross_raw
            ) AS row_rank
        FROM (
            SELECT DISTINCT
                invoice_id,
                invoice_date_raw,
                branch_code,
                invoice_period_raw,
                revenue_type,
                gross_raw,
                tax_raw,
                status
            FROM trimmed
        ) trimmed
    ) ranked
    WHERE row_rank = 1
),
parsed AS (
    SELECT
        invoice_id,
        CASE
            WHEN invoice_date_raw LIKE '____-__-__'
                THEN CAST(invoice_date_raw AS DATE)
            WHEN invoice_date_raw LIKE '__/__/____'
                THEN CAST(strptime(invoice_date_raw, '%m/%d/%Y') AS DATE)
            ELSE NULL
        END AS invoice_date,
        branch_code,
        invoice_period_raw,
        revenue_type,
        CAST(gross_raw AS DECIMAL(18, 2)) AS gross_amount,
        COALESCE(CAST(tax_raw AS DECIMAL(18, 2)), CAST(0 AS DECIMAL(18, 2))) AS tax_amount,
        status
    FROM deduped
)
SELECT
    invoice_id,
    invoice_date,
    CASE
        WHEN invoice_period_raw LIKE '____-__'
            THEN invoice_period_raw
        WHEN invoice_period_raw LIKE '____/__'
            THEN REPLACE(invoice_period_raw, '/', '-')
        ELSE strftime(invoice_date, '%Y-%m')
    END AS period,
    branch_code,
    revenue_type,
    CASE revenue_type
        WHEN 'SERVICE' THEN 'Service Revenue'
        WHEN 'PARTS' THEN 'Parts Revenue'
        WHEN 'CONTRACT' THEN 'Contract Revenue'
        ELSE 'Unmapped Revenue'
    END AS pnl_category,
    gross_amount,
    tax_amount,
    CAST(gross_amount - tax_amount AS DECIMAL(18, 2)) AS net_revenue,
    status
FROM parsed
WHERE invoice_date IS NOT NULL
  AND status IN ('POSTED', 'PAID');
