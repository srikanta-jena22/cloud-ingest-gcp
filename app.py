import os
import time
import numpy as np
import pandas as pd
import streamlit as st
from google.cloud import bigquery, storage
from google.oauth2 import service_account

# --- GCP CONFIGURATION ---
KEY_PATH = "cloud-ingest-gcp-key.json"
PROJECT_ID = "cloud-ingest-gcp"
BUCKET_NAME = "cloud-ingest-bucket"
DATASET_ID = "cloud_ingest_data"
TABLE_NAME = "uploaded_data"
TABLE_ID = f"{PROJECT_ID}.{DATASET_ID}.{TABLE_NAME}"

st.set_page_config(
    page_title="CloudIngest | Enterprise ETL & Analytics Workbench",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# --- PRODUCTION WORKSTATION CSS ---
st.markdown(
    """
    <style>
        .stAppDeployButton {
            display: none;
        }
        .block-container {
            padding-top: 1.4rem;
            padding-bottom: 2rem;
            max-width: 1400px;
        }
        .top-bar {
            background: linear-gradient(120deg, #0b1120 0%, #1e3a8a 60%, #0284c7 100%);
            padding: 1.5rem 2rem;
            border-radius: 14px;
            color: #ffffff;
            margin-bottom: 1.25rem;
            display: flex;
            justify-content: space-between;
            align-items: center;
            box-shadow: 0 8px 24px rgba(15, 23, 42, 0.16);
        }
        .top-bar-title {
            font-size: 1.75rem;
            font-weight: 800;
            letter-spacing: -0.4px;
            margin: 0;
        }
        .top-bar-sub {
            font-size: 0.92rem;
            color: #cbd5e1;
            margin: 0.25rem 0 0 0;
        }
        .status-pill {
            background: rgba(16, 185, 129, 0.18);
            border: 1px solid rgba(52, 211, 153, 0.5);
            color: #6ee7b7;
            padding: 6px 14px;
            border-radius: 999px;
            font-size: 0.8rem;
            font-weight: 600;
            white-space: nowrap;
        }
        div[data-testid="stMetric"] {
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-top: 3px solid #2563eb;
            padding: 14px 18px;
            border-radius: 10px;
            box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04);
        }
        button[data-baseweb="tab"] {
            font-weight: 600;
            font-size: 0.92rem;
            padding: 10px 18px;
        }
        .stButton > button[kind="primary"] {
            background: linear-gradient(90deg, #1d4ed8, #0284c7);
            border: none;
            border-radius: 8px;
            font-weight: 600;
            color: white;
        }
        .stButton > button[kind="primary"]:hover {
            background: linear-gradient(90deg, #1e40af, #0369a1);
        }
        .section-label {
            font-size: 0.78rem;
            font-weight: 700;
            letter-spacing: 0.08em;
            text-transform: uppercase;
            color: #2563eb;
            margin-bottom: 0.2rem;
            div[data-testid="stMetric"] {
            background: #1e293b;
            border: 1px solid #334155;
            border-top: 3px solid #3b82f6;
            padding: 14px 18px;
            border-radius: 10px;
            color: #f8fafc;
            }
            div[data-testid="stMetric"] label,
            div[data-testid="stMetric"] [data-testid="stMetricValue"] {
                color: #f8fafc !important;
            }
        }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_resource
def get_gcp_clients():
    if os.path.exists(KEY_PATH):
        creds = service_account.Credentials.from_service_account_file(KEY_PATH)
    else:
        creds = service_account.Credentials.from_service_account_info(
            st.secrets["gcp_service_account"]
        )

    storage_client = storage.Client(credentials=creds, project=PROJECT_ID)
    bq_client = bigquery.Client(credentials=creds, project=PROJECT_ID)
    return storage_client, bq_client


def generate_sample_market_data():
    """Generates a realistic 120-row multi-ticker stock dataset for instant demo."""
    np.random.seed(42)
    dates = pd.date_range(end=pd.Timestamp.today().normalize(), periods=30, freq="B")
    tickers = [("RELIANCE.NS", 2900), ("TCS.NS", 3950), ("INFY.NS", 1580), ("HDFCBANK.NS", 1680)]
    rows = []
    for ticker, base in tickers:
        price = base
        for d in dates:
            open_p = round(price * (1 + np.random.normal(0, 0.008)), 2)
            close_p = round(open_p * (1 + np.random.normal(0.0005, 0.014)), 2)
            high_p = round(max(open_p, close_p) * (1 + abs(np.random.normal(0, 0.006))), 2)
            low_p = round(min(open_p, close_p) * (1 - abs(np.random.normal(0, 0.006))), 2)
            vol = int(np.random.uniform(800_000, 4_500_000))
            rows.append({
                "Date": d.strftime("%Y-%m-%d"),
                "Ticker": ticker,
                "Open": open_p,
                "High": high_p,
                "Low": low_p,
                "Close": close_p,
                "Volume": vol,
            })
            price = close_p
    df_demo = pd.DataFrame(rows)
    df_demo.loc[4, "Close"] = np.nan
    df_demo.loc[19, "Volume"] = np.nan
    df_demo = pd.concat([df_demo, df_demo.iloc[[2, 11]]], ignore_index=True)
    return df_demo


# --- SESSION STATE ---
if "query_history" not in st.session_state:
    st.session_state.query_history = []
if "use_demo" not in st.session_state:
    st.session_state.use_demo = False

# --- CONNECT TO GCP ---
try:
    storage_client, bq_client = get_gcp_clients()
    gcp_status = f"● GCP Connected • {PROJECT_ID}"
except Exception as e:
    storage_client, bq_client = None, None
    gcp_status = "● GCP Disconnected"
    st.error(f"Could not authenticate with GCP: {e}")

# --- TOP HEADER BAR ---
st.markdown(
    f"""
    <div class="top-bar">
        <div>
            <p class="top-bar-title">⚡ CloudIngest Studio</p>
            <p class="top-bar-sub">Enterprise ETL Pipeline • Data Quality Profiling • BigQuery SQL Workbench</p>
        </div>
        <div class="status-pill">{gcp_status}</div>
    </div>
    """,
    unsafe_allow_html=True,
)

# --- COMPACT INGESTION BAR ---
col_up, col_demo = st.columns([4, 1], vertical_alignment="bottom")
with col_up:
    uploaded_file = st.file_uploader(
        "Upload CSV Dataset (Financial, Sales, Operations, or Market Data)",
        type="csv",
    )
with col_demo:
    if st.button("📈 Load Sample Market Data", use_container_width=True):
        st.session_state.use_demo = True

# Decide active dataset
if uploaded_file is not None:
    st.session_state.use_demo = False
    raw_df = pd.read_csv(uploaded_file)
    source_name = uploaded_file.name
elif st.session_state.use_demo:
    raw_df = generate_sample_market_data()
    source_name = "sample_market_ohlcv.csv"
else:
    raw_df = None
    source_name = None

# --- EMPTY STATE ---
if raw_df is None:
    st.write("")
    c1, c2, c3, c4 = st.columns(4)
    c1.info("**1. Data Profiling**\n\nInspect nulls, duplicates, memory usage, and column schemas automatically.")
    c2.info("**2. Cleaning Engine**\n\nDeduplicate, choose imputation strategies (median/mean/zero/drop), and sanitize headers.")
    c3.info("**3. Visual Analytics**\n\nExplore distributions, trends, area charts, and scatter comparisons natively.")
    c4.info("**4. GCP & BigQuery**\n\nStage cleaned CSVs in Cloud Storage, load BigQuery tables, and run live SQL queries.")
    st.stop()

# --- EXECUTIVE KPI STRIP ---
total_cells = raw_df.shape[0] * raw_df.shape[1]
missing_count = int(raw_df.isna().sum().sum())
dup_count = int(raw_df.duplicated().sum())
completeness = round(((total_cells - missing_count) / total_cells) * 100, 1) if total_cells else 100.0
mem_kb = round(raw_df.memory_usage(deep=True).sum() / 1024, 1)

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Total Rows", f"{raw_df.shape[0]:,}")
k2.metric("Columns", f"{raw_df.shape[1]:,}")
k3.metric("Data Completeness", f"{completeness}%")
k4.metric("Missing / Duplicates", f"{missing_count} / {dup_count}")
k5.metric("Memory Footprint", f"{mem_kb} KB")

st.write("")

# --- MAIN WORKBENCH TABS ---
tab_clean, tab_profile, tab_viz, tab_load, tab_sql = st.tabs([
    "🧹 Transform & Clean",
    "📋 Schema & Quality",
    "📊 Analytics Studio",
    "☁️ Load to GCP",
    "🔍 BigQuery SQL Workbench",
])

# ==========================================
# TAB 1: TRANSFORM & CLEAN
# ==========================================
with tab_clean:
    st.markdown('<div class="section-label">ETL Transform Layer</div>', unsafe_allow_html=True)
    col_opts1, col_opts2 = st.columns([2, 1])

    with col_opts1:
        selected_cols = st.multiselect(
            "Select columns to keep in the pipeline",
            options=raw_df.columns.tolist(),
            default=raw_df.columns.tolist(),
        )

    with col_opts2:
        num_strategy = st.selectbox(
            "Numeric missing-value strategy",
            ["Fill with Median", "Fill with Mean", "Fill with 0", "Drop rows with nulls"],
        )

    col_chk1, col_chk2, col_chk3 = st.columns(3)
    drop_dups = col_chk1.checkbox("Drop duplicate rows", value=True)
    sanitize_cols = col_chk2.checkbox("Sanitize headers for BigQuery", value=True)
    fill_text = col_chk3.checkbox("Fill blank text with 'Unknown'", value=True)

    if not selected_cols:
        st.warning("Select at least one column to continue.")
        st.stop()

    working_df = raw_df[selected_cols].copy()

    if drop_dups:
        working_df = working_df.drop_duplicates()

    if num_strategy == "Drop rows with nulls":
        working_df = working_df.dropna()
    else:
        for col in working_df.columns:
            if pd.api.types.is_numeric_dtype(working_df[col]):
                if num_strategy == "Fill with Median":
                    val = working_df[col].median()
                elif num_strategy == "Fill with Mean":
                    val = working_df[col].mean()
                else:
                    val = 0
                working_df[col] = working_df[col].fillna(val if pd.notna(val) else 0)
            elif fill_text:
                working_df[col] = working_df[col].fillna("Unknown").astype(str)

    if sanitize_cols:
        working_df.columns = [
            col.strip().replace(" ", "_").replace("-", "_").replace(".", "_")
            for col in working_df.columns
        ]

    removed_rows = raw_df.shape[0] - working_df.shape[0]
    st.success(
        f"Cleaned dataset ready: **{len(working_df):,} rows × {len(working_df.columns)} columns** "
        f"({removed_rows:,} rows removed, **{int(working_df.isna().sum().sum())} remaining nulls**)."
    )

    st.dataframe(working_df, use_container_width=True, height=340)

    st.download_button(
        label="⬇️ Download Cleaned CSV",
        data=working_df.to_csv(index=False).encode("utf-8"),
        file_name=f"cleaned_{source_name}",
        mime="text/csv",
    )

# ==========================================
# TAB 2: SCHEMA & QUALITY
# ==========================================
with tab_profile:
    st.markdown('<div class="section-label">Column Diagnostics</div>', unsafe_allow_html=True)
    profile_rows = []
    for col in raw_df.columns:
        nulls = int(raw_df[col].isna().sum())
        profile_rows.append({
            "Column": col,
            "Data Type": str(raw_df[col].dtype),
            "Non-Null": int(raw_df[col].notna().sum()),
            "Missing": nulls,
            "Missing %": round((nulls / len(raw_df)) * 100, 2) if len(raw_df) else 0,
            "Unique Values": int(raw_df[col].nunique()),
        })
    st.dataframe(pd.DataFrame(profile_rows), use_container_width=True)

    num_df = working_df.select_dtypes(include="number")
    if not num_df.empty:
        st.markdown('<div class="section-label" style="margin-top:1rem;">Summary Statistics</div>', unsafe_allow_html=True)
        st.dataframe(num_df.describe().T.round(2), use_container_width=True)

# ==========================================
# TAB 3: ANALYTICS STUDIO (NATIVE STREAMLIT CHARTS)
# ==========================================
with tab_viz:
    st.markdown('<div class="section-label">Interactive Analytics</div>', unsafe_allow_html=True)
    num_cols = working_df.select_dtypes(include="number").columns.tolist()
    cat_cols = working_df.select_dtypes(exclude="number").columns.tolist()

    # Smart Market Trend View if OHLC/Ticker columns exist
    cols_lower = {c.lower(): c for c in working_df.columns}
    if "close" in cols_lower and "date" in cols_lower:
        st.markdown("#### 📈 Market Price & Volume Trend")
        plot_df = working_df.copy()
        ticker_col = cols_lower.get("ticker") or cols_lower.get("symbol")
        if ticker_col:
            selected_ticker = st.selectbox("Select Ticker / Symbol", sorted(plot_df[ticker_col].unique()))
            plot_df = plot_df[plot_df[ticker_col] == selected_ticker]
        plot_df = plot_df.sort_values(cols_lower["date"]).set_index(cols_lower["date"])

        c_price, c_vol = st.columns([2, 1])
        with c_price:
            st.caption("Closing Price Trend")
            st.line_chart(plot_df[cols_lower["close"]], color="#2563eb", height=320)
        with c_vol:
            if "volume" in cols_lower:
                st.caption("Trading Volume")
                st.bar_chart(plot_df[cols_lower["volume"]], color="#0ea5e9", height=320)
        st.divider()

    # General Purpose Native Charts
    chart_type = st.radio(
        "Chart Type",
        ["Distribution (Bar)", "Trend (Line)", "Area Chart", "Scatter Comparison"],
        horizontal=True,
    )

    if chart_type == "Distribution (Bar)" and num_cols:
        c1, c2 = st.columns([2, 1])
        with c1:
            col_pick = st.selectbox("Numeric column", num_cols)
            st.bar_chart(
                working_df[col_pick].value_counts().sort_index().head(25),
                color="#2563eb",
                height=340,
            )
        with c2:
            if cat_cols:
                cat_pick = st.selectbox("Category breakdown", cat_cols)
                st.bar_chart(
                    working_df[cat_pick].value_counts().head(12),
                    color="#06b6d4",
                    height=340,
                )

    elif chart_type == "Trend (Line)" and num_cols:
        y_col = st.selectbox("Metric (Y-axis)", num_cols)
        st.line_chart(working_df[y_col].reset_index(drop=True), color="#2563eb", height=350)

    elif chart_type == "Area Chart" and num_cols:
        y_col = st.selectbox("Metric (Y-axis)", num_cols)
        st.area_chart(working_df[y_col].reset_index(drop=True), color="#0284c7", height=350)

    elif chart_type == "Scatter Comparison" and len(num_cols) >= 2:
        c1, c2, c3 = st.columns(3)
        x_col = c1.selectbox("X-axis", num_cols, index=0)
        y_col = c2.selectbox("Y-axis", num_cols, index=1)
        hue_col = c3.selectbox("Color by", ["None"] + cat_cols)
        st.scatter_chart(
            working_df,
            x=x_col,
            y=y_col,
            color=None if hue_col == "None" else hue_col,
            height=360,
        )
    else:
        st.info("Not enough numeric columns selected for this chart type.")

# ==========================================
# TAB 4: LOAD TO GCP
# ==========================================
with tab_load:
    st.markdown('<div class="section-label">Google Cloud Pipeline Deployment</div>', unsafe_allow_html=True)
    c1, c2 = st.columns(2)
    with c1:
        st.write(f"**Cloud Storage Target:** `gs://{BUCKET_NAME}/cleaned_{source_name}`")
        st.write(f"**BigQuery Target Table:** `{TABLE_ID}`")
    with c2:
        write_mode = st.selectbox(
            "BigQuery Write Mode",
            ["Overwrite table (WRITE_TRUNCATE)", "Append rows (WRITE_APPEND)"],
        )

    if st.button("🚀 Execute Cloud Load (GCS + BigQuery)", type="primary"):
        if storage_client is None or bq_client is None:
            st.error("GCP clients are not connected. Check `cloud-ingest-gcp-key.json` or Streamlit Secrets.")
        else:
            with st.spinner("Staging file in Cloud Storage and loading into BigQuery..."):
                t0 = time.time()
                try:
                    bucket = storage_client.bucket(BUCKET_NAME)
                    blob = bucket.blob(f"cleaned_{source_name}")
                    blob.upload_from_string(
                        working_df.to_csv(index=False), content_type="text/csv"
                    )

                    disposition = (
                        bigquery.WriteDisposition.WRITE_TRUNCATE
                        if "TRUNCATE" in write_mode
                        else bigquery.WriteDisposition.WRITE_APPEND
                    )
                    job_config = bigquery.LoadJobConfig(
                        write_disposition=disposition,
                        autodetect=True,
                    )
                    job = bq_client.load_table_from_dataframe(
                        working_df, TABLE_ID, job_config=job_config
                    )
                    job.result()
                    elapsed = round(time.time() - t0, 2)

                    st.success(
                        f"Pipeline completed in **{elapsed}s** — Staged `cleaned_{source_name}` in GCS "
                        f"and loaded **{len(working_df):,} rows** into `{TABLE_ID}`."
                    )
                except Exception as e:
                    st.error(f"GCP Upload Error: {e}")

# ==========================================
# TAB 5: BIGQUERY SQL WORKBENCH
# ==========================================
with tab_sql:
    st.markdown('<div class="section-label">BigQuery SQL Workbench</div>', unsafe_allow_html=True)

    templates = {
        "Preview first 25 rows": f"SELECT * FROM `{TABLE_ID}` LIMIT 25;",
        "Row count check": f"SELECT COUNT(*) AS total_rows FROM `{TABLE_ID}`;",
        "Inspect table schema": (
            f"SELECT column_name, data_type\n"
            f"FROM `{PROJECT_ID}.{DATASET_ID}.INFORMATION_SCHEMA.COLUMNS`\n"
            f"WHERE table_name = '{TABLE_NAME}';"
        ),
    }

    chosen_template = st.selectbox("Quick SQL Templates", list(templates.keys()))
    query = st.text_area("SQL Editor", value=templates[chosen_template], height=130)

    if st.button("▶️ Execute Query", type="primary"):
        if bq_client is None:
            st.error("BigQuery client not connected.")
        else:
            with st.spinner("Running query on BigQuery..."):
                t0 = time.time()
                try:
                    result_df = bq_client.query(query).to_dataframe()
                    elapsed = round(time.time() - t0, 2)
                    st.session_state.query_history.insert(0, {
                        "Time": pd.Timestamp.now().strftime("%H:%M:%S"),
                        "Rows": len(result_df),
                        "Latency (s)": elapsed,
                        "Query": query.replace("\n", " ")[:100],
                    })
                    st.success(f"Returned **{len(result_df):,} rows** in **{elapsed}s**.")
                    st.dataframe(result_df, use_container_width=True, height=300)
                    st.download_button(
                        "⬇️ Export Query Results (CSV)",
                        data=result_df.to_csv(index=False).encode("utf-8"),
                        file_name="bigquery_results.csv",
                        mime="text/csv",
                    )
                except Exception as e:
                    st.error(f"SQL Error: {e}")

    if st.session_state.query_history:
        with st.expander("🕒 Query Run History"):
            st.dataframe(pd.DataFrame(st.session_state.query_history), use_container_width=True)