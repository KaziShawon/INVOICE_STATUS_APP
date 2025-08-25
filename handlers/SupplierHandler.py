import pandas as pd

class SupplierHandler:
    def __init__(self, sf_conn, query_builder):
        self.sf_conn = sf_conn
        self.query_builder = query_builder
        self.world_company_codes = [
                '00042', '00043', '00053', '00054', '00055', '00056', '00057', '00058', '00067',
                '00076', '00092', '00093', '00654', '00656', '00657', '00970', '00971', '00974',
                '00978', '00979', '00980', '00981', '00983', '00987', '00994', '00995', '00996',
                '00997', '75000', '85000'
            ]
        self.e1_company_codes = ['00195', '00384', '00403']

    def get_supplier_name_status(self, supplier_name, supp_po_number=None):
        query, params = self.query_builder.invoice_supplier_query(self.world_company_codes, self.e1_company_codes, supplier_name, supp_po_number)
        result = self.sf_conn.import_df_from_SF_query(query, params)
        if result.shape[0] > 0:
            return result.sort_values(by="Invoice Due Date", ascending=False, ignore_index=True),\
                    f"The Invoice Status of Supplier {supplier_name}"
        else:
            return pd.DataFrame(), f"No record found for supplier: {supplier_name}"