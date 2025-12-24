import os
import re
import sys
import time
import base64
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from opentelemetry import trace, metrics
from azure.monitor.opentelemetry import configure_azure_monitor

# 1) Find project root (two levels up if running from app_pages/)
root = Path(__file__).resolve().parent.parent
# 2) Ensure it's first on sys.path
sys.path.insert(0, str(root))

from utils import OTelConfigurator
from database.mod_SF_connection import SF_Connection
from database.QueryBuilder import QueryBuilder
from handlers.InvoiceHandler import InvoiceHandler

# bootstrap OTEL with page‐specific instance_id
OTelConfigurator.init("code_based_search")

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
            <h1>Code-Based Invoice Search</h1>
            <p>Search invoices using invoice numbers, PO numbers, or supplier codes</p>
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

def extract_unique_emails(df: pd.DataFrame, column: str = "Supplier Emails") -> list[str]:
    """Extract unique emails from comma-separated column values."""
    if column not in df.columns:
        return []
    emails = (
        df[column]
        .dropna()
        .str.split(",")
        .explode()
        .str.strip()
        .loc[lambda x: x != ""]
        .unique()
        .tolist()
    )
    return sorted(emails)


def filter_by_email(df: pd.DataFrame, selected_emails: list[str], column: str = "Supplier Emails") -> pd.DataFrame:
    """Filter dataframe rows containing any of the selected emails."""
    if not selected_emails or column not in df.columns:
        return df
    pattern = "|".join(map(re.escape, selected_emails))
    return df[df[column].str.contains(pattern, na=False)]

def _is_montreal() -> bool:
    _target_ids = [
            "mmasse@gildan.com",
            "mtessier@gildan.com",
            "mesfahani@gildan.com"
        ]
    user = st.session_state.user_email
    if user.lower() in _target_ids:
        return True
    return False

def _is_admin() -> bool:
    _target_ids = [
            "ksshawon@gildan.com",
            "aafaisal@gildan.com",
            "dev.user@example.com"
        ]
    user = st.session_state.user_email
    if user.lower() in _target_ids:
        return True
    return False

def main():
    # Get global tracer for spans
    tracer = trace.get_tracer(__name__)
    # Get global meter for metrics instruments
    meter = metrics.get_meter(__name__)

    # Count how many code‐search requests were made
    search_counter = meter.create_counter(
        name="code_search.count",
        description="Number of Code-Based Search operations"
    )

    # Measure duration of each search in milliseconds
    duration_histogram = meter.create_histogram(
        name="code_search.duration_ms",
        description="Duration of Code-Based Search in milliseconds"
    )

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
        
        # Show loading spinner
        with st.spinner(""):
            # Start a parent span for the overall search operation
            with tracer.start_as_current_span("CodeBasedSearch") as span:
                # Record start time
                start_time = time.time()
                _check_montreal = _is_montreal()
                _check_admin = _is_admin()
                sf_conn = get_snowflake_connection()
                qb = QueryBuilder()
                handler = InvoiceHandler(sf_conn, qb, _check_montreal, _check_admin)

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
                
                # Attach the filter criteria as attributes
                span.set_attribute("invoices", inv_list or [])
                span.set_attribute("po_numbers", po_list or [])
                span.set_attribute("supplier_codes", supp_list or [])

                if not inv_list and not po_list and not supp_list:
                    st.warning("Kindly fill in at least one field from above")
                    return
     
                df, status, _ = handler.get_invoice_status(inv_list, supp_list, po_list)

                # Measure and record duration
                elapsed_ms = (time.time() - start_time) * 1000
                duration_histogram.record(elapsed_ms)

                # Increment the counter by the number of rows returned (or 1 if none)
                count = df.shape[0] if df is not None and not df.empty else 1
                search_counter.add(count)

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
    
        # Email filter
        st.subheader("Filter by Supplier Email")
        if st.checkbox("Enable Email Filter"):
            email_opts = extract_unique_emails(fil_df)
            if email_opts:
                sel_emails = st.multiselect("Choose email(s)", email_opts)
                if sel_emails:
                    st.dataframe(filter_by_email(fil_df, sel_emails))
            else:
                st.info("No email addresses found in results.")

    if st.button("Refresh App"):
        for key in list(st.session_state.keys()):
            if key not in ['user_email', 'user_details']:
                del st.session_state[key]
        st.rerun()

if __name__ == "__main__":
    main()