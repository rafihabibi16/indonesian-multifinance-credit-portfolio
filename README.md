# Indonesian Multifinance Credit Portfolio Analysis

Interactive Streamlit dashboard for a synthetic Indonesian consumer-finance portfolio. Built as a Data Analyst internship portfolio project.

> **Data disclaimer:** All records are synthetic and do not represent actual customers, contracts, branches, or a real finance company.

## Dashboard features

- Portfolio KPIs: total disbursement, approval rate, delinquency rate, and NPL proxy (>90 days).
- Application and approval trends by month.
- Disbursement trend and payment-status composition.
- Delinquency comparison by financing product, branch city, and tenor.
- Affordability analysis using estimated Debt-to-Income Ratio (DTI).
- Down-payment (DP) risk segmentation, excluding Dana Tunai.
- DTI × DP risk matrix.
- Interactive filters for date, city, product, approval status, tenor, and employment type.
- Filtered transaction explorer and CSV download.

## Project structure

```text
Indonesian_Multifinance_Streamlit/
├── app.py
├── requirements.txt
├── README.md
├── run_app.bat
├── data/
│   └── cleaned_multifinance_data.csv
├── sql/
│   └── multifinance_portfolio_queries.sql
└── .streamlit/
    └── config.toml
```

## Dataset

The included `cleaned_multifinance_data.csv` contains 5,000 synthetic credit applications and 12 source columns:

- `application_id`, `application_date`
- `branch_city`, `product_type`
- `customer_age`, `monthly_income`, `employment_type`
- `loan_amount`, `down_payment_pct`, `tenor_months`
- `approval_status`, `payment_status`

The source data has six branch cities, three financing products, three employment types, and four tenor values (12, 24, 36, and 48 months).

## Baseline portfolio KPIs

The full unfiltered dataset produces the following baseline results:

| KPI | Baseline result |
|---|---:|
| Applications | 5,000 |
| Approved applications | 3,059 |
| Approval rate | 61.18% |
| Total disbursement | Rp62,513,924,223 |
| Delinquent contracts | 487 |
| Delinquency rate | 15.92% |
| NPL proxy contracts (>90 days) | 118 |
| NPL proxy rate | 3.86% |

These values are recalculated dynamically in the app when filters are changed.

## KPI definitions

| KPI | Definition |
|---|---|
| Total Disbursement | Sum of `loan_amount` where `approval_status = Approved` |
| Approval Rate | Approved applications / all applications |
| Delinquency Rate | (Telat 1–30 Hari + Macet >90 Hari) / Approved |
| NPL Proxy (>90 days) | Macet >90 Hari / Approved |

The NPL metric is explicitly labelled **NPL Proxy** because the dataset is synthetic and does not contain a full regulatory NPL classification, outstanding balance, or days-past-due history.

## Analytical assumptions

### DTI proxy
The dataset does not include the contractual monthly installment. For demonstration, estimated monthly installment is calculated as:

```text
estimated_monthly_installment =
    loan_amount * (1 + 0.012 * tenor_months) / tenor_months

DTI = estimated_monthly_installment / monthly_income
```

This assumes a flat financing charge of 1.2% per month. It is an illustrative proxy only; replace it with actual contractual installments and verified net income for real portfolio analysis.

### DP segmentation
`Dana Tunai` is excluded from DP risk comparisons because a 0% DP is not applicable to that product in this dataset. DP bands are evaluated for motor and electronics financing only.

### Interpretation cautions
- The dataset is synthetic and cross-sectional.
- Segment rates should always be reviewed together with their approved-contract counts.
- A high delinquency rate in a small segment may be volatile.
- Correlation and segment differences do not establish causality.
- DTI bands are exploratory review segments, not official underwriting cut-offs.

## Tools and methods

- **Python:** application logic and analysis.
- **Pandas / NumPy:** data preparation, segmentation, and KPI calculations.
- **Plotly:** interactive visualizations.
- **Streamlit:** dashboard application.
- **PostgreSQL:** portfolio analysis queries included in `sql/`.

## Run locally (Windows)

1. Install Python 3.10 or newer.
2. Extract this project folder.
3. Open Command Prompt or PowerShell in the project folder.
4. (Recommended) Create a virtual environment:

   ```bash
   python -m venv .venv
   .venv\Scripts\activate
   ```

5. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

6. Start the dashboard:

   ```bash
   python -m streamlit run app.py
   ```

7. Streamlit will open the dashboard in your browser, usually at `http://localhost:8501`.

You can also double-click `run_app.bat` after installing Python and dependencies.

## Deploy / share

The project can be deployed to Streamlit Community Cloud by connecting the GitHub repository and selecting `app.py` as the main file. Keep the CSV in the `data/` folder so the deployed app can load it. Do not upload confidential or real customer data.

## Resume-ready project description

**Bahasa Indonesia**
- Membangun dashboard interaktif portofolio pembiayaan konsumen menggunakan Python, Streamlit, Pandas, dan Plotly untuk memantau pencairan, approval, delinquency, dan NPL proxy.
- Melakukan segmentasi risiko berdasarkan produk, kota cabang, tenor, DTI, dan DP untuk mengidentifikasi area yang memerlukan perhatian manajemen risiko.
- Mengembangkan filter interaktif, visualisasi tren, risk matrix, dan fitur eksplorasi data dengan dataset sintetis sebanyak 5.000 pengajuan kredit.

**English**
- Developed an interactive consumer-finance portfolio dashboard using Python, Streamlit, Pandas, and Plotly to monitor disbursement, approval, delinquency, and NPL proxy metrics.
- Analyzed credit-risk segments by product, branch city, loan tenor, debt-to-income proxy, and down-payment bands.
- Implemented interactive filters, portfolio trends, risk visualizations, and downloadable transaction-level data using a 5,000-record synthetic dataset.
