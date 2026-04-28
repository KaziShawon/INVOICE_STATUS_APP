import pandas as pd
from typing import Any
from dataclasses import dataclass
from datetime import date, timedelta

# Immutable class to hold constant invoice statuses
@dataclass(frozen=True)
class InvoiceStatus:
    """Immutable class to hold constant invoice statuses."""
    FULLY_PAID: str = 'paid'
    PARTIALLY_PAID_KEYWORD: str = 'paid'  # used for fuzzy matching paid status

class StatusTextGenerator:
    """Helper class to generate human-readable payment status messages."""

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
        company, order_type, po_number, _, _, status = po_record
        return f"PO Number: {po_number} from Company: {company} with Order Type: {order_type} has status: {status}."

class InvoiceHandler:
    def __init__(self, sf_conn, query_builder, is_montreal=False, is_admin=False):
        self.sf_conn = sf_conn
        self.query_builder = query_builder
        self.is_montreal = is_montreal
        self.is_admin = is_admin
        self.world_company_codes = [
                '00042', '00043', '00053', '00054', '00055', '00056', '00057', '00058', '00067',
                '00076', '00092', '00093', '00654', '00656', '00657', '00970', '00971', '00974',
                '00978', '00979', '00980', '00981', '00983', '00987', '00994', '00995', '00996',
                '00997', '75000', '85000'
            ]
        
        if self.is_montreal:
            self.e1_company_codes = ['00110', '00715']
        elif self.is_admin:
            self.e1_company_codes = ['00195', '00384', '00403', '00110', '00715']
        else:
            self.e1_company_codes = ['00195', '00384', '00403']

    def get_invoice_status(
        self,
        invoice_numbers: list[str] | None = None,
        supplier_code: list[str] | None = None,
        po_number: list[str] | None = None,
        partial_match: bool = True
    ) -> tuple[pd.DataFrame, str, bool]:
        """
        Get invoice status with supplier email information.
        
        Args:
            invoice_numbers: List of invoice numbers (partial match supported)
            supplier_code: List of supplier codes (exact match)
            po_number: List of PO numbers (partial match supported)
            partial_match: Flag for PO lookup matching
            
        Returns:
            tuple: (DataFrame with 'Supplier Emails' column, status message, is_po_lookup flag)
        """
        # Attempt to fetch invoice data from F0411
        df, email_df = self._fetch_f0411(invoice_numbers, supplier_code, po_number)
        if not df.empty:
            summary, message = self._process_invoice_df(df)
            summary_with_emails = self._merge_supplier_emails(summary, email_df)
            return summary_with_emails, message, False

        # If invoice data is not available, attempt PO lookup
        if po_number and not self.is_montreal:
            return self._handle_po_lookup(po_number, partial_match)

        # Return appropriate message if no records found
        return pd.DataFrame(), self._no_record_message(invoice_numbers, supplier_code), True
    
    def _fetch_f0411(
        self,
        invoice_numbers: list[str] | None = None,
        supplier_codes: list[str] | None = None,
        po_numbers: list[str] | None = None
    ) -> tuple[pd.DataFrame, pd.DataFrame]:
        """
        Fetch invoice data and supplier emails.
        
        Returns:
            tuple: (invoice_df, email_df)
        """
        query, params = self.query_builder.invoice_f0411_query(
            self.world_company_codes,
            self.e1_company_codes,
            invoice_numbers,
            supplier_codes,
            po_numbers
        )

        invoice_df = self.sf_conn.import_df_from_SF_query(query, params)

        # Fetch expected payment dates for null Payment Date rows
        null_payment_mask = invoice_df['Payment Date'].isna()
        if (
            (not invoice_df.empty) and 
            (not self.is_montreal) and # Skip suggesting payment date for montreal tests
            ('Payment Date' in invoice_df.columns) and 
            null_payment_mask.any()
        ):
            
            vouchers_with_null_payment = invoice_df.loc[null_payment_mask, 'Voucher'].dropna().unique().tolist()
            expected_payment_df = self._fetch_expected_payment(vouchers_with_null_payment)

            if not expected_payment_df.empty:        
                # Update invoice_df with new payment dates
                invoice_df = invoice_df.merge(
                    expected_payment_df,
                    on='Voucher',
                    how='left',
                    suffixes=('', '_new')
                )
                
                # Fill null Payment Date with newly fetched values
                invoice_df['Payment Date'] = invoice_df['Payment Date'].fillna(invoice_df['Payment Date_new'])
                
                # Drop temporary column
                invoice_df.drop(columns=['Payment Date_new'], inplace=True, errors='ignore')
        
        # Fetch emails for suppliers in results
        email_df = pd.DataFrame()
        if not invoice_df.empty and 'Supplier Code' in invoice_df.columns:
            supplier_codes_list = invoice_df['Supplier Code'].dropna().unique().tolist()
            if supplier_codes_list:
                email_df = self._fetch_supplier_emails(supplier_codes_list)
        
        return invoice_df, email_df
    
    def _fetch_supplier_emails(self, supplier_codes: list, use_f4311=False) -> pd.DataFrame:
        """
        Fetch email addresses for given supplier codes.
        
        Args:
            supplier_codes: List of supplier codes
            
        Returns:
            DataFrame with columns: Supplier Code, Supplier Name, ID Line Number, 
                                   Email Address, Type Code
        """
        if not supplier_codes:
            return pd.DataFrame()
        
        query, params = self.query_builder.supplier_emails_query(supplier_codes, use_f4311)
        if not query:
            return pd.DataFrame()
        
        return self.sf_conn.import_df_from_SF_query(query, params)
    
    def _merge_supplier_emails(
        self,
        invoice_df: pd.DataFrame,
        email_df: pd.DataFrame
    ) -> pd.DataFrame:
        """
        Merge supplier email information into invoice dataframe.
        
        Args:
            invoice_df: DataFrame containing invoice records
            email_df: DataFrame containing email records
            
        Returns:
            DataFrame with 'Supplier Emails' column (comma-separated emails)
        """
        if invoice_df.empty or 'Supplier Code' not in invoice_df.columns:
            return invoice_df
        
        if email_df.empty or 'Email Address' not in email_df.columns:
            invoice_df['Supplier Emails'] = None
            return invoice_df
        
        # Aggregate emails per supplier (comma-separated)
        email_agg = (
            email_df.groupby('Supplier Code')['Email Address']
            .apply(lambda x: ', '.join(x.dropna().unique()))
            .reset_index()
            .rename(columns={'Email Address': 'Supplier Emails'})
        )
        
        # Merge emails into invoice dataframe
        result_df = invoice_df.merge(
            email_agg,
            on='Supplier Code',
            how='left'
        )
        
        return result_df
    
    def _get_payment_date(self, next_thursday, reg_date, due_date, is_overdue):
        '''
        Robot Runs Every Wednesday to Process Invoices, Referred as rolling day.
        Finance Team Processes Invoices Every Thursday, Referred as cutoff day.
        Payment Date Provided to Vendor for the invoices in a week in Friday.
        Payment Date Always will be after the due date.

        Late GL Entry Logic:
        --------------------
            When GL date and Due Date sitautes in a week between the upcoming 
            and previous rolling dates.
        
        Enrollment Logic:
        -----------------
            When GL date is registered less than 7 days before the due date,
            the invoice is not run by robot in advance and will be paid the
            following Friday.
        
        Overdue Logic:
        --------------
            When the user request date (Current Date) is past the due date.

        Regular Logic:
        --------------
            When user request date (Current Date) is before the due date.
        
        
        Paremeters:
            - next_thursday: Datetime format of next thursday from the currentdate
            - reg_date: Datetime format of GL Date (Recorded Date)
            - due_date: Datetime format of Due Date
            - is_overdue: Boolean if Current Date past the due date
        '''

        DAYS_TO_NEXT_FRIDAY = {
            "Mon": 4, "Tue": 3, "Wed": 2, "Thu": 1, "Fri": 7, "Sat": 6, "Sun": 5,
        }

        next_rolling_day = next_thursday - timedelta(days=1) # Rolling Date is Wednseday
        prev_rolling_day = next_rolling_day - timedelta(days=7)

        if (prev_rolling_day < reg_date < next_rolling_day) and (prev_rolling_day < due_date < next_rolling_day):
            # Condition For Late GL Entry, When GL and Due date situates in a span of week.
            payment_date = next_rolling_day + timedelta(days=2) + timedelta(days=7)
            # It will be paid 1 week later of the upcoming Friday
            return payment_date
        
        if reg_date > (due_date - timedelta(days=7)):
            # Invoice not enrolled at least 1 week before due date.
            # Cannot be processed in current cycle even if the status is overdue.
            payment_date = next_rolling_day + timedelta(days=2) + timedelta(days=7)
            return payment_date

        if is_overdue:
            # Current Date is Past the Due Date
            if next_rolling_day >= due_date:
                # If the next rolling day after the due date
                payment_date = next_thursday + timedelta(days=1)
            else:
                # Due Date is after the next rolling day
                # Sanity Check - Logically overdue always
                # Before the Next Rolling Day (UNREACHABLE)
                payment_date = next_thursday + timedelta(days=1) + timedelta(days=7)
        
        else:
            # Regular Payment Day
            payment_date = next_thursday + timedelta(days=1)

        if payment_date <= due_date:
            # Sanity Check. Payment Date Cannot be before or on the due date
            # happens if request date before rolling date and due date is after
            # the rolling date
            return due_date + timedelta(days=DAYS_TO_NEXT_FRIDAY[due_date.strftime("%a")])

        return payment_date
    
    def _fetch_expected_payment(self, voucher_numbers: list[str]):
        """
        Fetch base information for vouchers with null payment dates.
        
        Args:
            voucher_numbers: List of voucher numbers to fetch payment dates for
            old_df: Original invoice dataframe for reference
            
        Returns:
            DataFrame with Voucher and Payment Date columns
        """
        query, params = self.query_builder.expected_payment_date_query(voucher_numbers)
        expected_payment_df = self.sf_conn.import_df_from_SF_query(query, params)

        # Return only necessary columns for update
        if expected_payment_df.empty:
            return pd.DataFrame(columns=["Voucher", "Payment Date"])
        
        expected_payment_df["Payment Date"] = expected_payment_df.apply(
            lambda row: self._get_payment_date(
                next_thursday = row["NEXT_THURSDAY"],
                reg_date      = row["REG_DATE"],
                due_date      = row["DUE_DATE"],
                is_overdue    = row["IS_OVERDUE"],
            ),
            axis=1,
        )

        return expected_payment_df[["VOUCHER", "Payment Date"]].rename(columns={"VOUCHER": "Voucher"})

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
              .agg({'Gross Amount': 'sum'})
              .sort_values('Invoice Due Date', ascending=False, ignore_index=True)
        )
        return summary, message

    def _handle_po_lookup(
        self,
        po_numbers: list[str],
        partial_match: bool = True
    ) -> tuple[pd.DataFrame, str, bool]:
        """Handle PO lookup when invoice is not found."""
        valid_po_numbers: list[int] = []

        for n in po_numbers:
            try:
                valid_po_numbers.append(int(n))
            except (TypeError, ValueError):
                continue

        if not valid_po_numbers:
            return pd.DataFrame(), f"No valid PO numbers found in {po_numbers}.", False

        query, params = self.query_builder.invoice_f4311_query(
            self.world_company_codes,
            self.e1_company_codes,
            valid_po_numbers,
            partial_match
        )
        records = self.sf_conn.execute_query(query, params) or []

        unique_records = list(dict.fromkeys(records))

        if not unique_records:
            return pd.DataFrame(), f"PO Number(s): {valid_po_numbers} is not found.", False

        if len(unique_records) >= 1:
            # Fetch emails for suppliers in results
            email_df = pd.DataFrame()

            f4311_df = pd.DataFrame(
                        unique_records,
                        columns=['Company', 'PO Type', 'PO Number', 'Supplier Code', 'PO Description', 'Invoice Status']
                    )
            
            if not f4311_df.empty and 'Supplier Code' in f4311_df.columns:
                supplier_codes_list = f4311_df['Supplier Code'].dropna().unique().tolist()
                if supplier_codes_list:
                    email_df = self._fetch_supplier_emails(supplier_codes_list, use_f4311=True)
                    f4311_df = self._merge_supplier_emails(f4311_df, email_df)
            
            if len(unique_records) == 1:
                return f4311_df, StatusTextGenerator.for_po(unique_records[0], valid_po_numbers), True
            
            return f4311_df, '', True

    def _no_record_message(
        self,
        invoice_numbers: list[str] | None = None,
        supplier_code: list[str] | None = None
    ) -> str:
        """Generate message when no records are found."""
        if invoice_numbers and not supplier_code:
            return f"There is no record with this invoice: {invoice_numbers}."
        if invoice_numbers and supplier_code:
            return f"There is no record with this invoice: {invoice_numbers} and supplier code: {supplier_code}."
        return "No valid invoice or PO criteria provided."