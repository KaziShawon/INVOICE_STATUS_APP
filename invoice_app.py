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

# Function to get invoice status based on user input
def get_invoice_status(invoice_number=None, supplier_code = None, po_number=None):
    # Initialize Snowflake connection
    sf_conn = get_snowflake_connection()

    # SQL query to fetch invoice status, now including Supplier Code (RPAN8)
    query_f0411 = """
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
        AND F0411.RPVINV LIKE %s

        ORDER BY F0411.RPVINV, F0411.RPDDJ DESC;
        """

    # Define the parameters 
    params = (
        '%' + po_number + '%',
        '%' + (supplier_code or '') + '%',
        '%' + (invoice_number or '') + '%'
    )

    # Execute query with parameters to prevent SQL injection
    result = sf_conn.import_df_from_SF_query(query_f0411, params)
    
    # ---------------------------------- String and DF response -----------------------------
    # if result:
        # # If invoice is found, return the status and PO number
        # if len(result) > 1:
        #     df = pd.DataFrame(
        #         result,
        #         columns=[
        #             'Company', 'Invoice Number', 'Supplier Code',
        #             'Supplier Name', 'Company Name', 'Invoice Due Date',
        #             'Invoice Status', 'PO Number'
        #         ]
        #     )
        #     return df
        # else:
        #     company, inv_number, sup_code, sup_name, comp_name, due_date, status, po_number = result[0]
        #     return f"Invoice Number: {inv_number} from Company: {company} (Supplier Code: {sup_code}) is currently {status}. PO Number: {po_number}"
    # ------------------------------------------------------------------------------------------------------------------
    # ----------------------------------------- Just DF Response -------------------------------------------------------
    if result.shape[0] > 0:
        if result['Invoice Number'].nunique() > 1:
            text = f"Final Payment Status Cannot be Provided to Multiple Invoices."
        else:
            if result['Invoice Status'].nunique() > 1:
                if result['Invoice Status'].str.contains('Paid', case=False, na=False).any():
                    text = f"Payment Status for Invoice: {result['Invoice Number'].unique()[0]} is: Paritially Paid."
                else:
                    text = f"Payment Status for Invoice: {result['Invoice Number'].unique()[0]} is: Still In Process."
            else:
                pay = result['Invoice Status'].unique()[0]
                if pay.lower() == 'paid':
                    text = f"Payment Status for Invoice: {result['Invoice Number'].unique()[0]} is: Fully Paid."
                else:
                    text = f"Payment Status for Invoice: {result['Invoice Number'].unique()[0]} is: Still In Process."
        return result, text
     
    else:
        # If no invoice is found, consider the PO number query
        if invoice_number:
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
        else:
            return pd.DataFrame(), f"No Record is found with this PO Number: {po_number}"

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
    # SQL query to fetch supplier invoice details and status
    supp_query = """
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

    ORDER BY F0411.RPVINV, F0411.RPDDJ DESC;
    """

    # Clean the supplier name to handle spaces and convert it to upper case for case-insensitive matching
    supplier_name = supplier_name.replace(' ', '%')
    params = ('%' + supplier_name.upper() + '%', supp_po_number or '', '%' + (supp_po_number or '') + '%')

    # Execute the query and return the result as a Pandas DataFrame
    result_supp_df = sf_conn.import_df_from_SF_query(supp_query, params)
    # Check if more than one record is found for the supplier
    if result_supp_df.shape[0] > 1:
        # Return the DataFrame if multiple records are found for the supplier
        return result_supp_df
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
        return result_comp_df
    else:
        # If no records found or only one, return a message indicating no records found
        return f"No Record is found with this company name: {company_name}"
    
if __name__ == "__main__":
    # Initialize session state variables for input fields
    for key in ["invoice_number", "supplier_code", "po_number", "supplier_name", "supp_po_number", "search_type"]:
        if key not in st.session_state:
            st.session_state[key] = ''
    
    if "result_df" not in st.session_state:
        st.session_state["result_df"] = None

    # -------------- Intialize button session for avoiding streamlit nested issue --------------
    # Initialize session state for buttons if not already present
    # for key in ["code_based_search", "name_based_search", "check_invoice_status"]:
    #     if key not in st.session_state:
    #         st.session_state[key] = False

    # Streamlit app interface
    st.title("Invoice Status Checker")

    # Two buttons for selecting the search type
    col1, col2 = st.columns(2)
    with col1:
        if st.button("Code Based Search", key="code_based_search"):
            st.session_state.search_type = 'code'
    with col2:
        if st.button("Supplier Name Based Search", key="name_based_search"):
            st.session_state.search_type = 'name'

    # Conditional rendering of input fields based on search type selection
    if st.session_state.search_type == 'code':
        st.subheader("Code Based Search")
        # User input for PO Number (optional)
        st.session_state.po_number = st.text_input(
            "Enter PO Number:",
            placeholder="Ex. 9876",
            value=st.session_state.po_number
        )

        # User input for supplier code (optional)
        st.session_state.supplier_code = st.text_input(
            "Enter Supplier Code:",
            placeholder="Ex. 5678",
            value=st.session_state.supplier_code
        )
        # User input for invoice number (mandatory)
        st.session_state.invoice_number = st.text_input(
            "Enter Invoice Number:",
            placeholder="Ex. 1234",
            value=st.session_state.invoice_number
        )

    elif st.session_state.search_type == 'name':
        st.subheader("Supplier Name Based Search")
        # User input for Supplier Name (optional)
        st.session_state.supplier_name = st.text_input(
            "Enter Supplier Name:",
            placeholder='Ex. gildan de sula',
            value=st.session_state.supplier_name
        )
        st.session_state.supp_po_number = st.text_input(
            "Enter PO Number:",
            placeholder='Optional',
            value=st.session_state.supp_po_number
        )
    else:
        st.write("Please select a search type above to display the corresponding input fields.")

    # Button to check status, displayed only when a search type is selected
    if st.session_state.search_type in ['code', 'name']:
        if st.button("Check Invoice Status", key="check_invoice_status"):
            if st.session_state.search_type == 'code':
                if (st.session_state.invoice_number.strip() == '' and
                    st.session_state.supplier_code.strip() == '' and
                    st.session_state.po_number.strip() == ''):
                        st.warning("Please Fill up at least one filed")
                else:
                    with st.spinner("Processing Invoice Based Search...", show_time=True):
                        df, status = get_invoice_status(
                            st.session_state.invoice_number,
                            st.session_state.supplier_code,
                            st.session_state.po_number
                        )
                        st.session_state.result_df = df.sort_values(by="Invoice Due Date", ascending=False)
                    if not df.empty and len(status) != 0:
                        st.write(status + " Here is the details: ")
                        st.dataframe(df)
                    elif df.empty and len(status) != 0:
                        st.write(status)
                    elif not df.empty and len(status) == 0:
                        st.write(df)
            elif st.session_state.search_type == 'name':
                supplier_name = st.session_state.supplier_name.strip()
                # Enforce that only one field is provided
                if not supplier_name:
                    st.warning("Please enter a Supplier Name for the search.")
                else:
                    with st.spinner("Processing Supplier Name Based Search...", show_time=True):
                        status = get_supplier_name_status(supplier_name, st.session_state.supp_po_number)
                    if isinstance(status, str):
                        st.write(f"Status: {status}")
                    elif isinstance(status, pd.DataFrame):
                        st.dataframe(status)
                    else:
                        st.write(json.dumps(status))

    # Filtering section - this will only be displayed if a dataframe is available in session state
    if st.session_state.result_df is not None and not st.session_state.result_df.empty:
        st.subheader("Filter Results By Company")
        # Checkbox to activate filtering, with a unique key for persistence
        filter_active = st.checkbox("Filter", key="filter_checkbox")
        if filter_active:
            # Get unique company names from the stored dataframe
            companies = st.session_state.result_df["Company Name"].unique().tolist()
            # Multiselect for choosing companies, with its own key
            selected_companies = st.multiselect("Choose Company Name", companies, key="company_multiselect")
            # Apply filtering if the user selects any companies
            if selected_companies:
                filtered_df = st.session_state.result_df[st.session_state.result_df['Company Name'].isin(selected_companies)]
                st.dataframe(filtered_df)