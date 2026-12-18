# CloudIngest Studio: Automated CSV-to-BigQuery ETL & Analytics Workbench

A production-style cloud data engineering and analytics web app built with **Python, Pandas, Streamlit, and Google Cloud Platform (Cloud Storage & BigQuery)**.

## Key Features
- **Automated Data Profiling:** Inspect row/column counts, data completeness, missing values, duplicates, and memory footprint.
- **Configurable Cleaning Engine:** Choose imputation strategies (median, mean, zero, or drop nulls), deduplicate rows, sanitize headers for BigQuery compatibility, and download cleaned CSVs.
- **Interactive Analytics Studio:** Native visualizations including line trends, bar distributions, area charts, scatter comparisons, and automatic market OHLCV price/volume views.
- **GCP Integration:** Stage cleaned CSVs in **Google Cloud Storage** and load directly into **BigQuery** (`WRITE_TRUNCATE` or `WRITE_APPEND`).
- **Live BigQuery SQL Workbench:** Built-in SQL templates, latency tracking, query run history, and CSV export of results.

## Local Setup
```bash
conda create -n cloudingest python=3.11 -y
conda activate cloudingest
pip install -r requirements.txt
streamlit run app.py