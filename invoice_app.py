import os
import sys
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
def get_invoice_status(invoice_number, supplier_code):
    # Initialize Snowflake connection
    sf_conn = get_snowflake_connection()

    # SQL query to fetch invoice status, now including Supplier Code (RPAN8)
    query = """
    SELECT RPCO AS "Company", RPVINV AS "Invoice Number", RPAN8 AS "Supplier_Code", RPDDJ AS "Invoice Due Date", 
           CASE 
               WHEN RPPST = 'P' THEN 'Paid' 
               WHEN RPPST = 'A' THEN 'Approved for payment'
               WHEN RPPST = '#' THEN 'In payment process' 
               ELSE 'Unknown status' 
           END AS "Invoice Status",
           RPPO AS "PO Number"
    FROM WORLD_PRODUCTION.WORLD.F0411 
    WHERE RPVINV LIKE %s AND RPAN8 = %s
    """
    
    # Define the parameters
    params = ('%' + invoice_number + '%', supplier_code)

    # Execute query with parameters to prevent SQL injection
    result = sf_conn.execute_query(query, params)

    if result:
        # If invoice is found, return the status and PO number
        company, inv_number, sup_code, due_date, status, po_number = result[0]
        return f"Invoice Number: {inv_number} from Company: {company} (Supplier Code: {sup_code}) is currently {status}. PO Number: {po_number}."
    else:
        # If no invoice is found
        return "No invoice found for the provided number and supplier code."

# Streamlit app interface
st.title("Invoice Status Checker")

# User input for invoice number
invoice_number = st.text_input("Enter Invoice Number: ")

# User input for supplier code
supplier_code = st.text_input("Enter Supplier Code (RPAN8): ")

# Button to check status
if st.button("Check Status"):
    if invoice_number:
        status = get_invoice_status(invoice_number, supplier_code)
        st.write(f"Status: {status}")
    else:
        st.write("Please enter both an invoice number and a supplier code.")