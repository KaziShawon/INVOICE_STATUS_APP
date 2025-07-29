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

    if "filter_code_search" not in st.session_state:
        st.session_state.filter_code_search = False

    inv_comma = st.text_input(
        "Enter Invoice Numbers (single or comma separated):",
        placeholder="Ex. 1234 OR 5678, 9012, 9867",
        value=st.session_state.get("multi_invoices", "")
    )
    po_comma = st.text_input(
        "Enter PO Number (single or comma separated):",
        placeholder="Ex. 1320 OR 6789, 8769, 6978",
        value=st.session_state.get("po_number", "")
    )
    supplier = st.text_input(
        "Enter Supplier Code (single or comma separated):",
        placeholder="Ex. 5678 OR 8597, 3479",
        value=st.session_state.get("supplier_code", "")
    )

    if st.button("Check Invoice Status"):
        st.session_state.filter_code_search = True

        sf_conn = get_snowflake_connection()
        qb = QueryBuilder()
        handler = InvoiceHandler(sf_conn, qb)

        if inv_comma.strip():
            inv_list = [i.strip() for i in inv_comma.split(",") if i.strip()]
        else:
            inv_list = None
        
        if po_comma.strip():
            po_list = [p.strip() for p in po_comma.split(",") if p.strip()]
        else:
            po_list = None

        if supplier.strip():
            supp_list = [s.strip() for s in supplier.split(",") if s.strip()]
        else:
            supp_list = None

        if not inv_list and not po_list and not supp_list:
            st.warning("Kindly fill in at least one field from above")
            return

        df, status = handler.get_invoice_status(inv_list, supp_list, po_list)

        st.session_state.result_df = df
        if isinstance(status, str):
            st.write(status)
        if df is not None and not df.empty:
            st.dataframe(df)

    # Company filter
    if st.session_state.filter_code_search:
        fil_df = st.session_state.result_df
        st.subheader("Filter by Gildan's Company")
        if st.checkbox("Enable Filter"):
            opts = fil_df["Gildan's Company Name"].unique().tolist()
            sel = st.multiselect("Choose company", opts)
            if sel:
                st.dataframe(fil_df[fil_df["Gildan's Company Name"].isin(sel)])

    if st.button("Refresh App"):
        for key in list(st.session_state.keys()):
            del st.session_state[key]
        st.rerun()

if __name__ == "__main__":
    main()