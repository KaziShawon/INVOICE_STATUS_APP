import os
import sys
from datetime import timedelta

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
from handlers.SupplierHandler import SupplierHandler


@st.cache_resource(ttl=timedelta(minutes=15))
def get_snowflake_connection():
    if sys.platform in ("win32", "darwin"):
        load_dotenv(os.path.join(str(root), ".env"))
        creds = st.secrets
        return SF_Connection(
            database=creds["db"],
            schema=creds["db_schema"],
            warehouse=creds["db_warehouse"],
            role=creds["db_role"]
        )
    else:
        return SF_Connection(
            database=os.getenv("db"),
            schema=os.getenv("db_schema"),
            warehouse=os.getenv("db_warehouse"),
            role=os.getenv("db_role")
        )

def main():
    st.title("Supplier Name Search")

    name = st.text_input(
        "Enter Supplier Name:",
        placeholder='Ex. gildan de sula',
        value=st.session_state.get("supplier_name", "")
    )
    po = st.text_input(
        "Enter PO Number (Optional):",
        placeholder='Optional',
        value=st.session_state.get("supp_po_number", "")
    )

    if st.button("Check Invoice Status"):
        if not name.strip():
            st.warning("Please enter a supplier name.")
            return
        sf_conn = get_snowflake_connection()
        handler = SupplierHandler(sf_conn, QueryBuilder())
        result = handler.get_supplier_name_status(name.strip(), po.strip())
        st.session_state.result_df = result

        if isinstance(result, str):
            st.write(result)
        elif isinstance(result, pd.DataFrame):
            st.dataframe(result)
        else:
            st.json(result)

    if st.button("Refresh App"):
        for key in list(st.session_state.keys()):
            del st.session_state[key]
        st.rerun()

if __name__ == "__main__":
    main()