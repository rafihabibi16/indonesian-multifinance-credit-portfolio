from __future__ import annotations

from pathlib import Path
import io
import math

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st


# ---------------------------------------------------------------------
# Page configuration and visual theme
# ---------------------------------------------------------------------
st.set_page_config(
    page_title="Indonesian Multifinance | Credit Portfolio",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

NAVY = "#10243A"
NAVY_2 = "#183B56"
BLUE = "#2878B5"
TEAL = "#16A6A1"
GOLD = "#E5A93D"
RED = "#D95D5D"
MUTED = "#64748B"
LIGHT_BG = "#F4F7FB"
PALETTE = [BLUE, TEAL, GOLD, RED, "#7C6BC4", "#6C8EAD"]

st.markdown(
    f"""
    <style>
      @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&display=swap');
      html, body, [class*="css"] {{ font-family: 'DM Sans', sans-serif; }}
      .stApp {{ background: {LIGHT_BG}; }}
      [data-testid="stHeader"] {{ background: rgba(244,247,251,0.92); }}
      [data-testid="stSidebar"] {{ background: #FFFFFF; border-right: 1px solid #E5EAF0; }}
      .block-container {{ padding-top: 1.25rem; padding-bottom: 2rem; max-width: 1500px; }}
      .hero {{
        background: linear-gradient(115deg, {NAVY} 0%, {NAVY_2} 72%, #1C6072 100%);
        padding: 1.55rem 1.8rem; border-radius: 18px; color: white;
        margin-bottom: 1.1rem; box-shadow: 0 8px 24px rgba(16,36,58,.12);
      }}
      .hero h1 {{ color: white; font-size: 1.75rem; margin: 0 0 .35rem 0; font-weight: 800; }}
      .hero p {{ color: #DCE8F1; margin: 0; font-size: .94rem; }}
      .eyebrow {{ color: #8ED8D4; text-transform: uppercase; letter-spacing: .12em;
                  font-size: .72rem; font-weight: 700; margin-bottom: .45rem; }}
      .kpi-card {{
        background: white; border: 1px solid #E4EAF1; border-radius: 15px;
        padding: 1rem 1.05rem; min-height: 126px;
        box-shadow: 0 3px 12px rgba(15,35,55,.045);
      }}
      .kpi-label {{ color: {MUTED}; font-size: .76rem; font-weight: 700;
                    text-transform: uppercase; letter-spacing: .055em; }}
      .kpi-value {{ color: {NAVY}; font-size: 1.55rem; font-weight: 800;
                    margin-top: .45rem; line-height: 1.2; }}
      .kpi-note {{ color: #8290A0; font-size: .72rem; margin-top: .45rem; }}
      .section-title {{ color: {NAVY}; font-size: 1.08rem; font-weight: 800;
                        margin: .25rem 0 .2rem 0; }}
      .section-subtitle {{ color: {MUTED}; font-size: .82rem; margin-bottom: .65rem; }}
      .insight {{
        background: white; border: 1px solid #E4EAF1; border-left: 4px solid {TEAL};
        border-radius: 11px; padding: .9rem 1rem; margin-bottom: .65rem;
      }}
      .insight b {{ color: {NAVY}; }}
      .insight p {{ color: #526274; margin: .3rem 0 0 0; font-size: .86rem; }}
      .small-note {{ color: #718096; font-size: .75rem; }}
      div[data-testid="stMetric"] {{
        background: white; border: 1px solid #E4EAF1; padding: .8rem 1rem;
        border-radius: 13px; box-shadow: 0 3px 12px rgba(15,35,55,.04);
      }}
      div[data-testid="stTabs"] button {{ font-weight: 700; }}
      .stDownloadButton button {{ border-radius: 9px; }}
      footer {{ visibility: hidden; }}
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------
# Data loading and preparation
# ---------------------------------------------------------------------
REQUIRED_COLUMNS = [
    "application_id", "application_date", "branch_city", "product_type",
    "customer_age", "monthly_income", "employment_type", "loan_amount",
    "down_payment_pct", "tenor_months", "approval_status", "payment_status",
]
DATA_PATH = Path(__file__).parent / "data" / "cleaned_multifinance_data.csv"


@st.cache_data(show_spinner=False)
def read_default_data(path: str, modified_time: float) -> pd.DataFrame:
    return pd.read_csv(path)


@st.cache_data(show_spinner=False)
def read_uploaded_data(file_bytes: bytes) -> pd.DataFrame:
    return pd.read_csv(io.BytesIO(file_bytes))


def prepare_data(raw: pd.DataFrame) -> pd.DataFrame:
    missing_cols = [c for c in REQUIRED_COLUMNS if c not in raw.columns]
    if missing_cols:
        raise ValueError("Kolom wajib tidak ditemukan: " + ", ".join(missing_cols))

    data = raw[REQUIRED_COLUMNS].copy()
    for col in ["application_id", "branch_city", "product_type",
                "employment_type", "approval_status", "payment_status"]:
        data[col] = data[col].astype("string").str.strip()

    data["application_date"] = pd.to_datetime(data["application_date"], errors="coerce")
    numeric_cols = [
        "customer_age", "monthly_income", "loan_amount",
        "down_payment_pct", "tenor_months",
    ]
    for col in numeric_cols:
        data[col] = pd.to_numeric(data[col], errors="coerce")

    # Blank payment status is expected for rejected applications.
    # Do not fill it with "Lancar"; that would distort repayment-risk metrics.
    data["is_approved"] = data["approval_status"].eq("Approved")
    data["is_rejected"] = data["approval_status"].eq("Rejected")
    data["is_delinquent"] = (
        data["is_approved"]
        & data["payment_status"].isin(["Telat 1-30 Hari", "Macet >90 Hari"])
    )
    data["is_npl_90_plus"] = (
        data["is_approved"] & data["payment_status"].eq("Macet >90 Hari")
    )
    data["disbursed_amount"] = np.where(data["is_approved"], data["loan_amount"], 0)

    # Analytical DTI proxy: the source dataset has no contractual installment.
    # Assumption: flat financing charge of 1.2% per month, for portfolio demo only.
    valid_dti = (
        data["monthly_income"].gt(0)
        & data["tenor_months"].gt(0)
        & data["loan_amount"].notna()
    )
    data["estimated_monthly_installment"] = np.where(
        valid_dti,
        data["loan_amount"] * (1 + 0.012 * data["tenor_months"])
        / data["tenor_months"],
        np.nan,
    )
    data["dti_ratio"] = data["estimated_monthly_installment"] / data["monthly_income"]

    dti_bins = [-np.inf, 0.20, 0.30, 0.40, np.inf]
    dti_labels = ["≤20%", ">20–30%", ">30–40%", ">40%"]
    data["dti_band"] = pd.cut(
        data["dti_ratio"], bins=dti_bins, labels=dti_labels, right=True
    ).astype("string")

    # DP is not applicable to Dana Tunai. Exclude it from DP comparisons.
    dp_bins = [-np.inf, 15, 20, 25, 30, np.inf]
    dp_labels = ["≤15%", ">15–20%", ">20–25%", ">25–30%", ">30%"]
    data["dp_band"] = pd.cut(
        data["down_payment_pct"], bins=dp_bins, labels=dp_labels, right=True
    ).astype("string")
    data.loc[data["product_type"].eq("Dana Tunai"), "dp_band"] = "Tidak berlaku"

    data["application_month"] = data["application_date"].dt.to_period("M").astype("string")
    return data


# ---------------------------------------------------------------------
# Formatting and analysis helpers
# ---------------------------------------------------------------------
def fmt_rp(value: float) -> str:
    return "Rp " + f"{value:,.0f}".replace(",", ".")


def fmt_rp_billion(value: float) -> str:
    return "Rp " + f"{value / 1_000_000_000:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") + " M"


def fmt_pct(value: float) -> str:
    return f"{value:.2f}%".replace(".", ",")


def risk_summary(data: pd.DataFrame, group_col: str) -> pd.DataFrame:
    approved = data[data["is_approved"]].copy()
    if approved.empty:
        return pd.DataFrame(columns=[
            group_col, "approved_count", "delinquent_count", "npl_count",
            "disbursement", "delinquency_rate", "npl_rate",
        ])
    out = approved.groupby(group_col, dropna=False).agg(
        approved_count=("application_id", "nunique"),
        delinquent_count=("is_delinquent", "sum"),
        npl_count=("is_npl_90_plus", "sum"),
        disbursement=("disbursed_amount", "sum"),
        average_dti=("dti_ratio", "mean"),
    ).reset_index()
    out["delinquency_rate"] = out["delinquent_count"] / out["approved_count"].replace(0, np.nan)
    out["npl_rate"] = out["npl_count"] / out["approved_count"].replace(0, np.nan)
    return out


def risk_bar(data: pd.DataFrame, category: str, title: str, color: str = BLUE):
    if data.empty:
        st.info("Tidak ada data untuk filter yang dipilih.")
        return
    chart_data = data.sort_values("delinquency_rate", ascending=True).copy()
    chart_data["rate_label"] = chart_data["delinquency_rate"].map(lambda x: f"{x:.2%}")
    fig = px.bar(
        chart_data, x="delinquency_rate", y=category, orientation="h",
        text="rate_label", color_discrete_sequence=[color],
        hover_data={
            "approved_count": True, "delinquent_count": True,
            "npl_count": True, "disbursement": ":,.0f",
            "delinquency_rate": ":.2%", "rate_label": False,
        },
    )
    fig.update_traces(textposition="outside", cliponaxis=False, marker_line_width=0)
    fig.update_layout(
        title=title, title_font_size=15, title_font_color=NAVY,
        xaxis_title="Delinquency rate", yaxis_title="",
        xaxis_tickformat=".0%", showlegend=False,
        margin=dict(l=12, r=48, t=52, b=25), height=350,
        plot_bgcolor="white", paper_bgcolor="white",
        font=dict(family="DM Sans, sans-serif", color="#334155"),
    )
    fig.update_xaxes(gridcolor="#E8EDF3", zeroline=False)
    fig.update_yaxes(showgrid=False)
    st.plotly_chart(fig, use_container_width=True)


def style_plot(fig, height: int = 350):
    fig.update_layout(
        height=height, margin=dict(l=12, r=18, t=52, b=30),
        plot_bgcolor="white", paper_bgcolor="white",
        font=dict(family="DM Sans, sans-serif", color="#334155"),
        title_font=dict(size=15, color=NAVY),
        legend_title_text="",
    )
    fig.update_xaxes(gridcolor="#E8EDF3", zeroline=False)
    fig.update_yaxes(gridcolor="#E8EDF3", zeroline=False)
    return fig


# ---------------------------------------------------------------------
# Sidebar: source and filters
# ---------------------------------------------------------------------
st.sidebar.markdown("## 📊 Multifinance Analytics")
st.sidebar.caption("Credit portfolio monitoring • Synthetic case study")
uploaded = st.sidebar.file_uploader(
    "Ganti dataset (opsional)", type=["csv"],
    help="Secara default aplikasi memakai cleaned_multifinance_data.csv yang disertakan.",
)

try:
    if uploaded is not None:
        raw_df = read_uploaded_data(uploaded.getvalue())
        source_label = uploaded.name
    else:
        if not DATA_PATH.exists():
            st.error("File data tidak ditemukan. Pastikan file CSV ada di folder data/.")
            st.stop()
        raw_df = read_default_data(str(DATA_PATH), DATA_PATH.stat().st_mtime)
        source_label = "cleaned_multifinance_data.csv"
    df = prepare_data(raw_df)
except Exception as exc:
    st.error(f"Gagal membaca dataset: {exc}")
    st.stop()

st.sidebar.markdown("---")
st.sidebar.markdown("### Filter analisis")

min_date = df["application_date"].min().date()
max_date = df["application_date"].max().date()
date_value = st.sidebar.date_input(
    "Periode pengajuan",
    value=(min_date, max_date),
    min_value=min_date,
    max_value=max_date,
    key="date_filter",
)
if isinstance(date_value, (tuple, list)) and len(date_value) == 2:
    start_date, end_date = date_value
else:
    start_date = end_date = date_value

cities = sorted(df["branch_city"].dropna().unique().tolist())
products = sorted(df["product_type"].dropna().unique().tolist())
statuses = sorted(df["approval_status"].dropna().unique().tolist())
tenors = sorted(df["tenor_months"].dropna().unique().tolist())
employment_types = sorted(df["employment_type"].dropna().unique().tolist())

sel_cities = st.sidebar.multiselect("Kota cabang", cities, default=cities, key="city_filter")
sel_products = st.sidebar.multiselect("Produk pembiayaan", products, default=products, key="product_filter")
sel_statuses = st.sidebar.multiselect("Status pengajuan", statuses, default=statuses, key="status_filter")
sel_tenors = st.sidebar.multiselect("Tenor (bulan)", tenors, default=tenors, key="tenor_filter")
sel_employment = st.sidebar.multiselect(
    "Jenis pekerjaan", employment_types, default=employment_types, key="employment_filter"
)

def reset_filters():
    for key in ["date_filter", "city_filter", "product_filter", "status_filter",
                "tenor_filter", "employment_filter"]:
        if key in st.session_state:
            del st.session_state[key]

st.sidebar.button("Reset semua filter", use_container_width=True, on_click=reset_filters)

filtered = df[
    df["application_date"].dt.date.between(start_date, end_date)
    & df["branch_city"].isin(sel_cities)
    & df["product_type"].isin(sel_products)
    & df["approval_status"].isin(sel_statuses)
    & df["tenor_months"].isin(sel_tenors)
    & df["employment_type"].isin(sel_employment)
].copy()

# ---------------------------------------------------------------------
# Header and KPI calculations
# ---------------------------------------------------------------------
st.markdown(
    """
    <div class="hero">
      <div class="eyebrow">Data analyst portfolio • Consumer finance</div>
      <h1>Indonesian Multifinance Credit Portfolio Analysis</h1>
      <p>Monitoring pengajuan, pencairan, kualitas pembayaran, dan segmentasi risiko pembiayaan konsumen.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

total_apps = filtered["application_id"].nunique()
approved = filtered[filtered["is_approved"]]
approved_count = approved["application_id"].nunique()
disbursement = approved["loan_amount"].sum()
approval_rate = approved_count / total_apps if total_apps else 0
delinquent_count = int(approved["is_delinquent"].sum())
npl_count = int(approved["is_npl_90_plus"].sum())
delinquency_rate = delinquent_count / approved_count if approved_count else 0
npl_rate = npl_count / approved_count if approved_count else 0
rejected_count = int(filtered["is_rejected"].sum())

st.markdown(
    f'<div class="section-title">Ringkasan portofolio</div>'
    f'<div class="section-subtitle">Berdasarkan {total_apps:,} pengajuan pada filter aktif • Sumber: {source_label}</div>',
    unsafe_allow_html=True,
)

kpis = [
    ("TOTAL DISBURSEMENT", fmt_rp_billion(disbursement), f"{approved_count:,} kontrak disetujui"),
    ("APPROVAL RATE", fmt_pct(approval_rate * 100), f"{approved_count:,} dari {total_apps:,} pengajuan"),
    ("DELINQUENCY RATE", fmt_pct(delinquency_rate * 100), f"{delinquent_count:,} kontrak terlambat / macet"),
    ("NPL PROXY • >90 HARI", fmt_pct(npl_rate * 100), f"{npl_count:,} kontrak macet >90 hari"),
]
cols = st.columns(4, gap="medium")
for col, (label, value, note) in zip(cols, kpis):
    with col:
        st.markdown(
            f"""
            <div class="kpi-card">
              <div class="kpi-label">{label}</div>
              <div class="kpi-value">{value}</div>
              <div class="kpi-note">{note}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

st.markdown(
    '<p class="small-note">Definisi: delinquency = Telat 1–30 Hari atau Macet >90 Hari; '
    'NPL proxy = Macet >90 Hari. Keduanya dihitung terhadap pengajuan Approved.</p>',
    unsafe_allow_html=True,
)

if filtered.empty:
    st.warning("Tidak ada data yang cocok dengan kombinasi filter. Ubah filter di sidebar.")
    st.stop()

# ---------------------------------------------------------------------
# Tabs
# ---------------------------------------------------------------------
tab_overview, tab_risk, tab_affordability, tab_data = st.tabs([
    "📌 Overview", "🏙️ Product & Branch Risk", "🧮 DTI & DP Analysis", "📄 Data Explorer"
])

with tab_overview:
    st.markdown('<div class="section-title">Tren dan komposisi portofolio</div>', unsafe_allow_html=True)
    left, right = st.columns([1.55, 1])
    with left:
        monthly = filtered.copy()
        monthly["month"] = monthly["application_date"].dt.to_period("M").astype(str)
        trend = monthly.groupby("month").agg(
            applications=("application_id", "nunique"),
            approved=("is_approved", "sum"),
        ).reset_index()
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=trend["month"], y=trend["applications"], mode="lines+markers",
            name="Pengajuan", line=dict(color=BLUE, width=3),
        ))
        fig.add_trace(go.Scatter(
            x=trend["month"], y=trend["approved"], mode="lines+markers",
            name="Approved", line=dict(color=TEAL, width=3),
        ))
        fig.update_layout(title="Tren pengajuan dan persetujuan bulanan",
                          xaxis_title="", yaxis_title="Jumlah pengajuan")
        st.plotly_chart(style_plot(fig, 350), use_container_width=True)
    with right:
        status_counts = filtered["approval_status"].value_counts().rename_axis("status").reset_index(name="jumlah")
        fig = px.pie(
            status_counts, names="status", values="jumlah", hole=.66,
            color="status", color_discrete_map={"Approved": TEAL, "Rejected": RED},
        )
        fig.update_traces(textposition="inside", textinfo="percent+label")
        fig.update_layout(title="Komposisi keputusan kredit", showlegend=False)
        st.plotly_chart(style_plot(fig, 350), use_container_width=True)

    left, right = st.columns(2)
    with left:
        monthly_disb = approved.assign(
            month=approved["application_date"].dt.to_period("M").astype(str)
        ).groupby("month")["loan_amount"].sum().reset_index(name="disbursement")
        fig = px.bar(
            monthly_disb, x="month", y="disbursement",
            title="Total pencairan per bulan",
            labels={"month": "Bulan", "disbursement": "Pencairan (Rp)"},
            color_discrete_sequence=[BLUE],
        )
        fig.update_yaxes(tickprefix="Rp ", tickformat=",.0f")
        st.plotly_chart(style_plot(fig, 330), use_container_width=True)
    with right:
        status_pay = approved["payment_status"].value_counts().rename_axis("payment_status").reset_index(name="jumlah")
        fig = px.bar(
            status_pay, x="payment_status", y="jumlah", color="payment_status",
            title="Status pembayaran kontrak approved",
            labels={"payment_status": "Status pembayaran", "jumlah": "Jumlah kontrak"},
            color_discrete_map={"Lancar": TEAL, "Telat 1-30 Hari": GOLD, "Macet >90 Hari": RED},
        )
        fig.update_layout(showlegend=False)
        st.plotly_chart(style_plot(fig, 330), use_container_width=True)

with tab_risk:
    st.markdown('<div class="section-title">Perbandingan risiko berdasarkan segmen</div>', unsafe_allow_html=True)
    st.markdown('<div class="section-subtitle">Rate dihitung dari jumlah kontrak bermasalah dibagi jumlah kontrak Approved pada segmen terkait.</div>', unsafe_allow_html=True)
    by_product = risk_summary(filtered, "product_type")
    by_city = risk_summary(filtered, "branch_city")
    by_tenor = risk_summary(filtered, "tenor_months")
    c1, c2 = st.columns(2)
    with c1:
        risk_bar(by_product, "product_type", "Delinquency rate by product", BLUE)
    with c2:
        risk_bar(by_city, "branch_city", "Delinquency rate by branch city", TEAL)

    tenor_order = [12, 24, 36, 48]
    if not by_tenor.empty:
        by_tenor["tenor_months"] = pd.Categorical(by_tenor["tenor_months"], categories=tenor_order, ordered=True)
        by_tenor = by_tenor.sort_values("tenor_months")
        by_tenor["tenor_label"] = by_tenor["tenor_months"].astype(str) + " bulan"
        fig = px.bar(
            by_tenor, x="tenor_label", y="delinquency_rate",
            text=by_tenor["delinquency_rate"].map(lambda x: f"{x:.2%}"),
            title="Delinquency rate by tenor",
            labels={"tenor_label": "Tenor pembiayaan", "delinquency_rate": "Delinquency rate"},
            color_discrete_sequence=[GOLD],
            hover_data=["approved_count", "delinquent_count", "npl_count"],
        )
        fig.update_traces(textposition="outside", cliponaxis=False)
        fig.update_yaxes(tickformat=".0%")
        st.plotly_chart(style_plot(fig, 350), use_container_width=True)

    st.markdown("#### Ringkasan risiko per segmen")
    combined = []
    for label, frame, col_name in [
        ("Produk", by_product, "product_type"),
        ("Kota", by_city, "branch_city"),
        ("Tenor", by_tenor, "tenor_months"),
    ]:
        if not frame.empty:
            temp = frame.copy()
            temp["segment_type"] = label
            temp["segment"] = temp[col_name].astype(str)
            combined.append(temp[[
                "segment_type", "segment", "approved_count", "delinquent_count",
                "npl_count", "disbursement", "delinquency_rate", "npl_rate",
            ]])
    if combined:
        summary_table = pd.concat(combined, ignore_index=True)
        summary_table["delinquency_rate"] = summary_table["delinquency_rate"].map(lambda x: f"{x:.2%}")
        summary_table["npl_rate"] = summary_table["npl_rate"].map(lambda x: f"{x:.2%}")
        summary_table["disbursement"] = summary_table["disbursement"].map(fmt_rp)
        st.dataframe(summary_table, use_container_width=True, hide_index=True)

with tab_affordability:
    st.markdown('<div class="section-title">Analisis kemampuan bayar: DTI dan uang muka</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="section-subtitle">DTI menggunakan estimasi cicilan sintetis, bukan angsuran kontraktual aktual. '
        'DP analysis mengecualikan produk Dana Tunai.</div>',
        unsafe_allow_html=True,
    )
    approved_filtered = filtered[filtered["is_approved"]].copy()

    dti_data = approved_filtered.dropna(subset=["dti_band"]).copy()
    dti_summary = dti_data.groupby("dti_band", observed=False).agg(
        approved_count=("application_id", "nunique"),
        delinquent_count=("is_delinquent", "sum"),
        npl_count=("is_npl_90_plus", "sum"),
        average_dti=("dti_ratio", "mean"),
    ).reset_index()
    dti_summary["delinquency_rate"] = (
        dti_summary["delinquent_count"] / dti_summary["approved_count"].replace(0, np.nan)
    )
    dti_order = ["≤20%", ">20–30%", ">30–40%", ">40%"]
    dti_summary["dti_band"] = pd.Categorical(dti_summary["dti_band"], categories=dti_order, ordered=True)
    dti_summary = dti_summary.sort_values("dti_band")
    fig = px.bar(
        dti_summary, x="dti_band", y="delinquency_rate",
        text=dti_summary["delinquency_rate"].map(lambda x: f"{x:.2%}" if pd.notna(x) else "n/a"),
        title="Delinquency rate by DTI band",
        labels={"dti_band": "DTI band", "delinquency_rate": "Delinquency rate"},
        color_discrete_sequence=[BLUE],
        hover_data=["approved_count", "delinquent_count", "npl_count", "average_dti"],
    )
    fig.update_traces(textposition="outside", cliponaxis=False)
    fig.update_yaxes(tickformat=".0%")
    st.plotly_chart(style_plot(fig, 350), use_container_width=True)

    # DP: exclude Dana Tunai and zero/invalid DP records.
    dp_data = approved_filtered[
        ~approved_filtered["product_type"].eq("Dana Tunai")
        & approved_filtered["down_payment_pct"].gt(0)
    ].copy()
    dp_summary = dp_data.groupby(["product_type", "dp_band"], observed=False).agg(
        approved_count=("application_id", "nunique"),
        delinquent_count=("is_delinquent", "sum"),
        npl_count=("is_npl_90_plus", "sum"),
    ).reset_index()
    dp_summary = dp_summary[dp_summary["approved_count"] > 0].copy()
    dp_summary["delinquency_rate"] = dp_summary["delinquent_count"] / dp_summary["approved_count"]
    fig = px.bar(
        dp_summary, x="dp_band", y="delinquency_rate", color="product_type",
        barmode="group", text=dp_summary["delinquency_rate"].map(lambda x: f"{x:.1%}"),
        title="Delinquency rate by DP band and product",
        labels={"dp_band": "Down payment band", "delinquency_rate": "Delinquency rate",
                "product_type": "Produk"},
        color_discrete_sequence=[BLUE, TEAL],
        hover_data=["approved_count", "delinquent_count", "npl_count"],
    )
    fig.update_traces(textposition="outside", cliponaxis=False)
    fig.update_yaxes(tickformat=".0%")
    st.plotly_chart(style_plot(fig, 390), use_container_width=True)

    # DTI x DP heatmap for non-cash approved contracts.
    heat_data = approved_filtered[
        ~approved_filtered["product_type"].eq("Dana Tunai")
        & approved_filtered["down_payment_pct"].gt(0)
    ].dropna(subset=["dti_band", "dp_band"]).copy()
    heat_summary = heat_data.groupby(["dti_band", "dp_band"], observed=False).agg(
        approved_count=("application_id", "nunique"),
        delinquent_count=("is_delinquent", "sum"),
    ).reset_index()
    heat_summary["delinquency_rate"] = (
        heat_summary["delinquent_count"] / heat_summary["approved_count"].replace(0, np.nan)
    )
    dti_order = ["≤20%", ">20–30%", ">30–40%", ">40%"]
    dp_order = ["≤15%", ">15–20%", ">20–25%", ">25–30%", ">30%"]
    pivot = heat_summary.pivot(index="dti_band", columns="dp_band", values="delinquency_rate")
    pivot = pivot.reindex(index=dti_order, columns=dp_order)
    counts = heat_summary.pivot(index="dti_band", columns="dp_band", values="approved_count").reindex(index=dti_order, columns=dp_order)
    if not pivot.empty:
        text_matrix = []
        for ridx in pivot.index:
            row = []
            for cidx in pivot.columns:
                rate = pivot.loc[ridx, cidx]
                n = counts.loc[ridx, cidx] if ridx in counts.index and cidx in counts.columns else np.nan
                row.append(f"{rate:.1%}<br>n={int(n)}" if pd.notna(rate) and pd.notna(n) else "—")
            text_matrix.append(row)
        fig = go.Figure(data=go.Heatmap(
            z=pivot.values, x=pivot.columns.tolist(), y=pivot.index.tolist(),
            text=text_matrix, texttemplate="%{text}",
            colorscale="YlOrRd", zmin=0,
            colorbar=dict(title="Delinquency"),
            hovertemplate="DTI: %{y}<br>DP: %{x}<br>Rate: %{z:.2%}<extra></extra>",
        ))
        fig.update_layout(title="Risk matrix: DTI band × DP band",
                          xaxis_title="DP band", yaxis_title="DTI band")
        st.plotly_chart(style_plot(fig, 390), use_container_width=True)
    else:
        st.info("Belum ada cukup data non-tunai untuk membentuk matriks DTI × DP.")

    st.info(
        "Interpretasi: DTI adalah proxy dengan asumsi bunga flat 1,2% per bulan karena dataset tidak memiliki "
        "kolom angsuran aktual. Gunakan hasil ini sebagai latihan analitik, bukan kebijakan underwriting nyata. "
        "DP tidak digunakan untuk produk Dana Tunai."
    )

with tab_data:
    st.markdown('<div class="section-title">Data explorer dan validasi</div>', unsafe_allow_html=True)
    approved_view = int(filtered["is_approved"].sum())
    validation = pd.DataFrame({
        "Pemeriksaan": [
            "Jumlah baris pada filter aktif",
            "Unique application_id",
            "Duplikat seluruh baris",
            "Missing monthly_income",
            "Missing down_payment_pct",
            "Approved",
            "Rejected",
        ],
        "Hasil": [
            f"{len(filtered):,}",
            f"{filtered['application_id'].nunique():,}",
            f"{filtered.duplicated().sum():,}",
            f"{filtered['monthly_income'].isna().sum():,}",
            f"{filtered['down_payment_pct'].isna().sum():,}",
            f"{approved_view:,}",
            f"{int(filtered['is_rejected'].sum()):,}",
        ],
    })
    st.dataframe(validation, use_container_width=True, hide_index=True)

    st.markdown("#### Detail transaksi")
    show_cols = REQUIRED_COLUMNS + ["disbursed_amount", "dti_ratio", "dti_band", "dp_band", "is_delinquent", "is_npl_90_plus"]
    st.dataframe(
        filtered[show_cols].sort_values("application_date", ascending=False),
        use_container_width=True, hide_index=True, height=420,
    )
    csv_bytes = filtered[REQUIRED_COLUMNS].to_csv(index=False).encode("utf-8-sig")
    st.download_button(
        "⬇️ Download data sesuai filter (CSV)",
        data=csv_bytes,
        file_name="multifinance_filtered_data.csv",
        mime="text/csv",
    )

# ---------------------------------------------------------------------
# Key business insights
# ---------------------------------------------------------------------
st.markdown("---")
st.markdown('<div class="section-title">Key business signals</div>', unsafe_allow_html=True)
prod_ins = risk_summary(filtered, "product_type")
city_ins = risk_summary(filtered, "branch_city")
tenor_ins = risk_summary(filtered, "tenor_months")
dti_ins = (
    approved.groupby("dti_band", observed=False)
    .agg(approved_count=("application_id", "nunique"),
         delinquency_rate=("is_delinquent", "mean"))
    .reset_index()
)
ins_cols = st.columns(2)
with ins_cols[0]:
    if not prod_ins.empty:
        top = prod_ins.sort_values("delinquency_rate", ascending=False).iloc[0]
        st.markdown(
            f'<div class="insight"><b>Segmen produk dengan delinquency tertinggi</b>'
            f'<p>{top["product_type"]}: <b>{top["delinquency_rate"]:.2%}</b> '
            f'dari {int(top["approved_count"]):,} kontrak approved pada filter aktif.</p></div>',
            unsafe_allow_html=True,
        )
    if not city_ins.empty:
        top = city_ins.sort_values("delinquency_rate", ascending=False).iloc[0]
        st.markdown(
            f'<div class="insight"><b>Cabang dengan delinquency tertinggi</b>'
            f'<p>{top["branch_city"]}: <b>{top["delinquency_rate"]:.2%}</b> '
            f'dari {int(top["approved_count"]):,} kontrak approved pada filter aktif.</p></div>',
            unsafe_allow_html=True,
        )
with ins_cols[1]:
    if not tenor_ins.empty:
        top = tenor_ins.sort_values("delinquency_rate", ascending=False).iloc[0]
        st.markdown(
            f'<div class="insight"><b>Tenor dengan delinquency tertinggi</b>'
            f'<p>{int(top["tenor_months"])} bulan: <b>{top["delinquency_rate"]:.2%}</b> '
            f'dari {int(top["approved_count"]):,} kontrak approved pada filter aktif.</p></div>',
            unsafe_allow_html=True,
        )
    high_dti = approved[approved["dti_ratio"].gt(.30)]
    if len(high_dti):
        high_rate = high_dti["is_delinquent"].mean()
        st.markdown(
            f'<div class="insight"><b>Kelompok DTI di atas 30%</b>'
            f'<p>{fmt_pct(high_rate * 100)} delinquency pada {len(high_dti):,} kontrak. '
            f'Periksa ukuran sampel sebelum menjadikan ini dasar perubahan kebijakan.</p></div>',
            unsafe_allow_html=True,
        )

st.markdown("---")
st.markdown(
    """
    <div class="small-note">
      <b>Catatan penggunaan:</b> Seluruh data pada proyek ini merupakan data sintetis untuk tujuan portofolio.
      Nilai disbursement adalah total loan_amount untuk status Approved. Delinquency mencakup
      Telat 1–30 Hari dan Macet >90 Hari. NPL Proxy adalah Macet >90 Hari, bukan rasio NPL regulator.
      Estimasi DTI memakai asumsi flat 1,2% per bulan karena data angsuran kontraktual tidak tersedia.
      Hasil tidak merepresentasikan kinerja perusahaan pembiayaan nyata dan tidak boleh digunakan untuk
      keputusan kredit aktual.
    </div>
    """,
    unsafe_allow_html=True,
)
