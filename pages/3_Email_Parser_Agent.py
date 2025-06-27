import os
import sys
import streamlit as st
from pathlib import Path
from datetime import timedelta
from dotenv import load_dotenv
# 1) Find project root (two levels up if running from app_pages/)
root = Path(__file__).resolve().parent.parent
# 2) Ensure it’s first on sys.path
sys.path.insert(0, str(root))

from parser import ParserAgent
from utils import GetCredentials
from database.QueryBuilder import QueryBuilder
from handlers.InvoiceHandler import InvoiceHandler
from database.mod_SF_connection import SF_Connection

from llama_index.llms.azure_openai import AzureOpenAI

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
    st.title("Email Parser Agent")
    text = st.text_area(
        "Paste your email content:",
        value=st.session_state.get("email_content", "")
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
        sf_conn = get_snowflake_connection()
        qb = QueryBuilder()
        handler = InvoiceHandler(sf_conn, qb)

        st.session_state.email_content = text
        # parser email
        output = parser.parse_email(email_body=st.session_state.email_content)
        print(f"\nParser Output: {output}\n")
        if not output:
            st.warning("Please enter email body containing Invoice Numbers / PO Number / Supplier Code")
            st.write("Email content: ")
            st.write(st.session_state.email_content)
            return
        
        
        invoices = output['invoice_number']
        ponumbers = output['po_number']
        suppliers = output['supplier_code']

        print(f"invoices: {invoices}")
        print(f"ponumbers: {ponumbers}")
        print(f"suppliers: {suppliers}")

        if invoices ==  None and ponumbers == None and suppliers == None:
            st.warning("Please enter email body containing Invoice Numbers / PO Number / Supplier Code")
            st.warning("If Email body is correct, Contact Admin !")
            st.write("Email content: ")
            st.write(st.session_state.email_content)
            return
        # ---------------------------------------------------------------------------------------------------------------
        if ponumbers != None or suppliers != None:
            if ponumbers != None and suppliers != None:
                if len(ponumbers) > 1 or len(suppliers) > 1:
                    st.warning("Currently The Application Doesn't Support Multiple PO Numbers or Supplier Codes")
                    return
            else:
                if ponumbers != None and suppliers == None:
                    if len(ponumbers) > 1:
                        st.warning("Currently The Application Doesn't Support Multiple PO Numbers")
                        return
                if ponumbers == None and suppliers != None:
                    if len(suppliers) > 1:
                        st.warning("Currently The Application Doesn't Support Multiple Supplier Codes")
                        return
        # ---------------------------------------------------------------------------------------------------------------
        if ponumbers == None:
            ponumbers = ""
        if suppliers == None:
            suppliers = ""
            
        df, status = handler.get_invoice_status(invoices, ponumbers, suppliers)

        st.session_state.result_df = df
        if isinstance(status, str):
            st.write(status)
        if df is not None and not df.empty:
            st.dataframe(df)


    if st.button("Refresh App"):
        for key in list(st.session_state.keys()):
            del st.session_state[key]
        st.rerun()

if __name__ == "__main__":
    main()