import pandas as pd

class SupplierHandler:
    def __init__(self, sf_conn, query_builder):
        self.sf_conn = sf_conn
        self.query_builder = query_builder

    def get_supplier_name_status(self, supplier_name, supp_po_number=None):
        query, params = self.query_builder.invoice_supplier_query(supplier_name, supp_po_number)
        result = self.sf_conn.import_df_from_SF_query(query, params)
        if result.shape[0] > 0:
            return result.sort_values(by="Invoice Due Date", ascending=False, ignore_index=True)
        else:
            return f"No record found for supplier: {supplier_name}"