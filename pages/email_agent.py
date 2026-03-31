import os
import re
import sys
import time
import base64
import pandas as pd
import streamlit as st
from pathlib import Path
from datetime import timedelta
from dotenv import load_dotenv

from opentelemetry import trace, metrics
from azure.monitor.opentelemetry import configure_azure_monitor

# 1) Find project root (two levels up if running from app_pages/)
root = Path(__file__).resolve().parent.parent
# 2) Ensure it's first on sys.path
sys.path.insert(0, str(root))

from parser import ParserAgent
from database.QueryBuilder import QueryBuilder
from handlers.InvoiceHandler import InvoiceHandler
from database.mod_SF_connection import SF_Connection
from utils import GetCredentials, OTelConfigurator, GetFallbackNums

from llama_index.llms.azure_openai import AzureOpenAI

# bootstrap OTEL with page‐specific instance_id
OTelConfigurator.init("email_parser_agent")

def extract_unique_names(df: pd.DataFrame, column: str = "Supplier Name"):
    if column not in df.columns:
        return []
    names = df[column].dropna().str.strip().unique().tolist()

    return names

# --- Email Filter Helper Functions ---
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


def filter_by_col(df: pd.DataFrame, selected_items: list[str], column_type: str = "emails") -> pd.DataFrame:
    """Filter dataframe rows containing any of the selected emails."""
    if column_type.lower() == "emails":
        column = "Supplier Emails"
    else:
        column = "Supplier Name"

    if not selected_items or column not in df.columns:
        return df
    pattern = "|".join(map(re.escape, selected_items))
    return df[df[column].str.contains(pattern, na=False)]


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
        font-size: 2.5rem;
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
            <h1>Email Agent</h1>
            <p>Search invoices just pasting the email body</p>
        </div>
        <div class="header-logo">
            {logo_html}
        </div>
    </div>
    """, unsafe_allow_html=True)


@st.cache_resource(ttl=timedelta(minutes=15), show_spinner=False)
def get_snowflake_connection():
    if sys.platform in ("win32", "darwin"):
        load_dotenv(os.path.join(str(root), '.env'))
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

def header_for_email(language: str, fallback: bool = False) -> str:
    if language == 'english' or language == 'unknown':
        if fallback:
            header = "Here is the current status of your PO Numbers:\n\n"
        else:
            header = "Here is the current status of your invoices:\n\n"
    else:
        if fallback:
            header = "Aquí está el estado actual de sus números de orden de compra:\n\n"
        else:
            header = "Aquí se muestra el estado actual de sus facturas:\n\n"        
    return header

def format_df_for_email(df: pd.DataFrame, language: str) -> str:
    """
    Take a pandas DataFrame and return a plain-text table
    (README-style / Markdown-compatible) to embed in an email body.
    """
    fallback = False
    if set(['Invoice Number']).issubset(df.columns.tolist()):
        df = df[['Invoice Number', 'Invoice Status', 'Payment Date']]
    elif set(['PO Number']).issubset(df.columns.tolist()):
        df.drop_duplicates(subset=['PO Number'],inplace=True)
        df = df[['PO Number', 'Invoice Status']]
        fallback = True

    if language == 'english' or language == 'unknown':
        md_table = df.to_markdown(index=False)
    else:
        if not fallback:
            df.rename(columns={'Invoice Number': 'Número de Factura', 'Invoice Status': 'Estado de la Factura', 'Payment Date':'Fecha de Pago'}, inplace=True)
        else:
            df.rename(columns={'PO Number': 'PO número', 'Invoice Status': 'Estado de la Factura'}, inplace=True)
            
        md_table = df.to_markdown(index=False)

    return md_table


def generate_email_response(result_df: pd.DataFrame, fall_df: pd.DataFrame, language: str, f4311: bool) -> str:
    """Generate email response body from dataframes."""
    greet = "Estimado/a Proveedor,\n\n" if language == "spanish" else "Dear Supplier,\n\n"
    
    if fall_df.empty:
        if not result_df.empty:
            header = header_for_email(language=language, fallback=f4311)
            markdown_df = format_df_for_email(result_df.copy(), language)
            return greet + header + markdown_df
    else:
        if not result_df.empty:
            fall_header = header_for_email(language=language, fallback=True)
            inv_header = header_for_email(language=language, fallback=False)
            inv_markdown_df = format_df_for_email(result_df.copy(), language)
            po_markdown_df = format_df_for_email(fall_df.copy(), language)
            return (
                f"{greet}"
                f"{fall_header}"
                f"{inv_markdown_df}\n"
                f"<br>\n\n"
                f"{inv_header}"
                f"{po_markdown_df}"
            )
        else:
            fall_header = header_for_email(language=language, fallback=True)
            po_markdown_df = format_df_for_email(fall_df.copy(), language)
            return greet + fall_header + po_markdown_df
    
    return ""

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
        name="parser_agent.count",
        description="Number of Email Parser Search operations"
    )

    # Measure duration of each search in milliseconds
    duration_histogram = meter.create_histogram(
        name="parser_agent.duration_ms",
        description="Duration of Email Parser Search in milliseconds"
    )

    # Initialize session state
    if "result_df" not in st.session_state:
        st.session_state["result_df"] = pd.DataFrame()
    if "fall_df" not in st.session_state:
        st.session_state["fall_df"] = pd.DataFrame()
    if "f4311" not in st.session_state:
        st.session_state["f4311"] = False
    if "selected_emails" not in st.session_state:
        st.session_state["selected_emails"] = []

    email_content = st.text_area(
        "Paste your email content:",
        value=st.session_state.get("email_content", ""),
        height=280
    )

    # Initialize AzureOpenAI LLM Object
    creds = GetCredentials(kvname=os.getenv('key_vault_name'))
    AZURE_OPENAI_API_KEY = creds.get_openai_api_key()
    llm = AzureOpenAI(
        deployment_name=os.getenv("AZURE_OPENAI_DEPLOYMENT_NAME"),
        api_key = AZURE_OPENAI_API_KEY,
        azure_endpoint = os.getenv("AZURE_OPENAI_API_ENDPOINT"),
        api_version = os.getenv("AZURE_OPENAI_API_VERSION"),
        temperature=1
    )

    # Initialize Parser Agent
    parser = ParserAgent(llm=llm)

    if st.button("Check Invoice Status"):
        # Reset filter on new search
        st.session_state["selected_emails"] = []
        
        # Show loading spinner
        with st.spinner(""):
            # Record start time
            start_time = time.time()
            # Start a parent span for the overall search operation
            _check_montreal = _is_montreal()
            _check_admin = _is_admin()
            sf_conn = get_snowflake_connection()
            qb = QueryBuilder()
            handler = InvoiceHandler(sf_conn, qb, _check_montreal, _check_admin)

            st.session_state.email_content = email_content
            # parser email action
            output, log_id, timings, tokens = parser.parse_email(email_body=st.session_state.email_content)

            st.session_state["output"] = output
            st.session_state["timings"] = timings
            st.session_state["tokens"] = tokens

            if not output or all(output.get(k) is None for k in ["invoice_number", "po_number", "supplier_code"]):
                st.warning("Please enter email body containing Invoice Numbers / PO Number / Supplier Code")
                return

            with tracer.start_as_current_span("EmailParserAgent") as span:
                invoices = output['invoice_number']
                ponumbers = output['po_number']
                suppliers = output['supplier_code']
                language = output["language"]

                # Attach the filter criteria as attributes
                span.set_attribute("invoices", invoices or [])
                span.set_attribute("po_numbers", ponumbers or [])
                span.set_attribute("supplier_codes", suppliers or [])
                    
                df, status, f4311 = handler.get_invoice_status(invoices, suppliers, ponumbers, partial_match=False)
                is_falldf = False
                if ponumbers and not _check_montreal and not df.empty:
                    if not f4311:
                        verify = GetFallbackNums(df, invoices, ponumbers)

                        if verify.is_fallback():
                            fallPOs = verify.get_po_numbers()
                            fallDf, _, f4311 = handler.get_invoice_status(po_number=fallPOs)
                            is_falldf = True

                # Measure and record duration
                elapsed_ms = (time.time() - start_time) * 1000
                duration_histogram.record(elapsed_ms)

                # Increment the counter by the number of rows returned (or 1 if none)
                count = df.shape[0] if df is not None and not df.empty else 1
                search_counter.add(count)

        # Persist data to session state
        st.session_state["language"] = language
        st.session_state["status"] = status
        st.session_state["f4311"] = f4311
        st.session_state["log_id"] = log_id
        
        if not df.empty:
            st.session_state["result_df"] = df
        else:
            st.session_state["result_df"] = pd.DataFrame()
            
        if f4311 and is_falldf:
            if not fallDf.empty:
                st.session_state["fall_df"] = fallDf
            else:
                st.session_state["fall_df"] = pd.DataFrame()
        else:
            st.session_state["fall_df"] = pd.DataFrame()

    # Display results if available
    result_df = st.session_state.get("result_df", pd.DataFrame())
    fall_df = st.session_state.get("fall_df", pd.DataFrame())
    language = st.session_state.get("language", "english")
    status = st.session_state.get("status", "")
    f4311 = st.session_state.get("f4311", False)

    if result_df.empty and fall_df.empty:
        if "language" in st.session_state:
            st.warning("No Invoice Data is Found")
        return

    if isinstance(status, str) and status:
        st.write(status)

    # --- Email Filter Section ---
    display_result_df = result_df.copy()
    display_fall_df = fall_df.copy()
    
    # Extract emails and supplier names from both dataframes
    email_opts_result = extract_unique_emails(result_df)
    email_opts_fall = extract_unique_emails(fall_df)
    email_opts = sorted(set(email_opts_result + email_opts_fall))
    name_opts_result = extract_unique_names(result_df)
    name_opts_fall = extract_unique_names(fall_df)
    name_opts = sorted(set(name_opts_result + name_opts_fall))

    total_rows = result_df.shape[0] + fall_df.drop_duplicates(subset=['PO Number']).shape[0]
    show_all = total_rows <= 30

    st.subheader("Filter by Supplier Email Or Supplier Name")

    if not show_all:
        st.warning(f"⚠️ Long list of records found. Please select email(s) or supplier name(s) to filter.")

    selected_emails = st.multiselect(
        "Choose email(s) to filter results",
        email_opts,
        default=st.session_state.get("selected_emails", []),
        key="email_filter"
    )

    selected_names = st.multiselect(
        "Choose Name(s) to filter results",
        name_opts,
        default=st.session_state.get("selected_names", []),
        key="name_filter"
    )

    st.session_state["selected_names"] = selected_names
    st.session_state["selected_emails"] = selected_emails

    if st.session_state["selected_emails"]:
        display_result_df = filter_by_col(result_df, st.session_state["selected_emails"])
        display_fall_df = filter_by_col(fall_df, st.session_state["selected_emails"])
        del st.session_state["selected_names"]
    elif st.session_state["selected_names"]:
        display_result_df = filter_by_col(result_df, st.session_state['selected_names'], column_type="names")
        display_fall_df = filter_by_col(fall_df, st.session_state['selected_names'], column_type="names")
        del st.session_state["selected_emails"]
    elif not show_all:
        # More than 30 rows and no selection - show empty
        display_result_df = pd.DataFrame()
        display_fall_df = pd.DataFrame()

    # Display DataFrames
    if not display_result_df.empty or not display_fall_df.empty:
        # Show result_df
        if not display_result_df.empty:
            if not fall_df.empty:
                st.write("Result Collected from the Invoice Numbers")
            st.dataframe(display_result_df)
        
        # Show fall_df
        if not display_fall_df.empty:
            st.write("Result Collected from the PO Numbers")
            st.dataframe(display_fall_df)

        # Generate and display email response (using filtered data)
        reply_body = generate_email_response(display_result_df, display_fall_df, language, f4311)
        if reply_body:
            st.header("Email Response", divider=True)
            if "<br>" in reply_body:
                st.markdown(reply_body, unsafe_allow_html=True)
            else:
                st.markdown(reply_body)
            
            # Log to Snowflake (only on initial search, not on filter change)
            if "log_id" in st.session_state and st.session_state.get("_logged") != st.session_state["log_id"]:
                sf_conn = get_snowflake_connection()
                sf_conn.log_to_SF(
                    st.session_state["log_id"],
                    st.session_state.get("email_content", ""),
                    reply_body,
                    st.session_state.get("output", {}),
                    st.session_state.get("timings", {}),
                    st.session_state.get("tokens", {})
                )
                st.session_state["_logged"] = st.session_state["log_id"]

    elif not show_all and not st.session_state.get("selected_emails"):
        st.info("Please select email(s) or supplier name(s) to view results and generate response.")

    if st.button("Refresh App"):
        for key in list(st.session_state.keys()):
            if key not in ['user_email', 'user_details']:
                del st.session_state[key]
        st.rerun()

if __name__ == "__main__":
    main()