import pandas as pd

class InvoiceHandler:
    def __init__(self, sf_conn, query_builder):
        self.sf_conn = sf_conn
        self.query_builder = query_builder

    def get_invoice_status(self, invoice_numbers=None, supplier_code=None, po_number=None):
        query, params = self.query_builder.invoice_f0411_query(invoice_numbers, supplier_code, po_number)
        result = self.sf_conn.import_df_from_SF_query(query, params)
        
        if result.shape[0] > 0:
            cols = result.columns.tolist()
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
            
            group_cols = [col for col in result.columns if col not in ['Open Amount', 'Gross Amount', 'Payment Date']]
            return result.groupby(group_cols, as_index=False, dropna=False).agg({
                'Open Amount': 'sum',
                'Gross Amount': 'sum'
            }).sort_values(by="Invoice Due Date", ascending=False, ignore_index=True), text
        else:
            if po_number:
                query, params = self.query_builder.invoice_f4311_query(po_number)
                result_po = self.sf_conn.execute_query(query, params)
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
            elif invoice_numbers and (not supplier_code):
                return pd.DataFrame(), f"There is no record with this invoice: {invoice_numbers}."
            elif invoice_numbers and supplier_code:
                return pd.DataFrame(), f"There is no record with this invoice: {invoice_numbers} and supplier code: {supplier_code}"
            else:
                return pd.DataFrame(), f"There is no record with the code is provided."