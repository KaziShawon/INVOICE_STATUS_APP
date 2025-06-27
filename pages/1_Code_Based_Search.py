import git
import os
import sys
from datetime import datetime, timedelta

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from pathlib import Path
# 1) Find project root (two levels up if running from app_pages/)
root = Path(__file__).resolve().parent.parent
# 2) Ensure it’s first on sys.path
sys.path.insert(0, str(root))

from database.mod_SF_connection import SF_Connection
from database.QueryBuilder import QueryBuilder
from handlers.InvoiceHandler import InvoiceHandler


@st.cache_resource(ttl=timedelta(minutes=15))
def get_snowflake_connection():
    if sys.platform in ("win32", "darwin"):
        load_dotenv(".env")
        creds = st.secrets
        sf_conn = SF_Connection(
            database=creds["db"],
            schema=creds["db_schema"],
            warehouse=creds["db_warehouse"],
            role=creds["db_role"]
        )
    else:
        sf_conn = SF_Connection(
            database=os.getenv("db"),
            schema=os.getenv("db_schema"),
            warehouse=os.getenv("db_warehouse"),
            role=os.getenv("db_role")
        )
    return sf_conn

def main():
    st.title("Code-Based Invoice Search")

    if "invoice_search_type" not in st.session_state:
        st.session_state.invoice_search_type = "Single Invoice Status"
    st.session_state.invoice_search_type = st.radio(
        "Search Mode",
        ["Single Invoice Status", "Multi Invoice Status"]
    )

    if st.session_state.invoice_search_type == "Single Invoice Status":
        inv = st.text_input(
            "Enter Invoice Number:",
            placeholder="Ex. 1234",
            value=st.session_state.get("invoice_number", "")
        )
        po = st.text_input(
            "Enter PO Number:",
            placeholder="Ex. 9876",
            value=st.session_state.get("po_number", "")
        )
        supplier = st.text_input(
            "Enter Supplier Code:",
            placeholder="Ex. 5678",
            value=st.session_state.get("supplier_code", "")
        )
    else:
        comma = st.text_input(
            "Enter Invoice Numbers (comma separated):",
            placeholder="Ex. 1234, 5678, 9012",
            value=st.session_state.get("multi_invoices", "")
        )
        po = st.text_input(
            "Enter PO Number (Optional):",
            placeholder="Ex. 9876",
            value=st.session_state.get("po_number", "")
        )
        supplier = st.text_input(
            "Enter Supplier Code (Optional):",
            placeholder="Ex. 5678",
            value=st.session_state.get("supplier_code", "")
        )

    if st.button("Check Invoice Status"):
        sf_conn = get_snowflake_connection()
        qb = QueryBuilder()
        handler = InvoiceHandler(sf_conn, qb)

        if st.session_state.invoice_search_type == "Single Invoice Status":
            if not (inv or po or supplier):
                st.warning("Please fill in at least one field.")
                return
            df, status = handler.get_invoice_status(inv.strip(), supplier.strip(), po.strip())
        else:
            if not comma.strip():
                st.warning("Enter at least one invoice #.")
                return
            inv_list = [i.strip() for i in comma.split(",") if i.strip()]
            df, status = handler.get_invoice_status(inv_list, supplier.strip(), po.strip())

        st.session_state.result_df = df
        if isinstance(status, str):
            st.write(status)
        if df is not None and not df.empty:
            st.dataframe(df)

        # Company filter
        if df is not None and not df.empty:
            st.subheader("Filter by Gildan's Company")
            if st.checkbox("Enable Filter"):
                opts = df["Gildan's Company Name"].unique().tolist()
                sel = st.multiselect("Choose company", opts)
                if sel:
                    st.dataframe(df[df["Gildan's Company Name"].isin(sel)])

    if st.button("Refresh App"):
        for key in list(st.session_state.keys()):
            del st.session_state[key]
        st.rerun()

if __name__ == "__main__":
    main()