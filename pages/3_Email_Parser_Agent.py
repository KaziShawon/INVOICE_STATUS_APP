import os
import sys
import time
import pandas as pd
import streamlit as st
from pathlib import Path
from datetime import timedelta
from dotenv import load_dotenv

from opentelemetry import trace, metrics
from azure.monitor.opentelemetry import configure_azure_monitor

# 1) Find project root (two levels up if running from app_pages/)
root = Path(__file__).resolve().parent.parent
# 2) Ensure it’s first on sys.path
sys.path.insert(0, str(root))

from parser import ParserAgent
from database.QueryBuilder import QueryBuilder
from utils import GetCredentials, OTelConfigurator
from handlers.InvoiceHandler import InvoiceHandler
from database.mod_SF_connection import SF_Connection

from llama_index.llms.azure_openai import AzureOpenAI

# bootstrap OTEL with page‐specific instance_id
OTelConfigurator.init("email_parser_agent")

@st.cache_resource(ttl=timedelta(minutes=15))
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

def format_df_for_email(df: pd.DataFrame, language: str) -> str:
    """
    Take a pandas DataFrame and return a plain-text table
    (README-style / Markdown-compatible) to embed in an email body.
    """
    fallback = False
    if df.empty:
        return "No invoice data found."
    if set(['Invoice Number']).issubset(df.columns.tolist()):
        df = df[['Invoice Number', 'Invoice Status', 'Payment Date']]
    elif set(['PO Number']).issubset(df.columns.tolist()):
        df = df[['PO Number', 'Invoice Status']]
        fallback = True
    # Use pandas to build a markdown table
    if language == 'spanish':
        df.rename(columns={'Invoice Number': 'Número de Factura', 'Invoice Status': 'Estado de la Factura', 'Payment Date':'Fecha de Pago'})
        md_table = df.to_markdown(index=False)
    else:
        md_table = df.to_markdown(index=False)
    if language != 'spanish':
        if fallback:
            header = "Dear Concern,\n\nHere is the current status of your invoices, the payment date is not available yet:\n\n"
        else:
            header = "Dear Concern,\n\nHere is the current status of your invoices:\n\n"
    else:
        if fallback:
            header = "Estimado cliente,\n\nAquí se muestra el estado actual de sus facturas; la fecha de pago aún no está disponible:\n\n"
        else:
            header = "Estimado cliente,\n\nAquí se muestra el estado actual de sus facturas:\n\n"

    return header + md_table
    
def main():
    st.title("Email Parser Agent")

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

    st.session_state["result_df"] = pd.DataFrame()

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
        temperature=0.1
    )

    # Initialize Parser Agent
    parser = ParserAgent(llm=llm)

    if st.button("Check Invoice Status"):
        # Record start time
        start_time = time.time()
        # Start a parent span for the overall search operation
        sf_conn = get_snowflake_connection()
        qb = QueryBuilder()
        handler = InvoiceHandler(sf_conn, qb)

        st.session_state.email_content = email_content
        # parser email action
        output, log_id, timings, tokens = parser.parse_email(email_body=st.session_state.email_content)
        print(f"\n\nParser Output: {output}\n\n")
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
                
            df, status = handler.get_invoice_status(invoices, suppliers, ponumbers)

            # Measure and record duration
            elapsed_ms = (time.time() - start_time) * 1000
            duration_histogram.record(elapsed_ms)

            # Increment the counter by the number of rows returned (or 1 if none)
            count = df.shape[0] if df is not None and not df.empty else 1
            search_counter.add(count)

        # Persist the DataFrame
        if not df.empty:
            st.session_state["language"] = language
            st.session_state["result_df"] = df

        if isinstance(status, str):
            st.write(status)

        # Show raw DataFrame in UI
        if not st.session_state["result_df"].empty:
            st.dataframe(st.session_state["result_df"])

        # --- Generate Email Response ---
        if not st.session_state["result_df"].empty:
            # Automatically build & show the reply whenever df is present
            reply_body = format_df_for_email(st.session_state["result_df"], st.session_state["language"])
            st.header("Email Response", divider=True)
            st.markdown(reply_body)

        sf_conn.log_to_SF(log_id, st.session_state.email_content, reply_body, output, timings, tokens)

    if st.button("Refresh App"):
        for key in list(st.session_state.keys()):
            del st.session_state[key]
        st.rerun()

if __name__ == "__main__":
    main()