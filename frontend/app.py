from datetime import date
import os

import pandas as pd
import requests
import streamlit as st

BACKEND_URL = os.getenv("BACKEND_URL", "http://backend:8000").rstrip("/")

st.set_page_config(page_title="Finance MLOps Tracker", layout="wide")
st.title("Finance MLOps Tracker")


def fetch_json(path: str, params: dict | None = None):
    """Fetch JSON data from the FastAPI backend."""
    resp = requests.get(f"{BACKEND_URL}{path}", params=params, timeout=5)
    resp.raise_for_status()
    return resp.json()


# Load categories for filters and the creation form
try:
    categories = fetch_json("/categories")
except requests.RequestException as exc:
    st.error(f"Could not connect to backend at {BACKEND_URL}: {exc}")
    st.stop()

category_options = {c["name"]: c["id"] for c in categories}
AUTO_DETECT_LABEL = "Auto-detect (ML)"

# Sidebar: Add New Transaction form
with st.sidebar:
    st.header("Add Transaction")
    with st.form("add_transaction_form", clear_on_submit=True):
        description = st.text_input("Description", placeholder="e.g. Trader Joe's groceries")
        amount = st.number_input("Amount ($)", min_value=0.01, value=25.00, step=0.50, format="%.2f")
        selected_cat_name = st.selectbox(
            "Category",
            options=[AUTO_DETECT_LABEL] + list(category_options.keys()),
        )
        tx_date = st.date_input("Date", value=date.today())
        is_ml_predicted = st.checkbox("ML Predicted Category", value=False)
        submitted = st.form_submit_button("Add Transaction")

        if submitted:
            if not description.strip():
                st.warning("Please enter a description.")
            else:
                payload: dict = {
                    "user_id": 1,
                    "amount": float(amount),
                    "description": description.strip(),
                    "transaction_date": tx_date.isoformat(),
                    "is_ml_predicted": is_ml_predicted,
                }
                if selected_cat_name != AUTO_DETECT_LABEL:
                    payload["category_id"] = category_options[selected_cat_name]
                else:
                    payload["is_ml_predicted"] = True

                try:
                    resp = requests.post(f"{BACKEND_URL}/transactions", json=payload, timeout=5)
                    resp.raise_for_status()
                    st.success("Transaction added!")
                    st.rerun()
                except requests.RequestException as exc:
                    st.error(f"Failed to add transaction: {exc}")

# Main Dashboard: Category Spending Bar Chart
st.subheader("Category Spending Summary")
try:
    summary_data = fetch_json("/analytics/summary")
    summary_df = pd.DataFrame(summary_data)
    if not summary_df.empty:
        chart_df = summary_df.set_index("category_name")[["total_amount"]]
        st.bar_chart(chart_df)
        st.dataframe(
            summary_df[["category_name", "category_type", "transaction_count", "total_amount"]],
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No summary data available yet.")
except requests.RequestException as exc:
    st.error(f"Failed to load analytics summary: {exc}")

# Main Dashboard: Recent Transactions
st.subheader("Recent Transactions")
col1, col2 = st.columns([2, 1])
with col1:
    filter_cat = st.selectbox("Filter by Category", options=["All"] + list(category_options.keys()))
with col2:
    limit = st.slider("Rows to show", min_value=10, max_value=200, value=25, step=5)

query_params: dict = {"limit": limit}
if filter_cat != "All":
    query_params["category_id"] = category_options[filter_cat]

try:
    tx_data = fetch_json("/transactions", params=query_params)
    if tx_data:
        tx_df = pd.DataFrame(tx_data)
        display_cols = [
            "id",
            "transaction_date",
            "category_name",
            "description",
            "amount",
            "is_ml_predicted",
        ]
        st.dataframe(tx_df[display_cols], use_container_width=True, hide_index=True)
    else:
        st.info("No transactions found for the selected filter.")
except requests.RequestException as exc:
    st.error(f"Failed to load transactions: {exc}")
