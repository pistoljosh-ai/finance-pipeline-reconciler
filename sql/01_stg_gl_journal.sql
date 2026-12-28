-- 01_stg_gl_journal.sql
-- Clean the messy GL journal export:
--   * trim identifiers and memos
--   * normalize mixed date formats (YYYY-MM-DD and MM/DD/YYYY)
--   * collapse exact duplicate rows after trimming
--   * keep a single row per journal_id + line_number
--   * normalize debit/credit sign variations into DECIMAL(18,2) amounts
--
-- Net amount convention: debit-positive (debit − credit). Expense accounts
-- therefore post positive net amounts; revenue accounts post negative net amounts.

CREATE OR REPLACE TABLE stg_gl_journal AS
WITH trimmed AS (
    SELECT
        TRIM(journal_id) AS journal_id,
        TRIM(line_number) AS line_number,
        TRIM(posting_date) AS posting_date_raw,
        UPPER(TRIM(branch_code)) AS branch_code,
        TRIM(account_code) AS account_code,
        TRIM(memo) AS memo,
        NULLIF(TRIM(debit_amount), '') AS debit_raw,
        NULLIF(TRIM(credit_amount), '') AS credit_raw,
        NULLIF(TRIM(signed_amount), '') AS signed_raw,
        TRIM(source_system) AS source_system
    FROM raw_gl_journal
    WHERE TRIM(COALESCE(journal_id, '')) <> ''
),
deduped_exact AS (
    SELECT DISTINCT
        journal_id,
        line_number,
        posting_date_raw,
        branch_code,
        account_code,
        memo,
        debit_raw,
        credit_raw,
        signed_raw,
        source_system
    FROM trimmed
),
deduped_keys AS (
    SELECT
        journal_id,
        line_number,
        posting_date_raw,
        branch_code,
        account_code,
        memo,
        debit_raw,
        credit_raw,
        signed_raw,
        source_system
    FROM (
        SELECT
            deduped_exact.*,
            ROW_NUMBER() OVER (
                PARTITION BY journal_id, line_number
                ORDER BY posting_date_raw, debit_raw, credit_raw, signed_raw
            ) AS row_rank
        FROM deduped_exact
    ) ranked
    WHERE row_rank = 1
),
parsed AS (
    SELECT
        journal_id,
        CAST(line_number AS INTEGER) AS line_number,
        CASE
            WHEN posting_date_raw LIKE '____-__-__'
                THEN CAST(posting_date_raw AS DATE)
            WHEN posting_date_raw LIKE '__/__/____'
                THEN CAST(strptime(posting_date_raw, '%m/%d/%Y') AS DATE)
            ELSE NULL
        END AS posting_date,
        branch_code,
        account_code,
        memo,
        CAST(debit_raw AS DECIMAL(18, 2)) AS debit_amount,
        CAST(credit_raw AS DECIMAL(18, 2)) AS credit_amount,
        CAST(signed_raw AS DECIMAL(18, 2)) AS signed_amount,
        source_system
    FROM deduped_keys
),
normalized AS (
    SELECT
        journal_id,
        line_number,
        posting_date,
        branch_code,
        account_code,
        memo,
        source_system,
        CASE
            -- Credit stored as a negative debit.
            WHEN debit_amount IS NOT NULL
                 AND debit_amount < CAST(0 AS DECIMAL(18, 2))
                 AND COALESCE(credit_amount, CAST(0 AS DECIMAL(18, 2))) = CAST(0 AS DECIMAL(18, 2))
                THEN CAST(0 AS DECIMAL(18, 2))
            -- Debit stored as a negative credit.
            WHEN credit_amount IS NOT NULL
                 AND credit_amount < CAST(0 AS DECIMAL(18, 2))
                 AND COALESCE(debit_amount, CAST(0 AS DECIMAL(18, 2))) = CAST(0 AS DECIMAL(18, 2))
                THEN CAST(-credit_amount AS DECIMAL(18, 2))
            WHEN debit_amount IS NOT NULL OR credit_amount IS NOT NULL
                THEN COALESCE(debit_amount, CAST(0 AS DECIMAL(18, 2)))
            WHEN signed_amount IS NOT NULL AND signed_amount > CAST(0 AS DECIMAL(18, 2))
                THEN signed_amount
            ELSE CAST(0 AS DECIMAL(18, 2))
        END AS debit_normalized,
        CASE
            WHEN debit_amount IS NOT NULL
                 AND debit_amount < CAST(0 AS DECIMAL(18, 2))
                 AND COALESCE(credit_amount, CAST(0 AS DECIMAL(18, 2))) = CAST(0 AS DECIMAL(18, 2))
                THEN CAST(-debit_amount AS DECIMAL(18, 2))
            WHEN credit_amount IS NOT NULL
                 AND credit_amount < CAST(0 AS DECIMAL(18, 2))
                 AND COALESCE(debit_amount, CAST(0 AS DECIMAL(18, 2))) = CAST(0 AS DECIMAL(18, 2))
                THEN CAST(0 AS DECIMAL(18, 2))
            WHEN debit_amount IS NOT NULL OR credit_amount IS NOT NULL
                THEN COALESCE(credit_amount, CAST(0 AS DECIMAL(18, 2)))
            WHEN signed_amount IS NOT NULL AND signed_amount < CAST(0 AS DECIMAL(18, 2))
                THEN CAST(-signed_amount AS DECIMAL(18, 2))
            ELSE CAST(0 AS DECIMAL(18, 2))
        END AS credit_normalized
    FROM parsed
    WHERE posting_date IS NOT NULL
)
SELECT
    journal_id,
    line_number,
    posting_date,
    strftime(posting_date, '%Y-%m') AS period,
    branch_code,
    account_code,
    memo,
    debit_normalized AS debit_amount,
    credit_normalized AS credit_amount,
    CAST(debit_normalized - credit_normalized AS DECIMAL(18, 2)) AS net_amount,
    source_system
FROM normalized;
