import os
import sys
import time
import base64
from datetime import timedelta
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from opentelemetry import trace, metrics
from azure.monitor.opentelemetry import configure_azure_monitor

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

# Function to convert image to base64 (SVG or PNG)
def get_base64_image(image_path):
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode()

# Custom CSS for Gildan branding
st.markdown("""
    <style>
    /* Force light theme */
    [data-testid="stAppViewContainer"] {
        background-color: white;
    }
    
    /* Gildan Blue Theme */
    :root {
        --gildan-blue: #1864ab;
        --gildan-blue-light: #339af0;
        --gildan-blue-dark: #0a2844;
    }
    
    /* Header styling */
    .main-header {
        background: linear-gradient(135deg, #1971c2 0%, #1864ab 100%);
        padding: 2rem;
        border-radius: 10px;
        margin-bottom: 2rem;
        box-shadow: 0 4px 6px rgba(18, 7, 165, 0.1);
        display: flex;
        justify-content: space-between;
        align-items: center;
    }
    
    .header-text {
        flex: 1;
    }
    
    .header-logo {
        flex-shrink: 0;
        margin-left: 2rem;
    }
    
    .header-logo img {
        height: 150px;
        width: auto;
    }
    
    .main-header h1 {
        color: white;
        margin: 0;
        font-size: 2.2rem;
        font-weight: 700;
    }
    
    .main-header p {
        color: rgba(255, 255, 255, 0.9);
        margin: 0.5rem 0 0 0;
        font-size: 1.1rem;
    }
    
    /* Button styling */
    div.stButton > button {
        background-color: #1864ab;
        color: white !important;
        border: none;
        transition: all 0.3s ease;
        position: relative;
    }
    
    div.stButton > button:hover {
        background-color: #339af0;
        color: white !important;
        transform: translateY(-2px);
        box-shadow: 0 4px 8px rgba(24, 100, 171, 0.3);
    }
    
    div.stButton > button:active {
        background-color: #339af0;
        color: white !important;
        transform: translateY(0);
        box-shadow: 0 2px 4px rgba(24, 100, 171, 0.2);
    }
    
    div.stButton > button:focus {
        background-color: #339af0;
        color: white !important;
        box-shadow: 0 0 0 3px rgba(51, 154, 240, 0.3);
    }
    
    /* Remove red text on click */
    div.stButton > button p {
        color: white !important;
    }
    
    /* Loading spinner for Check Invoice Status button */
    @keyframes spin {
        0% { transform: rotate(0deg); }
        100% { transform: rotate(360deg); }
    }
    
    .button-spinner {
        display: inline-block;
        width: 14px;
        height: 14px;
        border: 2px solid rgba(255, 255, 255, 0.3);
        border-top-color: white;
        border-radius: 50%;
        animation: spin 0.8s linear infinite;
        margin-right: 8px;
        vertical-align: middle;
    }
    
    /* Input styling */
    .stTextInput > div > div > input {
        border-color: #e0e0e0;
    }
    
    .stTextInput > div > div > input:focus {
        border-color: #1864ab;
        box-shadow: 0 0 0 1px #1864ab;
    }
    </style>
    """, unsafe_allow_html=True)

# Header with Gildan branding and logo
logo_path = Path(__file__).resolve().parent.parent / "assets" / "gildan_logo_hires.png"
logo_html = ""

try:
    if logo_path.exists():
        if logo_path.suffix.lower() == '.svg':
            img_base64 = get_base64_image(logo_path)
            logo_html = f'<img src="data:image/svg+xml;base64,{img_base64}" alt="Gildan">'
        elif logo_path.suffix.lower() == '.png':
            img_base64 = get_base64_image(logo_path)
            logo_html = f'<img src="data:image/png;base64,{img_base64}" alt="Gildan">'
except Exception as e:
    pass

st.markdown(f"""
    <div class="main-header">
        <div class="header-text">
            <h1>Supplier Name Search</h1>
            <p>Search invoices using supplier name and PO numbers</p>
        </div>
        <div class="header-logo">
            {logo_html}
        </div>
    </div>
    """, unsafe_allow_html=True)

@st.cache_resource(ttl=timedelta(minutes=15), show_spinner=False)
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

        # Show loading spinner
        with st.spinner(""):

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
            if key not in ['user_email', 'user_details']:
                del st.session_state[key]
        st.rerun()

if __name__ == "__main__":
    main()