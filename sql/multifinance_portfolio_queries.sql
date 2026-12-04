/*
Portfolio SQL: Indonesian Multifinance Credit Applications
Dialect: PostgreSQL 14+
Table: cleaned_multifinance_data

Business definitions:
- Total disbursement: SUM(loan_amount) for Approved applications.
- Delinquency: payment_status IN ('Telat 1-30 Hari', 'Macet >90 Hari').
- NPL proxy: payment_status = 'Macet >90 Hari'.
- Delinquency/NPL rates use Approved contracts as denominator.
- DTI proxy: estimated monthly installment / monthly_income.
  Because the dataset has no installment column, use the synthetic flat-rate
  assumption: installment = loan_amount * (1 + 0.012 * tenor_months) / tenor_months.
  Replace this formula with actual contractual installment when available.
- DP analysis excludes Dana Tunai because its DP is not applicable (0%).

Suggested table schema (run once before importing the CSV):
CREATE TABLE cleaned_multifinance_data (
    application_id      VARCHAR(20) PRIMARY KEY,
    application_date    DATE NOT NULL,
    branch_city         VARCHAR(50) NOT NULL,
    product_type        VARCHAR(50) NOT NULL,
    customer_age        SMALLINT NOT NULL,
    monthly_income      NUMERIC(14,2) NOT NULL,
    employment_type     VARCHAR(50) NOT NULL,
    loan_amount         NUMERIC(16,2) NOT NULL,
    down_payment_pct    NUMERIC(5,2) NOT NULL,
    tenor_months        SMALLINT NOT NULL,
    approval_status     VARCHAR(20) NOT NULL,
    payment_status      VARCHAR(30)
);

For psql local import:
\copy cleaned_multifinance_data FROM 'cleaned_multifinance_data.csv' WITH (FORMAT CSV, HEADER TRUE, ENCODING 'UTF8');
*/


/* ============================================================
   QUERY 1 — Executive KPI: applications, approval rate,
             total disbursement, and average approved ticket size
   ============================================================ */
WITH application_summary AS (
    SELECT
        application_id,
        approval_status,
        loan_amount,
        CASE
            WHEN approval_status = 'Approved' THEN loan_amount
            ELSE 0
        END AS disbursed_amount
    FROM cleaned_multifinance_data
),
kpi AS (
    SELECT
        COUNT(*) AS total_applications,
        SUM(CASE WHEN approval_status = 'Approved' THEN 1 ELSE 0 END) AS approved_applications,
        SUM(CASE WHEN approval_status = 'Rejected' THEN 1 ELSE 0 END) AS rejected_applications,
        SUM(disbursed_amount) AS total_disbursement,
        AVG(CASE WHEN approval_status = 'Approved' THEN loan_amount END) AS avg_approved_loan
    FROM application_summary
)
SELECT
    total_applications,
    approved_applications,
    rejected_applications,
    ROUND(100.0 * approved_applications / NULLIF(total_applications, 0), 2) AS approval_rate_pct,
    total_disbursement,
    ROUND(avg_approved_loan, 2) AS avg_approved_loan
FROM kpi;


/* ============================================================
   QUERY 2 — Delinquency and NPL by financing product
   ============================================================ */
WITH approved_contracts AS (
    SELECT
        product_type,
        loan_amount,
        CASE
            WHEN payment_status IN ('Telat 1-30 Hari', 'Macet >90 Hari') THEN 1
            ELSE 0
        END AS delinquent_flag,
        CASE
            WHEN payment_status = 'Macet >90 Hari' THEN 1
            ELSE 0
        END AS npl_flag
    FROM cleaned_multifinance_data
    WHERE approval_status = 'Approved'
),
product_aggregation AS (
    SELECT
        product_type,
        COUNT(*) AS approved_count,
        SUM(loan_amount) AS total_disbursement,
        SUM(delinquent_flag) AS delinquent_count,
        SUM(npl_flag) AS npl_count
    FROM approved_contracts
    GROUP BY product_type
),
product_rates AS (
    SELECT
        product_type,
        approved_count,
        total_disbursement,
        delinquent_count,
        npl_count,
        ROUND(100.0 * delinquent_count / NULLIF(approved_count, 0), 2) AS delinquency_rate_pct,
        ROUND(100.0 * npl_count / NULLIF(approved_count, 0), 2) AS npl_rate_pct
    FROM product_aggregation
)
SELECT
    *,
    DENSE_RANK() OVER (ORDER BY delinquency_rate_pct DESC) AS delinquency_risk_rank
FROM product_rates
ORDER BY delinquency_risk_rank, product_type;


/* ============================================================
   QUERY 3 — Delinquency by branch city AND tenor
             UNION ALL aligns both dimensions in one result set.
             Window function ranks segments within each dimension.
   ============================================================ */
WITH approved_segments AS (
    SELECT
        'Kota Cabang' AS segment_type,
        branch_city AS segment_value,
        loan_amount,
        payment_status
    FROM cleaned_multifinance_data
    WHERE approval_status = 'Approved'

    UNION ALL

    SELECT
        'Tenor' AS segment_type,
        CAST(tenor_months AS VARCHAR(10)) || ' bulan' AS segment_value,
        loan_amount,
        payment_status
    FROM cleaned_multifinance_data
    WHERE approval_status = 'Approved'
),
segment_aggregation AS (
    SELECT
        segment_type,
        segment_value,
        COUNT(*) AS approved_count,
        SUM(loan_amount) AS total_disbursement,
        SUM(CASE
                WHEN payment_status IN ('Telat 1-30 Hari', 'Macet >90 Hari') THEN 1
                ELSE 0
            END) AS delinquent_count,
        SUM(CASE WHEN payment_status = 'Macet >90 Hari' THEN 1 ELSE 0 END) AS npl_count
    FROM approved_segments
    GROUP BY segment_type, segment_value
),
segment_rates AS (
    SELECT
        segment_type,
        segment_value,
        approved_count,
        total_disbursement,
        delinquent_count,
        npl_count,
        ROUND(100.0 * delinquent_count / NULLIF(approved_count, 0), 2) AS delinquency_rate_pct,
        ROUND(100.0 * npl_count / NULLIF(approved_count, 0), 2) AS npl_rate_pct
    FROM segment_aggregation
)
SELECT
    *,
    DENSE_RANK() OVER (
        PARTITION BY segment_type
        ORDER BY delinquency_rate_pct DESC
    ) AS risk_rank_within_segment
FROM segment_rates
ORDER BY segment_type, risk_rank_within_segment, segment_value;


/* ============================================================
   QUERY 4 — DTI bands vs delinquency and NPL
             DTI is an estimate because monthly installment is
             not an explicit column in the source dataset.
   ============================================================ */
WITH approved_dti AS (
    SELECT
        application_id,
        payment_status,
        (
            loan_amount * (1 + 0.012 * tenor_months)
            / NULLIF(tenor_months, 0)
        ) / NULLIF(monthly_income, 0) AS dti_ratio
    FROM cleaned_multifinance_data
    WHERE approval_status = 'Approved'
),
dti_bands AS (
    SELECT
        application_id,
        payment_status,
        dti_ratio,
        CASE
            WHEN dti_ratio <= 0.20 THEN '<=20%'
            WHEN dti_ratio <= 0.30 THEN '>20-30%'
            WHEN dti_ratio <= 0.40 THEN '>30-40%'
            ELSE '>40%'
        END AS dti_band
    FROM approved_dti
),
dti_aggregation AS (
    SELECT
        dti_band,
        COUNT(*) AS approved_count,
        AVG(dti_ratio) AS avg_dti_ratio,
        SUM(CASE
                WHEN payment_status IN ('Telat 1-30 Hari', 'Macet >90 Hari') THEN 1
                ELSE 0
            END) AS delinquent_count,
        SUM(CASE WHEN payment_status = 'Macet >90 Hari' THEN 1 ELSE 0 END) AS npl_count
    FROM dti_bands
    GROUP BY dti_band
),
dti_rates AS (
    SELECT
        dti_band,
        approved_count,
        avg_dti_ratio,
        delinquent_count,
        npl_count,
        ROUND(100.0 * delinquent_count / NULLIF(approved_count, 0), 2) AS delinquency_rate_pct,
        ROUND(100.0 * npl_count / NULLIF(approved_count, 0), 2) AS npl_rate_pct
    FROM dti_aggregation
)
SELECT
    *,
    DENSE_RANK() OVER (ORDER BY delinquency_rate_pct DESC) AS delinquency_risk_rank
FROM dti_rates
ORDER BY delinquency_risk_rank, dti_band;


/* ============================================================
   QUERY 5 — DP bands vs delinquency by product
             Dana Tunai is excluded because DP=0 means not applicable,
             not a genuinely low down-payment customer.
   ============================================================ */
WITH dp_population AS (
    SELECT
        application_id,
        product_type,
        down_payment_pct,
        payment_status
    FROM cleaned_multifinance_data
    WHERE approval_status = 'Approved'
      AND product_type IN ('Pembiayaan Motor', 'Elektronik & Gadget')
      AND down_payment_pct > 0
),
dp_bands AS (
    SELECT
        application_id,
        product_type,
        payment_status,
        down_payment_pct,
        CASE
            WHEN down_payment_pct <= 15 THEN '<=15%'
            WHEN down_payment_pct <= 20 THEN '>15-20%'
            WHEN down_payment_pct <= 25 THEN '>20-25%'
            WHEN down_payment_pct <= 30 THEN '>25-30%'
            ELSE '>30%'
        END AS dp_band
    FROM dp_population
),
dp_aggregation AS (
    SELECT
        product_type,
        dp_band,
        COUNT(*) AS approved_count,
        AVG(down_payment_pct) AS avg_dp_pct,
        SUM(CASE
                WHEN payment_status IN ('Telat 1-30 Hari', 'Macet >90 Hari') THEN 1
                ELSE 0
            END) AS delinquent_count,
        SUM(CASE WHEN payment_status = 'Macet >90 Hari' THEN 1 ELSE 0 END) AS npl_count
    FROM dp_bands
    GROUP BY product_type, dp_band
),
dp_rates AS (
    SELECT
        product_type,
        dp_band,
        approved_count,
        avg_dp_pct,
        delinquent_count,
        npl_count,
        ROUND(100.0 * delinquent_count / NULLIF(approved_count, 0), 2) AS delinquency_rate_pct,
        ROUND(100.0 * npl_count / NULLIF(approved_count, 0), 2) AS npl_rate_pct
    FROM dp_aggregation
)
SELECT
    *,
    DENSE_RANK() OVER (
        PARTITION BY product_type
        ORDER BY delinquency_rate_pct DESC
    ) AS dp_band_risk_rank_within_product
FROM dp_rates
ORDER BY product_type, dp_band_risk_rank_within_product, dp_band;
