# import os
# import sys
# import json
# import pandas as pd
# import streamlit as st
# from dotenv import load_dotenv
# from utils import GetCredentials
# from database import QueryBuilder
# from database import SF_Connection
# from handlers import InvoiceHandler
# from handlers import SupplierHandler
# from datetime import datetime, timedelta

# @st.cache_resource(
#         ttl=timedelta(minutes=15)
# )
# def get_snowflake_connection():
#     # Initialize your SF_Connection with appropriate parameters
#     if sys.platform == 'win32' or sys.platform == 'darwin':  # Windows or macOS
#         sf_conn = SF_Connection(
#             database=st.secrets["db"],
#             schema=st.secrets["db_schema"],
#             warehouse=st.secrets["db_warehouse"],
#             role=st.secrets["db_role"]
#         )
#     else:
#         sf_conn = SF_Connection(
#             database=os.getenv("db"),
#             schema=os.getenv("db_schema"),
#             warehouse=os.getenv("db_warehouse"),
#             role=os.getenv("db_role")
#         )
#     return sf_conn

# def get_openai_credentials():
#     _creds = GetCredentials(kvname=os.getenv('key_vault_name'))
#     return _creds.get_openai_api_key()

# if __name__ == "__main__":
#     start_time = datetime.now()
#     if sys.platform == 'win32' or sys.platform == 'darwin':        
#         load_dotenv('.env')

#     # Initialize session state variables for input fields and dynamic multi-invoice list.
#     st.set_page_config(
#         page_title="AP Invoice Agent",
#         initial_sidebar_state="auto"
#     )

#     for key in [
#         "invoice_number", "supplier_code", "po_number", "supplier_name", "email_content", 
#         "supp_po_number", "search_type", "invoice_search_type", "multi_invoices"
#     ]:
#         if key not in st.session_state:
#             st.session_state[key] = ''
    
#     if "result_df" not in st.session_state:
#         st.session_state["result_df"] = None

#     # Main Streamlit app interface
#     st.title("Invoice Status Checker")

#     #--------------------------------------------------------------------------
#     # Two main buttons for selecting the search type.
#     col1, col2 = st.columns(2)

#     with col1:
#         if st.button("Code Based Search"):
#             st.session_state.search_type = 'code'
#     with col2:
#         if st.button("Supplier Name Based Search"):
#             st.session_state.search_type = 'name'

#     # Display input options based on search type.
#     if st.session_state.search_type == 'code':
#         st.subheader("Code Based Search")
#         # Add a radio button to select between single and multi invoice search modes.
#         st.session_state.invoice_search_type = st.radio(
#             "Select Invoice Search Type",
#             options=['Single Invoice Status', 'Multi Invoice Status'],
#             key="invoice_search_type_radio"
#         )

#         if st.session_state.invoice_search_type == 'Single Invoice Status':
#             # Fields for single-invoice search.
#             st.session_state.invoice_number = st.text_input(
#                 "Enter Invoice Number:",
#                 placeholder="Ex. 1234",
#                 value=st.session_state.invoice_number
#             )
#             st.session_state.po_number = st.text_input(
#                 "Enter PO Number:",
#                 placeholder="Ex. 9876",
#                 value=st.session_state.po_number
#             )
#             st.session_state.supplier_code = st.text_input(
#                 "Enter Supplier Code:",
#                 placeholder="Ex. 5678",
#                 value=st.session_state.supplier_code
#             )
#         elif st.session_state.invoice_search_type == 'Multi Invoice Status':
#             # Single input field for comma separated invoice numbers.
#             st.session_state.multi_invoices = st.text_input(
#                 "Enter Invoice Numbers (comma separated):",
#                 placeholder="Ex. 1234, 5678, 9012",
#                 value=st.session_state.multi_invoices
#             )
#             # Optionally include PO Number and Supplier Code for multi-invoice search.
#             st.session_state.po_number = st.text_input(
#                 "Enter PO Number (Optional):",
#                 placeholder="Ex. 9876",
#                 value=st.session_state.po_number
#             )
#             st.session_state.supplier_code = st.text_input(
#                 "Enter Supplier Code (Optional):",
#                 placeholder="Ex. 5678",
#                 value=st.session_state.supplier_code
#             )
#     elif st.session_state.search_type == 'name':
#         st.subheader("Supplier Name Based Search")
#         st.session_state.supplier_name = st.text_input(
#             "Enter Supplier Name:",
#             placeholder='Ex. gildan de sula',
#             value=st.session_state.supplier_name
#         )
#         st.session_state.supp_po_number = st.text_input(
#             "Enter PO Number (Optional):",
#             placeholder='Optional',
#             value=st.session_state.supp_po_number
#         )
#     elif st.session_state.search_type == 'email':
#         st.session_state.email_content = st.text_input(
#             "Paste Your Email Content Here",
#             value=st.session_state.email_content
#         )
#     else:
#         st.write("Please select a search type above to display the corresponding input fields.")

#     # Action to check invoice status.
#     if st.session_state.search_type in ['code', 'name']:
#         if st.button("Check Invoice Status"):
#             # Initialize Snowflake connection and other necessary components
#             sf_conn = get_snowflake_connection()
#             query_builder = QueryBuilder()

#             invoice_handler = InvoiceHandler(sf_conn, query_builder)
#             supplier_handler = SupplierHandler(sf_conn, query_builder)
#             if st.session_state.search_type == 'code':
#                 if st.session_state.invoice_search_type == 'Single Invoice Status':
#                     # Validation: require at least one field to be filled.
#                     if (st.session_state.invoice_number.strip() == '' and
#                         st.session_state.supplier_code.strip() == '' and
#                         st.session_state.po_number.strip() == ''):
#                         st.warning("Please fill up at least one field")
#                     else:
#                         with st.spinner("Processing Invoice Based Search...", show_time=True):
#                             df, status = invoice_handler.get_invoice_status(
#                                 st.session_state.invoice_number.strip(),
#                                 st.session_state.supplier_code.strip(),
#                                 st.session_state.po_number.strip()
#                             )
#                             st.session_state.result_df = df
#                         if not df.empty and len(status) != 0:
#                             st.write(status + " Here are the details: ")
#                             st.dataframe(st.session_state.result_df)
#                         elif df.empty and len(status) != 0:
#                             st.write(status)
#                         elif not df.empty and len(status) == 0:
#                             st.write(st.session_state.result_df)
#                 elif st.session_state.invoice_search_type == 'Multi Invoice Status':
#                     # Process comma-separated invoice input.
#                     invoice_str = st.session_state.multi_invoices.strip()
#                     if invoice_str == "":
#                         st.warning("Please enter at least one Invoice Number (comma separated).")
#                     else:
#                         invoices = [inv.strip() for inv in invoice_str.split(",") if inv.strip()]
#                         with st.spinner("Processing Multiple Invoice Based Search...", show_time=True):
#                             df, status = invoice_handler.get_invoice_status(
#                                 invoices,
#                                 st.session_state.supplier_code,
#                                 st.session_state.po_number
#                             )
#                             st.session_state.result_df = df
#                         if not df.empty and len(status) != 0:
#                             st.write(status + " Here are the details: ")
#                             st.dataframe(st.session_state.result_df)
#                         elif df.empty and len(status) != 0:
#                             st.write(status)
#                         elif not df.empty and len(status) == 0:
#                             st.write(st.session_state.result_df)
#             elif st.session_state.search_type == 'name':
#                 supplier_name = st.session_state.supplier_name.strip()
#                 if not supplier_name:
#                     st.warning("Please enter a Supplier Name for the search.")
#                 else:
#                     with st.spinner("Processing Supplier Name Based Search...", show_time=True):
#                         status = supplier_handler.get_supplier_name_status(supplier_name, st.session_state.supp_po_number.strip())
#                         st.session_state.result_df = status
#                     if isinstance(status, str):
#                         st.write(f"Status: {status}")
#                     elif isinstance(status, pd.DataFrame):
#                         st.dataframe(st.session_state.result_df)
#                     else:
#                         st.write(json.dumps(status))

#     # elif st.session_state.search_type == 'email':
#     #     st.write(st.session_state.email_content)
#     # Optional filtering section (only for results from code-based search).
#     if (st.session_state.search_type == 'code' and 
#         st.session_state.result_df is not None and 
#         not st.session_state.result_df.empty):
#             st.subheader("Filter Results By Gildan's Company")
#             filter_active = st.checkbox("Filter", key="filter_checkbox")
#             if filter_active:
#                 companies = st.session_state.result_df["Gildan's Company Name"].unique().tolist()
#                 selected_companies = st.multiselect("Choose Gildan's Company Name", companies, key="company_multiselect")
#                 if selected_companies:
#                     filtered_df = st.session_state.result_df[st.session_state.result_df["Gildan's Company Name"].isin(selected_companies)]
#                     st.dataframe(filtered_df)
#     if (st.session_state.result_df is not None and 
#         not st.session_state.result_df.empty):
#         if st.button("Refresh App"):
#             for key in list(st.session_state.keys()):
#                 del st.session_state[key]
#             st.rerun()

# import streamlit as st
# from pathlib import Path
# import sys

# HERE = Path(__file__).parent


# # 2. Define your pages
# PAGES = [
#     st.Page(HERE / "app_pages" / "1_Code_Based_Search.py", title="Code Search", icon="🔎"),
#     st.Page(HERE / "app_pages" / "2_Supplier_Name_Search.py", title="Supplier Search", icon="🏢"),
#     st.Page(HERE / "app_pages" / "3_Email_Parser.py", title="Email Parser", icon="📧"),
# ]

# # 1. Configure page––common settings across all pages
# st.set_page_config(page_title="AP Invoice Agent", layout="wide")
# # 3. Render navigation in sidebar
# selected_page = st.navigation(PAGES, position="sidebar", expanded=True)

# print(f"\nHere: {HERE}")
# print("\nPages: ", PAGES, file=sys.stderr)
# # 4. Run the selected page
# selected_page.run()

import streamlit as st

st.set_page_config(page_title="AP Invoice Agent", initial_sidebar_state="auto")

st.title("AP Invoice Agent")
st.sidebar.title("Navigation")

# Add links to each page
st.sidebar.info(
    """
    Use the sidebar to navigate:
    - Code-Based Search
    - Supplier Name Search
    - Email Content (optional)
    """
)
