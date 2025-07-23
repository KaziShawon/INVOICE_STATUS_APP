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
        load_dotenv(os.path.join(str(root), ".env"))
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
        inv_comma = st.text_input(
            "Enter Invoice Numbers (comma separated):",
            placeholder="Ex. 1234, 5678, 9012",
            value=st.session_state.get("multi_invoices", "")
        )
        po_comma = st.text_input(
            "Enter PO Number (comma separated):",
            placeholder="Ex. 9876, 6789, 8769, 6978",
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
            if len(inv.strip().split(",")) > 1:
                st.warning("Use Multi Invoice Status Search Mode to have comma separated invoices status")
                return
            if len(po.strip().split(",")) > 1:
                st.warning("Use Multi Invoice Status Search Mode to have comma separated invoices status")
                return
            
            df, status = handler.get_invoice_status(inv.strip(), supplier.strip(), po.strip())
        else:
            if not inv_comma.strip() and not po_comma.strip():
                st.warning("Kindly fill in at least one field between invoice and po number")
                return
            
            if inv_comma.strip():
                inv_list = [i.strip() for i in inv_comma.split(",") if i.strip()]
            else:
                inv_list = None
            
            if po_comma.strip():
                po_list = [p.strip() for p in po_comma.split(",") if p.strip()]
            else:
                po_list = None

            df, status = handler.get_invoice_status(inv_list, supplier.strip(), po_list)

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