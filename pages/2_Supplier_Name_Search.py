import os
import sys
import time
from datetime import timedelta

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from opentelemetry import trace, metrics
from azure.monitor.opentelemetry import configure_azure_monitor

from pathlib import Path
# 1) Find project root (two levels up if running from app_pages/)
root = Path(__file__).resolve().parent.parent
# 2) Ensure it’s first on sys.path
sys.path.insert(0, str(root))

from utils import OTelConfigurator
from database.mod_SF_connection import SF_Connection
from database.QueryBuilder import QueryBuilder
from handlers.SupplierHandler import SupplierHandler

# bootstrap OTEL with page‐specific instance_id
OTelConfigurator.init("supplier_name_search")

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

    # Get global tracer for spans
    tracer = trace.get_tracer(__name__)
    # Get global meter for metrics instruments
    meter = metrics.get_meter(__name__)

    # Count how many code‐search requests were made
    search_counter = meter.create_counter(
        name="name_search.count",
        description="Number of Supplier Name-Based Search operations"
    )

    # Measure duration of each search in milliseconds
    duration_histogram = meter.create_histogram(
        name="name_search.duration_ms",
        description="Duration of Supplier Name-Based Search in milliseconds"
    )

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
        # Start a parent span for the overall search operation
        with tracer.start_as_current_span("NameBasedSearch") as span:
            # Attach the filter criteria as attributes
            span.set_attribute("supplier_names", name)
            span.set_attribute("po_numbers", po or '')
            # Record start time
            start_time = time.time()

            sf_conn = get_snowflake_connection()
            handler = SupplierHandler(sf_conn, QueryBuilder())
            result, status = handler.get_supplier_name_status(name.strip(), po.strip())

            # Measure and record duration
            elapsed_ms = (time.time() - start_time) * 1000
            duration_histogram.record(elapsed_ms)

            # Increment the counter by the number of rows returned (or 1 if none)
            count = result.shape[0] if result is not None and not result.empty else 1
            search_counter.add(count)

        st.session_state.result_df = result

        if isinstance(status, str):
            st.write(status)

        if st.session_state.result_df is not None and not st.session_state.result_df.empty:
            st.dataframe(st.session_state.result_df)

    if st.button("Refresh App"):
        for key in list(st.session_state.keys()):
            del st.session_state[key]
        st.rerun()

if __name__ == "__main__":
    main()