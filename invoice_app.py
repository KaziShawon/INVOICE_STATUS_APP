import os
import sys
import json
import pandas as pd
import streamlit as st
from modules import SF_Connection

# Function to create and cache the Snowflake connection
@st.cache_resource
def get_snowflake_connection():
    # Initialize your SF_Connection with appropriate parameters
    sf_conn = SF_Connection(
        database=st.secrets["db"],
        schema=st.secrets["db_schema"],
        warehouse=st.secrets["db_warehouse"],
        role=st.secrets["db_role"]
    )

    return sf_conn

def get_invoice_status(invoice_numbers=None, supplier_code=None, po_number=None):
    # Initialize Snowflake connection
    sf_conn = get_snowflake_connection()

    # Build dynamic invoice number filter clause and corresponding parameters
    if invoice_numbers and isinstance(invoice_numbers, list):
        # Use IN clause for multiple invoice numbers
        invoice_clause = "AND F0411.RPVINV IN (" + ", ".join(["%s"] * len(invoice_numbers)) + ")"
        invoice_params = invoice_numbers
    else:
        # Fallback to a LIKE filter if no list is provided
        invoice_clause = "AND F0411.RPVINV LIKE %s"
        invoice_params = ['%' + (invoice_numbers or '') + '%']

    # SQL query with a dynamic invoice clause
    query_f0411 = f"""
        SELECT 
            F0411.RPCO AS "Company", 
            F0411.RPVINV AS "Invoice Number", 
            F0411.RPAN8 AS "Supplier_Code",
            COALESCE(SUPPLIER_NAME.ABALPH, 'Unknown') AS "Supplier Name",
            COALESCE(COMPANY_NAME.ABALPH, 'Unknown') AS "Company Name",
            F0411.RPDDJ AS "Invoice Due Date",
            CASE
                WHEN F0411.RPPST = 'P' THEN 'Paid'
                WHEN F0411.RPPST = 'A' THEN 'Approved for payment'
                WHEN F0411.RPPST = '#' THEN 'In payment process'
                ELSE 'Unknown status'
            END AS "Invoice Status",
            F0411.RPPO AS "PO Number",
            PD.RMDMTJ AS "Payment Date"
        FROM WORLD_PRODUCTION.WORLD.F0411
        LEFT JOIN WORLD_PRODUCTION.WORLD.F0101 AS SUPPLIER_NAME 
            ON F0411.RPAN8 = SUPPLIER_NAME.ABAN8
        LEFT JOIN WORLD_PRODUCTION.WORLD.F0101 AS COMPANY_NAME 
            ON F0411.RPCO = LPAD(CAST(COMPANY_NAME.ABAN8 AS VARCHAR), 5, '0')
        LEFT JOIN (
            SELECT 
                F0413.RMPYID,
                F0413.RMDMTJ,
                F0414.RNDOC,
                F0414.RNDCT,
                F0414.RNSFX
            FROM WORLD_PRODUCTION.WORLD.F0413 AS F0413
            INNER JOIN WORLD_PRODUCTION.WORLD.F0414 AS F0414
                ON F0414.RNPYID = F0413.RMPYID
        ) AS PD
            ON F0411.RPDOC = PD.RNDOC
            AND F0411.RPDCT = PD.RNDCT
            AND F0411.RPSFX = PD.RNSFX
        WHERE F0411.RPPO LIKE %s
        AND F0411.RPAN8 LIKE %s
        {invoice_clause}
        AND F0411.RPDDJ >= DATEADD(MONTH, -6, CURRENT_DATE())
        ORDER BY F0411.RPVINV, F0411.RPDDJ DESC;
    """

    # Define parameters in the proper order:
    # - First: PO number filter
    # - Second: Supplier Code filter
    # - Then: the invoice number(s) filter built above
    params = [
        '%' + po_number + '%',
        '%' + (supplier_code or '') + '%'
    ] + invoice_params

    # Execute query with parameters to prevent SQL injection
    result = sf_conn.import_df_from_SF_query(query_f0411, params)

    # ----------------------------------------- Just DF Response -------------------------------------------------------
    if result.shape[0] > 0:
        if result['Invoice Number'].nunique() > 1:
            text = "Final Payment Status Cannot be Provided to Multiple Invoices."
        else:
            if result['Invoice Status'].nunique() > 1:
                if result['Invoice Status'].str.contains('Paid', case=False, na=False).any():
                    text = f"Payment Status for Invoice: {result['Invoice Number'].unique()[0]} is: Partially Paid."
                else:
                    text = f"Payment Status for Invoice: {result['Invoice Number'].unique()[0]} is: Still In Process."
            else:
                pay = result['Invoice Status'].unique()[0]
                if pay.lower() == 'paid':
                    text = f"Payment Status for Invoice: {result['Invoice Number'].unique()[0]} is: Fully Paid."
                else:
                    text = f"Payment Status for Invoice: {result['Invoice Number'].unique()[0]} is: Still In Process."
        return result.sort_values(by="Invoice Due Date", ascending=False), text
    else:
        # If no PO number is not found in f0411, then fall back to f4311 table
        query_f4311 = """
            SELECT
            PDCO AS "Company",
            PDDCTO AS "PO Type",
            PDDOCO AS "PO Number",
                CASE
                    WHEN PDLTTR = 220 AND PDNXTR = 240 THEN 'Open: Pending First Approval'
                    WHEN PDLTTR = 240 AND PDNXTR = 240 THEN 'Open: Approval Route'
                    WHEN PDLTTR = 240 AND PDNXTR = 280 THEN 'Open: Fully Approved'
                    WHEN PDLTTR = 280 AND PDNXTR = 400 THEN 'Open: Order Printed'
                    WHEN PDLTTR = 380 AND PDNXTR = 400 THEN 'Open: Printed OK Type'
                    WHEN PDLTTR = 400 AND PDNXTR = 400 THEN 'Open: Partially Received Order'
                    WHEN PDLTTR = 999 AND PDNXTR = 400 THEN 'Reopened: Reversed Order'
                    WHEN PDLTTR = 980 AND PDNXTR = 999 THEN 'Order Canceled'
                    WHEN PDLTTR = 400 AND PDNXTR = 999 THEN 'Order Fully Received'
                    ELSE 'Unknown Status'
                END AS "Invoice Status"
            FROM world_production.world.F4311
            WHERE PDDOCO LIKE %s;
        """
        params = ('%' + po_number + '%')
        result_po = sf_conn.execute_query(query_f4311, params)
        if result_po:
            # Initialize an empty set to track seen tuples
            seen = set()
            unique_result_po = [item for item in result_po if not (item in seen or seen.add(item))]
            if len(unique_result_po) > 1:
                df = pd.DataFrame(
                    unique_result_po,
                    columns=['Company', 'PO Type', 'PO Number','Invoice Status']
                )
                return df, ''
            else:
                company, order_type, _ , status= unique_result_po[0]
                return pd.DataFrame(), f"PO Number: {po_number} from Company: {company} with Order Type: {order_type} has status: {status}."
        else:
            return pd.DataFrame(), f"PO Number: {po_number} is not found."

def get_supplier_name_status(supplier_name, supp_po_number=None):
    """
    Fetches the supplier information from the Snowflake database based on the supplier name.

    Args:
        supplier_name (str): The name of the supplier to search for in the database.

    Returns:
        pd.DataFrame: A Pandas DataFrame containing the supplier's invoice and payment status.
        str: A message indicating no record found if the query returns no results.
    """
    # Initialize Snowflake connection using an existing connection method
    sf_conn = get_snowflake_connection()
    supp_query = """
        SELECT *
        FROM (
            SELECT 
                F0411.RPVINV AS "Invoice Number",
                F0411.RPAN8 AS "Supplier Code",
                COALESCE(SUPPLIER_NAME.ABALPH, 'Unknown') AS "Supplier Name",
                COALESCE(COMPANY_NAME.ABALPH, 'Unknown') AS "Company Name",
                F0411.RPDDJ AS "Invoice Due Date",
                CASE
                    WHEN F0411.RPPST = 'P' THEN 'Paid'
                    WHEN F0411.RPPST = 'A' THEN 'Approved for payment'
                    WHEN F0411.RPPST = '#' THEN 'In payment process'
                    ELSE 'Unknown status'
                END AS "Invoice Status",
                F0411.RPPO AS "PO Number"
            FROM WORLD_PRODUCTION.WORLD.F0411
            LEFT JOIN WORLD_PRODUCTION.WORLD.F0101 AS SUPPLIER_NAME 
                ON SUPPLIER_NAME.ABAN8 = F0411.RPAN8
            LEFT JOIN WORLD_PRODUCTION.WORLD.F0101 AS COMPANY_NAME 
                ON LPAD(CAST(COMPANY_NAME.ABAN8 AS VARCHAR), 5, '0') = F0411.RPCO
            WHERE SUPPLIER_NAME.ABALPH ILIKE %s
                AND F0411.RPDDJ >= DATEADD(MONTH, -6, CURRENT_DATE())
                AND (%s = '' OR RPPO ILIKE %s)
                
            UNION
            
            SELECT 
                F0411.RPVINV AS "Invoice Number",
                F0411.RPAN8 AS "Supplier Code",
                COALESCE(SUPPLIER_NAME.ABALPH, 'Unknown') AS "Supplier Name",
                COALESCE(COMPANY_NAME.ABALPH, 'Unknown') AS "Company Name",
                F0411.RPDDJ AS "Invoice Due Date",
                CASE
                    WHEN F0411.RPPST = 'P' THEN 'Paid'
                    WHEN F0411.RPPST = 'A' THEN 'Approved for payment'
                    WHEN F0411.RPPST = '#' THEN 'In payment process'
                    ELSE 'Unknown status'
                END AS "Invoice Status",
                F0411.RPPO AS "PO Number"
            FROM E1_PRODUCTION.E1.F0411
            LEFT JOIN E1_PRODUCTION.E1.F0101 AS SUPPLIER_NAME 
                ON SUPPLIER_NAME.ABAN8 = F0411.RPAN8
            LEFT JOIN E1_PRODUCTION.E1.F0101 AS COMPANY_NAME 
                ON LPAD(CAST(COMPANY_NAME.ABAN8 AS VARCHAR), 5, '0') = F0411.RPCO
            WHERE SUPPLIER_NAME.ABALPH ILIKE %s
                AND F0411.RPDDJ >= DATEADD(MONTH, -6, CURRENT_DATE())
                AND (%s = '' OR RPPO ILIKE %s)
        ) AS combined_results
        ORDER BY "Invoice Number", "Invoice Due Date" DESC;
    """

    # Clean the supplier name to handle spaces and convert it to upper case for case-insensitive matching
    supplier_name_clean = supplier_name.replace(' ', '%')
    supplier_name_param = '%' + supplier_name_clean.upper() + '%'
    # Handle the purchase order filter: if supp_po_number is empty, use an empty string
    po_param = supp_po_number or ''
    po_ilike_param = '%' + (supp_po_number or '') + '%'

    # Construct the parameter tuple for the union query (six placeholders)
    params = (
        supplier_name_param,  # For first query supplier name filter
        po_param,             # For first query PO empty check
        po_ilike_param,       # For first query PO ILIKE comparison
        supplier_name_param,  # For second query supplier name filter
        po_param,             # For second query PO empty check
        po_ilike_param        # For second query PO ILIKE comparison
    )

    # Execute the query and return the result as a Pandas DataFrame
    result_supp_df = sf_conn.import_df_from_SF_query(supp_query, params)
    # Check if more than one record is found for the supplier
    if result_supp_df.shape[0] > 1:
        # Return the DataFrame if multiple records are found for the supplier
        return result_supp_df.sort_values(by="Invoice Due Date", ascending=False)
    else:
        # If no records found or only one, return a message indicating no records found
        return f"No Record is found with this supplier name: {supplier_name}"

def get_company_name_status(company_name):
    """
    Fetches the company information from the Snowflake database based on the company name.

    Args:
        company_name (str): The name of the company to search for in the database.

    Returns:
        pd.DataFrame: A Pandas DataFrame containing the company's invoice and payment status.
        str: A message indicating no record found if the query returns no results.
    """
    # Initialize Snowflake connection using an existing connection method
    sf_conn = get_snowflake_connection()
    # SQL query to fetch company invoice details and status
    supp_query = """
    SELECT 
    F0411.RPCO AS "Company Code", 
    COALESCE(COMPANY_NAME.ABALPH, 'Unknown') AS "Company Name",
    
    F0411.RPVINV AS "Invoice Number",
    F0411.RPDDJ AS "Invoice Due Date",

        CASE
            WHEN F0411.RPPST = 'P' THEN 'Paid'
            WHEN F0411.RPPST = 'A' THEN 'Approved for payment'
            WHEN F0411.RPPST = '#' THEN 'In payment process'
            ELSE 'Unknown status'
        END AS "Invoice Status",
        F0411.RPPO AS "PO Number"
    
    FROM WORLD_PRODUCTION.WORLD.F0411

    LEFT JOIN WORLD_PRODUCTION.WORLD.F0101 AS COMPANY_NAME 
        ON LPAD(CAST(COMPANY_NAME.ABAN8 AS VARCHAR), 5, '0') = F0411.RPCO
        
    WHERE COMPANY_NAME.ABALPH ILIKE %s
        AND F0411.RPDDJ >= DATEADD(MONTH, -6, CURRENT_DATE())
    ORDER BY F0411.RPVINV, F0411.RPDDJ DESC;
    """

    # Clean the company name to handle spaces and convert it to upper case for case-insensitive matching
    company_name = company_name.replace(' ', '%')
    params = ('%' + company_name.upper() + '%')

    # Execute the query and return the result as a Pandas DataFrame
    result_comp_df = sf_conn.import_df_from_SF_query(supp_query, params)
    # Check if more than one record is found for the company
    if result_comp_df.shape[0] > 1:
        # Return the DataFrame if multiple records are found for the company
        return result_comp_df.sort_values(by="Invoice Due Date", ascending=False)
    else:
        # If no records found or only one, return a message indicating no records found
        return f"No Record is found with this company name: {company_name.replace('%', ' ')}"
    
if __name__ == "__main__":
    # Initialize session state variables for input fields and dynamic multi-invoice list.
    for key in [
        "invoice_number", "supplier_code", "po_number", "supplier_name", 
        "supp_po_number", "search_type", "invoice_search_type", "multi_invoices"
    ]:
        if key not in st.session_state:
            st.session_state[key] = ''
    
    if "result_df" not in st.session_state:
        st.session_state["result_df"] = None

    # Main app title
    st.title("Invoice Status Checker")

    # Two main buttons for selecting the search type.
    col1, col2 = st.columns(2)
    with col1:
        if st.button("Code Based Search"):
            st.session_state.search_type = 'code'
    with col2:
        if st.button("Supplier Name Based Search"):
            st.session_state.search_type = 'name'

    # Display input options based on search type.
    if st.session_state.search_type == 'code':
        st.subheader("Code Based Search")
        # Add a radio button to select between single and multi invoice search modes.
        st.session_state.invoice_search_type = st.radio(
            "Select Invoice Search Type",
            options=['Single Invoice Status', 'Multi Invoice Status'],
            key="invoice_search_type_radio"
        )

        if st.session_state.invoice_search_type == 'Single Invoice Status':
            # Fields for single-invoice search.
            st.session_state.invoice_number = st.text_input(
                "Enter Invoice Number:",
                placeholder="Ex. 1234",
                value=st.session_state.invoice_number
            )
            st.session_state.po_number = st.text_input(
                "Enter PO Number:",
                placeholder="Ex. 9876",
                value=st.session_state.po_number
            )
            st.session_state.supplier_code = st.text_input(
                "Enter Supplier Code:",
                placeholder="Ex. 5678",
                value=st.session_state.supplier_code
            )
        elif st.session_state.invoice_search_type == 'Multi Invoice Status':
            # Single input field for comma separated invoice numbers.
            st.session_state.multi_invoices = st.text_input(
                "Enter Invoice Numbers (comma separated):",
                placeholder="Ex. 1234, 5678, 9012",
                value=st.session_state.multi_invoices
            )
            # Optionally include PO Number and Supplier Code for multi-invoice search.
            st.session_state.po_number = st.text_input(
                "Enter PO Number (Optional):",
                placeholder="Ex. 9876",
                value=st.session_state.po_number
            )
            st.session_state.supplier_code = st.text_input(
                "Enter Supplier Code (Optional):",
                placeholder="Ex. 5678",
                value=st.session_state.supplier_code
            )
    elif st.session_state.search_type == 'name':
        st.subheader("Supplier Name Based Search")
        st.session_state.supplier_name = st.text_input(
            "Enter Supplier Name:",
            placeholder='Ex. gildan de sula',
            value=st.session_state.supplier_name
        )
        st.session_state.supp_po_number = st.text_input(
            "Enter PO Number (Optional):",
            placeholder='Optional',
            value=st.session_state.supp_po_number
        )
    else:
        st.write("Please select a search type above to display the corresponding input fields.")

    # Action to check invoice status.
    if st.session_state.search_type in ['code', 'name']:
        if st.button("Check Invoice Status"):
            if st.session_state.search_type == 'code':
                if st.session_state.invoice_search_type == 'Single Invoice Status':
                    # Validation: require at least one field to be filled.
                    if (st.session_state.invoice_number.strip() == '' and
                        st.session_state.supplier_code.strip() == '' and
                        st.session_state.po_number.strip() == ''):
                        st.warning("Please fill up at least one field")
                    else:
                        with st.spinner("Processing Invoice Based Search...", show_time=True):
                            df, status = get_invoice_status(
                                st.session_state.invoice_number,
                                st.session_state.supplier_code,
                                st.session_state.po_number
                            )
                            st.session_state.result_df = df
                        if not df.empty and len(status) != 0:
                            st.write(status + " Here are the details: ")
                            st.dataframe(st.session_state.result_df)
                        elif df.empty and len(status) != 0:
                            st.write(status)
                        elif not df.empty and len(status) == 0:
                            st.write(st.session_state.result_df)
                elif st.session_state.invoice_search_type == 'Multi Invoice Status':
                    # Process comma-separated invoice input.
                    invoice_str = st.session_state.multi_invoices.strip()
                    if invoice_str == "":
                        st.warning("Please enter at least one Invoice Number (comma separated).")
                    else:
                        invoices = [inv.strip() for inv in invoice_str.split(",") if inv.strip()]
                        with st.spinner("Processing Multiple Invoice Based Search...", show_time=True):
                            df, status = get_invoice_status(
                                invoices,
                                st.session_state.supplier_code,
                                st.session_state.po_number
                            )
                            st.session_state.result_df = df
                        if not df.empty and len(status) != 0:
                            st.write(status + " Here are the details: ")
                            st.dataframe(st.session_state.result_df)
                        elif df.empty and len(status) != 0:
                            st.write(status)
                        elif not df.empty and len(status) == 0:
                            st.write(st.session_state.result_df)
            elif st.session_state.search_type == 'name':
                supplier_name = st.session_state.supplier_name.strip()
                if not supplier_name:
                    st.warning("Please enter a Supplier Name for the search.")
                else:
                    with st.spinner("Processing Supplier Name Based Search...", show_time=True):
                        status = get_supplier_name_status(supplier_name, st.session_state.supp_po_number)
                        st.session_state.result_df = status
                    if isinstance(status, str):
                        st.write(f"Status: {status}")
                    elif isinstance(status, pd.DataFrame):
                        st.dataframe(st.session_state.result_df)
                    else:
                        st.write(json.dumps(status))

    # Optional filtering section (only for results from code-based search).
    if (st.session_state.search_type == 'code' and 
        st.session_state.result_df is not None and 
        not st.session_state.result_df.empty):
            st.subheader("Filter Results By Company")
            filter_active = st.checkbox("Filter", key="filter_checkbox")
            if filter_active:
                companies = st.session_state.result_df["Company Name"].unique().tolist()
                selected_companies = st.multiselect("Choose Company Name", companies, key="company_multiselect")
                if selected_companies:
                    filtered_df = st.session_state.result_df[st.session_state.result_df['Company Name'].isin(selected_companies)]
                    st.dataframe(filtered_df)
    if (st.session_state.result_df is not None and 
        not st.session_state.result_df.empty):
        if st.button("Refresh App"):
            for key in list(st.session_state.keys()):
                del st.session_state[key]
            st.rerun()