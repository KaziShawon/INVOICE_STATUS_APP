import pandas as pd
from typing import Any
from dataclasses import dataclass

# Immutable class to hold constant invoice statuses
@dataclass(frozen=True)
class InvoiceStatus:
    FULLY_PAID: str = 'paid'
    PARTIALLY_PAID_KEYWORD: str = 'paid'  # used for fuzzy matching paid status

# Helper class to generate human-readable payment status messages
class StatusTextGenerator:
    @staticmethod
    def for_invoices(
        unique_numbers: list[str],
        statuses: list[str]
    ) -> str:
        # Handle multiple invoices
        if len(unique_numbers) > 1:
            return "Payment Status For Multiple Invoices Is Shown Below"

        invoice = unique_numbers[0]
        status_set = set(statuses)

        # Mixed statuses: could be partially paid or still in process
        if len(status_set) > 1:
            if any(InvoiceStatus.PARTIALLY_PAID_KEYWORD in s.lower() for s in statuses):
                return f"Payment Status for the Invoice: {invoice} is: Partially Paid."
            return f"Payment Status for the Invoice: {invoice} is: Still In Process."

        # Single consistent status: either fully paid or still in process
        current_status = next(iter(status_set)).lower()
        if current_status == InvoiceStatus.FULLY_PAID:
            return f"Payment Status for the Invoice: {invoice} is: Fully Paid."
        return f"Payment Status for the Invoice: {invoice} is: Still In Process."

    @staticmethod
    def for_po(
        po_record: tuple[str, str, str, str],
        po_number: str
    ) -> str:
        # Return status message for a single PO record
        company, order_type, _, status = po_record
        return f"PO Number: {po_number} from Company: {company} with Order Type: {order_type} has status: {status}."

class InvoiceHandler:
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

    def get_invoice_status(
        self,
        invoice_numbers: list[str] | None = None,
        supplier_code: list[str] | None = None,
        po_number: list[str] | None = None,
        partial_match: bool = True
    ) -> tuple[pd.DataFrame, str, bool]:
        # Attempt to fetch invoice data from F0411
        df = self._fetch_f0411(invoice_numbers, supplier_code, po_number)
        if not df.empty:
            summary, message = self._process_invoice_df(df)
            return summary, message, False

        # If invoice data is not available, attempt PO lookup
        if po_number:
            return self._handle_po_lookup(po_number, partial_match)

        # Return appropriate message if no records found
        return pd.DataFrame(), self._no_record_message(invoice_numbers, supplier_code)
    
    def _fetch_f0411(
        self,
        invoice_numbers: list[str] | None = None,
        supplier_codes: list[str] | None = None,
        po_numbers: list[str] | None = None
    ) -> pd.DataFrame:
        # Build and run the F0411 query
        query, params = self.query_builder.invoice_f0411_query(
            self.world_company_codes,
            self.e1_company_codes,
            invoice_numbers,
            supplier_codes,
            po_numbers
        )
        return self.sf_conn.import_df_from_SF_query(query, params)

    def _process_invoice_df(
        self,
        df: pd.DataFrame
    ) -> tuple[pd.DataFrame, str]:
        # Extract unique invoice numbers and statuses
        nums = df['Invoice Number'].unique().tolist()
        statuses = df['Invoice Status'].tolist()
        message = StatusTextGenerator.for_invoices(nums, statuses)

        # Group and summarize invoice data (summing open/gross amounts)
        group_cols = [col for col in df.columns if col not in {'Open Amount', 'Gross Amount'}]
        summary = (
            df.groupby(group_cols, as_index=False, dropna=False)
              .agg({'Open Amount': 'sum', 'Gross Amount': 'sum'})
              .sort_values('Invoice Due Date', ascending=False, ignore_index=True)
        )
        return summary, message

    def _handle_po_lookup(
        self,
        po_numbers: list[str],
        partial_match: bool = True
    ) -> tuple[pd.DataFrame, str, bool]:
        # --- sanitize PO numbers: keep only those convertible to int ---
        valid_po_numbers: list[int] = []

        for n in po_numbers:
            try:
                valid_po_numbers.append(int(n))
            except (TypeError, ValueError):
                # drop anything not an integer-like string
                continue

        # nothing valid to look up?
        if not valid_po_numbers:
            return pd.DataFrame(), f"No valid PO numbers found in {po_numbers}.", False
        
        # Run PO-level query when invoice is not found
        query, params = self.query_builder.invoice_f4311_query(self.world_company_codes, self.e1_company_codes, valid_po_numbers, partial_match)
        records = self.sf_conn.execute_query(query, params) or []

        # Remove duplicates while maintaining order
        unique_records = list(dict.fromkeys(records))

        # Handle no records found
        if not unique_records:
            return pd.DataFrame(), f"PO Number(s): {valid_po_numbers} is not found.", False

        # Multiple records: return as DataFrame with empty message
        if len(unique_records) > 1:
            return (
                pd.DataFrame(
                    unique_records,
                    columns=['Company', 'PO Type', 'PO Number', 'PO Description', 'Invoice Status']
                ),
                '',
                True
            )

        # Single record: generate message for that PO
        return pd.DataFrame(), StatusTextGenerator.for_po(unique_records[0], valid_po_numbers), False

    def _no_record_message(
        self,
        invoice_numbers: list[str] | None = None,
        supplier_code: list[str] | None = None
    ) -> str:
        # Tailored message depending on which inputs were provided
        if invoice_numbers and not supplier_code:
            return f"There is no record with this invoice: {invoice_numbers}."
        if invoice_numbers and supplier_code:
            return f"There is no record with this invoice: {invoice_numbers} and supplier code: {supplier_code}."
        return "No valid invoice or PO criteria provided."