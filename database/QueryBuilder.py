class QueryBuilder:

    @staticmethod
    def invoice_f0411_query(world_company_codes, e1_company_codes, invoice_numbers=None, supplier_codes=None, po_numbers=None):
        # Invoice number clause
        if invoice_numbers and isinstance(invoice_numbers, list) and len(invoice_numbers) > 0:
            invoice_patterns = []
            invoice_conditions = []
            for num in invoice_numbers:
                invoice_patterns.extend([f'%{num}%', f'{num}%', f'%{num}'])
                invoice_conditions.append("F0411.RPVINV LIKE ANY (%s, %s, %s)")
            invoice_clause = "AND (" + " OR ".join(invoice_conditions) + ")"
            invoice_params = invoice_patterns
        else:
            invoice_clause = "AND F0411.RPVINV LIKE %s"
            invoice_params = ['%' + (invoice_numbers or '') + '%']

        # PO number clause
        if po_numbers and isinstance(po_numbers, list) and len(po_numbers) > 0:
            po_patterns = []
            po_conditions = []
            for num in po_numbers:
                po_patterns.extend([f'%{num}%', f'{num}%', f'%{num}'])
                po_conditions.append("F0411.RPPO LIKE ANY (%s, %s, %s)")
            po_clause = "(" + " OR ".join(po_conditions) + ")"
            po_params = po_patterns
        else:
            po_clause = "F0411.RPPO LIKE %s"
            po_params = ['%' + (po_numbers or '') + '%']

        # Supplier code clause
        if supplier_codes and isinstance(supplier_codes, list):
            supplier_clause = "AND F0411.RPAN8 IN (" + ", ".join(["%s"] * len(supplier_codes)) + ")"
            supplier_params = supplier_codes
        else:
            supplier_clause = "AND F0411.RPAN8 LIKE %s"
            supplier_params = ['%' + (supplier_codes or '') + '%']

        base_query = """
                SELECT 
                    F0411.RPCO AS "Company", 
                    F0411.RPVINV AS "Invoice Number", 
                    F0411.RPAN8 AS "Supplier Code",
                    F0411.RPDOC AS "Voucher",
                    COALESCE(SUPPLIER_NAME.ABALPH, 'Unknown') AS "Supplier Name",
                    COALESCE(COMPANY_NAME.ABALPH, 'Unknown') AS "Gildan's Company Name",
                    CASE 
                        WHEN F0411.RPCRCD <> 'USD' THEN F0411.RPACR 
                        ELSE F0411.RPAG 
                    END AS "Gross Amount",
                    F0411.RPCRCD AS "Currency",
                    F0411.RPDDJ AS "Invoice Due Date",
                    CASE
                        WHEN F0411.RPPST = 'P' THEN 'Paid'
                        WHEN F0411.RPPST = 'A' THEN 'Approved for payment'
                        WHEN F0411.RPPST = '#' THEN 'In payment process'
                        ELSE 'Unknown status'
                    END AS "Invoice Status",
                    F0411.RPPO AS "PO Number",
                    PD.RMDMTJ AS "Payment Date",
                    F0411.RPDGJ AS "G/L Date"
                FROM {source}.F0411

                LEFT JOIN {source}.F0101 AS SUPPLIER_NAME 
                    ON F0411.RPAN8 = SUPPLIER_NAME.ABAN8

                LEFT JOIN {source}.F0101 AS COMPANY_NAME 
                    ON F0411.RPCO = LPAD(CAST(COMPANY_NAME.ABAN8 AS VARCHAR), 5, '0')

                LEFT JOIN (
                    SELECT 
                        F0413.RMPYID,
                        F0413.RMDMTJ,
                        F0414.RNDOC,
                        F0414.RNDCT,
                        F0414.RNSFX
                    FROM {source}.F0413 AS F0413
                    INNER JOIN {source}.F0414 AS F0414
                        ON F0414.RNPYID = F0413.RMPYID
                ) AS PD
                    ON F0411.RPDOC = PD.RNDOC
                    AND F0411.RPDCT = PD.RNDCT
                    AND F0411.RPSFX = PD.RNSFX

                WHERE
                    {po_clause}
                    {supplier_clause}
                    {invoice_clause}
                    {company_clause}
                    AND F0411.RPDDJ >= DATEADD(MONTH, -6, CURRENT_DATE())
                    AND NOT ENDSWITH(F0411.RPVINV, '-R')
                    AND (F0411.RPRMK <> 'RETENCION ISR' OR F0411.RPRMK IS NULL)
                    {world_check_filter}
        """
        
        # Base params for PO and supplier
        base_params = []
        base_params.extend(po_params)
        base_params.extend(supplier_params)
        
        # Prepare Clauses for World and E1 codes
        world_clause = "AND F0411.RPCO IN (" + ", ".join(["%s"]*len(world_company_codes)) + ")"
        e1_clause = "AND F0411.RPCO IN (" + ", ".join(["%s"]*len(e1_company_codes)) + ")"
        
        queries = []
        params = []

        # WORLD_PRODUCTION query block
        queries.append(base_query.format(
            source="WORLD_PRODUCTION.WORLD",
            supplier_clause=supplier_clause,
            invoice_clause=invoice_clause,
            po_clause=po_clause,
            company_clause=world_clause,
            world_check_filter=""
        ))
        params.extend(base_params + invoice_params + world_company_codes)

        # E1_PRODUCTION query block with NOT EXISTS instead of LEFT JOIN
        exclude195 = """
            AND NOT EXISTS (
                SELECT 1 
                FROM WORLD_PRODUCTION.WORLD.F0411 AS WORLD_CHECK
                WHERE F0411.RPCO = '00195'
                AND F0411.RPVINV = WORLD_CHECK.RPVINV
                AND WORLD_CHECK.RPCO = '75000'
                AND WORLD_CHECK.RPPST = 'P'
            )
            """
        queries.append(base_query.format(
            source="E1_PRODUCTION.E1",
            supplier_clause=supplier_clause,
            invoice_clause=invoice_clause,
            po_clause=po_clause,
            company_clause=e1_clause,
            world_check_filter=exclude195
        ))
        params.extend(base_params)
        params.extend(invoice_params)
        params.extend(e1_company_codes)

        final_query = " UNION ALL ".join(queries) + """
            ORDER BY "Invoice Due Date" DESC;
        """

        return final_query, params
    
    @staticmethod
    def supplier_emails_query(supplier_codes, use_f4311=False):
        """
        Query to extract email addresses for given supplier codes from both databases.
        
        Args:
            supplier_codes: List of supplier codes (integers)
            use_f4311: Boolean to determine if querying from F4311 table (default: False)
            
        Returns:
            tuple: (query string, parameters list)
        """
        if not supplier_codes or not isinstance(supplier_codes, list):
            return "", []
        
        supplier_placeholders = ", ".join(["%s"] * len(supplier_codes))
        
        if use_f4311:
            # Query from F4311 table
            query = f"""
                SELECT DISTINCT
                    F4311.PDAN8 AS "Supplier Code",
                    F0111.WWMLNM AS "Email Address",
                    F0101.ABALPH AS "Supplier Name"
                FROM WORLD_PRODUCTION.WORLD.F4311 AS F4311
                LEFT JOIN WORLD_PRODUCTION.WORLD.F0111 AS F0111
                    ON F4311.PDAN8 = F0111.WWAN8
                    AND F0111.WWTYC = '@'
                LEFT JOIN WORLD_PRODUCTION.WORLD.F0101 AS F0101
                    ON F4311.PDAN8 = F0101.ABAN8
                WHERE 
                    F4311.PDAN8 IN ({supplier_placeholders})
                
                UNION ALL

                SELECT DISTINCT
                    F4311.PDAN8 AS "Supplier Code",
                    F0111.WWMLNM AS "Email Address",
                    F0101.ABALPH AS "Supplier Name"
                FROM E1_PRODUCTION.E1.F4311 AS F4311
                LEFT JOIN E1_PRODUCTION.E1.F0111 AS F0111
                    ON F4311.PDAN8 = F0111.WWAN8
                    AND F0111.WWTYC = '@'
                LEFT JOIN E1_PRODUCTION.E1.F0101 AS F0101
                    ON F4311.PDAN8 = F0101.ABAN8
                WHERE 
                    F4311.PDAN8 IN ({supplier_placeholders})
       
                ORDER BY "Supplier Code"
            """
        else:
            # Query from F0111 table directly
            query = f"""
                SELECT DISTINCT
                    WORLD_F0111.WWAN8 AS "Supplier Code",
                    WORLD_F0101.ABALPH AS "Supplier Name",
                    WORLD_F0111.WWIDLN AS "ID Line Number",
                    WORLD_F0111.WWMLNM AS "Email Address",
                    WORLD_F0111.WWTYC AS "Type Code"
                FROM WORLD_PRODUCTION.WORLD.F0111 AS WORLD_F0111
                INNER JOIN WORLD_PRODUCTION.WORLD.F0101 AS WORLD_F0101
                    ON WORLD_F0111.WWAN8 = WORLD_F0101.ABAN8
                WHERE 
                    WORLD_F0111.WWAN8 IN ({supplier_placeholders})
                    AND WORLD_F0111.WWTYC = '@'
                
                UNION ALL
                
                SELECT DISTINCT
                    E1_F0111.WWAN8 AS "Supplier Code",
                    E1_F0101.ABALPH AS "Supplier Name",
                    E1_F0111.WWIDLN AS "ID Line Number",
                    E1_F0111.WWMLNM AS "Email Address",
                    E1_F0111.WWTYC AS "Type Code"
                FROM E1_PRODUCTION.E1.F0111 AS E1_F0111
                INNER JOIN E1_PRODUCTION.E1.F0101 AS E1_F0101
                    ON E1_F0111.WWAN8 = E1_F0101.ABAN8
                WHERE 
                    E1_F0111.WWAN8 IN ({supplier_placeholders})
                    AND E1_F0111.WWTYC = '@'
                
                ORDER BY "Supplier Code", "ID Line Number"
            """
        
        # Parameters: supplier codes appear twice (once per UNION query)
        params = supplier_codes + supplier_codes
        
        return query, params
    
    @staticmethod
    def invoice_f4311_query(world_company_codes, e1_company_codes, po_number=None, partial_match=True):
        # PO Number Clause
        if po_number and isinstance(po_number, list):
            if partial_match:
                po_patterns = [f"{num}" for num in po_number]
            else:
                po_patterns = [f"%{num}%" for num in po_number]

            po_clause = "F4311.PDDOCO LIKE ANY (" + ", ".join(["%s"] * len(po_patterns)) + ")"
            po_params = po_patterns
        else:
            po_clause = "F4311.PDDOCO LIKE %s"
            if partial_match:
                po_params = ['%' + (po_number or '') + '%']
            else:
                po_params = [(po_number or '')]

        base_f4311 = """
            SELECT
                F4311.PDCO AS "Company",
                F4311.PDDCTO AS "PO Type",
                F4311.PDDOCO AS "PO Number",
                F4311.PDAN8 AS "Supplier Code",
                CONCAT_WS(' ', COALESCE(F4311.PDDSC1, ''), COALESCE(F4311.PDDSC2, '')) AS "PO Description",
                CASE 
                    WHEN PDLTTR = 220 AND PDNXTR = 240 THEN '(Pending first approval) — The order is open'
                    WHEN PDLTTR = 220 AND PDNXTR = 280 THEN '(Pending approval) – The order is open'
                    WHEN PDLTTR = 230 AND PDNXTR = 400 THEN '(Pending approval) – The order is open'
                    WHEN PDLTTR = 230 AND PDNXTR = 999 THEN '(PO received) – The order has been received'
                    WHEN PDLTTR = 240 AND PDNXTR = 240 THEN '(In approval route) - The order is open'
                    WHEN PDLTTR = 240 AND PDNXTR = 280 THEN '(Fully approved) — The order is open'
                    WHEN PDLTTR = 240 AND PDNXTR = 220 THEN '(Rejected Order)'
                    WHEN PDLTTR = 280 AND PDNXTR = 400 THEN '(Order printed) — The order remains open'
                    WHEN PDLTTR = 280 AND PDNXTR = 380 THEN '(PO approved) – The order remains open'
                    WHEN PDLTTR = 280 AND PDNXTR = 999 THEN '(Order Received) – The order remains open'
                    WHEN PDLTTR = 380 AND PDNXTR = 400 THEN '(Order printed OK type) — The order is open'
                    WHEN PDLTTR = 380 AND PDNXTR = 999 THEN '(Order Received) – The order remains open'
                    WHEN PDLTTR = 400 AND PDNXTR = 400 THEN '(Partially received order) — The order remains open'
                    WHEN PDLTTR = 999 AND PDNXTR = 400 THEN '(Reversed order) — The order remains open'
                    WHEN PDLTTR = 980 AND PDNXTR = 999 THEN '(Order cancelled) – The order is closed'
                    WHEN PDLTTR = 400 AND PDNXTR = 999 THEN '(Order fully received) – The order is closed'
                    WHEN PDLTTR = 999 AND PDNXTR IN (230, 280, 380, 980) THEN '(Reversed order) — The order remains open'
                    ELSE 'Unknown Status'
                END AS "Invoice Status"
            FROM WORLD_PRODUCTION.WORLD.F4311 AS F4311
            WHERE {po_clause}
                AND EXISTS (
                    SELECT 1
                    FROM {source}.F0411 AS F0411
                    WHERE F0411.RPCO IN ({company_placeholders})
                )  
        """
        # Build placeholders for company code lists
        world_placeholders = ", ".join(["%s"] * len(world_company_codes))
        e1_placeholders    = ", ".join(["%s"] * len(e1_company_codes))

        queries = []
        params = []

        # WORLD_PRODUCTION query block
        queries.append(base_f4311.format(
                po_clause=po_clause,
                source="WORLD_PRODUCTION.WORLD",
                company_placeholders=world_placeholders
            ))
        params.extend(po_params)
        params.extend(world_company_codes)

        # E1_PRODUCTION query block
        queries.append(base_f4311.format(
                po_clause=po_clause,
                source="E1_PRODUCTION.E1",
                company_placeholders=e1_placeholders
            ))
        params.extend(po_params)
        params.extend(e1_company_codes)

        final_query = " UNION ALL ".join(queries) + ";"

        return final_query, params
    
    @staticmethod
    def invoice_supplier_query(world_company_codes, e1_company_codes , supplier_name, supp_po_number=None):
        query = """
            SELECT *
            FROM (
                -- First source: WORLD_PRODUCTION
                SELECT 
                    F0411.RPVINV AS "Invoice Number",
                    F0411.RPAN8 AS "Supplier Code",
                    F0411.RPDOC AS "Voucher",
                    COALESCE(SUPPLIER_NAME.ABALPH, 'Unknown') AS "Supplier Name",
                    COALESCE(COMPANY_NAME.ABALPH, 'Unknown') AS "Gildan's Company Name",
                    F0411.RPDDJ AS "Invoice Due Date",
                    CASE
                        WHEN F0411.RPPST = 'P' THEN 'Paid'
                        WHEN F0411.RPPST = 'A' THEN 'Approved for payment'
                        WHEN F0411.RPPST = '#' THEN 'In payment process'
                        ELSE 'Unknown status'
                    END AS "Invoice Status",
                    F0411.RPPO AS "PO Number",
                    PD.RMDMTJ AS "Payment Date",
                    F0411.RPDGJ AS "G/L Date"
                FROM WORLD_PRODUCTION.WORLD.F0411 AS F0411

                LEFT JOIN WORLD_PRODUCTION.WORLD.F0101 AS SUPPLIER_NAME 
                    ON SUPPLIER_NAME.ABAN8 = F0411.RPAN8
                LEFT JOIN WORLD_PRODUCTION.WORLD.F0101 AS COMPANY_NAME 
                    ON LPAD(CAST(COMPANY_NAME.ABAN8 AS VARCHAR), 5, '0') = F0411.RPCO

                -- Existing join for payment details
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

                WHERE 
                    JAROWINKLER_SIMILARITY(
                        REGEXP_REPLACE(UPPER(SUPPLIER_NAME.ABALPH), '[^A-Z0-9]', ''),
                        REGEXP_REPLACE(UPPER(%s), '[^A-Z0-9]', '')
                    ) >= 90
                    {world_company_clause}
                    AND F0411.RPDDJ >= DATEADD(MONTH, -6, CURRENT_DATE())
                    AND (%s = '' OR RPPO ILIKE %s)
                    AND NOT ENDSWITH(F0411.RPVINV, '-R')

                UNION

                -- Second source: E1_PRODUCTION
                SELECT 
                    F0411.RPVINV AS "Invoice Number",
                    F0411.RPAN8 AS "Supplier Code",
                    F0411.RPDOC AS "Voucher",
                    COALESCE(SUPPLIER_NAME.ABALPH, 'Unknown') AS "Supplier Name",
                    COALESCE(COMPANY_NAME.ABALPH, 'Unknown') AS "Gildan's Company Name",
                    F0411.RPDDJ AS "Invoice Due Date",
                    CASE
                        WHEN F0411.RPPST = 'P' THEN 'Paid'
                        WHEN F0411.RPPST = 'A' THEN 'Approved for payment'
                        WHEN F0411.RPPST = '#' THEN 'In payment process'
                        ELSE 'Unknown status'
                    END AS "Invoice Status",
                    F0411.RPPO AS "PO Number",
                    PD.RMDMTJ AS "Payment Date",
                    F0411.RPDGJ AS "G/L Date"
                FROM E1_PRODUCTION.E1.F0411 AS F0411

                LEFT JOIN E1_PRODUCTION.E1.F0101 AS SUPPLIER_NAME 
                    ON SUPPLIER_NAME.ABAN8 = F0411.RPAN8
                LEFT JOIN E1_PRODUCTION.E1.F0101 AS COMPANY_NAME 
                    ON LPAD(CAST(COMPANY_NAME.ABAN8 AS VARCHAR), 5, '0') = F0411.RPCO

                -- Existing join for payment details
                LEFT JOIN (
                    SELECT 
                        F0413.RMPYID,
                        F0413.RMDMTJ,
                        F0414.RNDOC,
                        F0414.RNDCT,
                        F0414.RNSFX
                    FROM E1_PRODUCTION.E1.F0413 AS F0413
                    INNER JOIN E1_PRODUCTION.E1.F0414 AS F0414
                        ON F0414.RNPYID = F0413.RMPYID
                ) AS PD
                    ON F0411.RPDOC = PD.RNDOC
                    AND F0411.RPDCT = PD.RNDCT
                    AND F0411.RPSFX = PD.RNSFX

                WHERE 
                    JAROWINKLER_SIMILARITY(
                        REGEXP_REPLACE(UPPER(SUPPLIER_NAME.ABALPH), '[^A-Z0-9]', ''),
                        REGEXP_REPLACE(UPPER(%s), '[^A-Z0-9]', '')
                    ) >= 85
                    {e1_company_clause}
                    AND F0411.RPDDJ >= DATEADD(MONTH, -6, CURRENT_DATE())
                    AND (%s = '' OR RPPO ILIKE %s)
                    AND NOT ENDSWITH(F0411.RPVINV, '-R')
            ) AS combined_results

            -- Final sorting
            ORDER BY "Invoice Number", "Invoice Due Date" DESC;
        """

        # Prepare Clauses for World and E1 codes
        world_clause = "AND F0411.RPCO IN (" + ", ".join(["%s"] * len(world_company_codes)) + ")"
        e1_clause = "AND F0411.RPCO IN (" + ", ".join(["%s"] * len(e1_company_codes)) + ")"

        # Format the query with company codes
        query = query.format(
            world_company_clause=world_clause,
            e1_company_clause = e1_clause
        )

        # Clean the supplier name to handle spaces and convert it to upper case for case-insensitive matching
        supplier_name_clean = supplier_name.replace(' ', '%')
        supplier_name_param = '%' + supplier_name_clean.upper() + '%'
        # Handle the purchase order filter: if supp_po_number is empty, use an empty string
        po_param = supp_po_number or ''
        po_ilike_param = '%' + po_param + '%'

        # Build params list for both union blocks
        params = []
        # WORLD_PRODUCTION block parameters
        params.extend([
            supplier_name_param,   # SUPPLIER_NAME.ABALPH ILIKE
            *world_company_codes,  # company codes filter
            po_param,
            po_ilike_param         # F0411.RPPO ILIKE %s
        ])

        # E1_PRODUCTION block parameters
        params.extend([
            supplier_name_param,   # SUPPLIER_NAME.ABALPH ILIKE
            *e1_company_codes,     # company codes filter
            po_param,
            po_ilike_param         # F0411.RPPO ILIKE %s
        ])

        return query, params
    
    @staticmethod
    def expected_payment_date_query(voucher: list[str]):

        if voucher and isinstance(voucher, list):
            clause = "AND F0411.RPDOC IN (" + ", ".join(["%s"] * len(voucher)) + ")"
            params = voucher
        else:
            clause = "AND F0411.RPDOC LIKE %s"
            params = ['%' + str(voucher) + '%']

        base_query = """
            WITH world_data AS (
                SELECT 
                    RPDOC AS voucher,
                    RPDICJ AS reg_date,
                    RPDDJ AS due_date,
                    RPPST AS payment_status,
                    CURRENT_DATE() AS today,
                    
                    -- Calculate next Thursday from today
                    CASE DAYNAME(CURRENT_DATE())
                        WHEN 'Mon' THEN CURRENT_DATE() + 3
                        WHEN 'Tue' THEN CURRENT_DATE() + 2
                        WHEN 'Wed' THEN CURRENT_DATE() + 1
                        WHEN 'Thu' THEN CURRENT_DATE()
                        WHEN 'Fri' THEN CURRENT_DATE() + 6
                        WHEN 'Sat' THEN CURRENT_DATE() + 5
                        WHEN 'Sun' THEN CURRENT_DATE() + 4
                    END AS next_thursday,
                    
                    -- Calculate preliminary payment date based on business rules
                    CASE
                        -- Overdue: next Thursday + 7 + 1 (Friday)
                        WHEN CURRENT_DATE() >= RPDDJ THEN 
                            CASE DAYNAME(CURRENT_DATE())
                                WHEN 'Mon' THEN CURRENT_DATE() + 3 + 7 + 1
                                WHEN 'Tue' THEN CURRENT_DATE() + 2 + 7 + 1
                                WHEN 'Wed' THEN CURRENT_DATE() + 1 + 7 + 1
                                WHEN 'Thu' THEN CURRENT_DATE() + 7 + 1
                                WHEN 'Fri' THEN CURRENT_DATE() + 6 + 7 + 1
                                WHEN 'Sat' THEN CURRENT_DATE() + 5 + 7 + 1
                                WHEN 'Sun' THEN CURRENT_DATE() + 4 + 7 + 1
                            END
                        -- Late GL entry or due after Thursday cutoff: next Thursday + 7 + 1
                        WHEN DAYNAME(RPDICJ) IN ('Thu', 'Fri', 'Sat') OR DAYNAME(RPDDJ) IN ('Fri', 'Sat', 'Sun') THEN
                            CASE DAYNAME(CURRENT_DATE())
                                WHEN 'Mon' THEN CURRENT_DATE() + 3 + 7 + 1
                                WHEN 'Tue' THEN CURRENT_DATE() + 2 + 7 + 1
                                WHEN 'Wed' THEN CURRENT_DATE() + 1 + 7 + 1
                                WHEN 'Thu' THEN CURRENT_DATE() + 7 + 1
                                WHEN 'Fri' THEN CURRENT_DATE() + 6 + 7 + 1
                                WHEN 'Sat' THEN CURRENT_DATE() + 5 + 7 + 1
                                WHEN 'Sun' THEN CURRENT_DATE() + 4 + 7 + 1
                            END
                        -- Regular: next Thursday + 1 (Friday)
                        ELSE 
                            CASE DAYNAME(CURRENT_DATE())
                                WHEN 'Mon' THEN CURRENT_DATE() + 3 + 1
                                WHEN 'Tue' THEN CURRENT_DATE() + 2 + 1
                                WHEN 'Wed' THEN CURRENT_DATE() + 1 + 1
                                WHEN 'Thu' THEN CURRENT_DATE() + 1
                                WHEN 'Fri' THEN CURRENT_DATE() + 6 + 1
                                WHEN 'Sat' THEN CURRENT_DATE() + 5 + 1
                                WHEN 'Sun' THEN CURRENT_DATE() + 4 + 1
                            END
                    END AS preliminary_payment_date,
                    
                    -- Calculate first Friday after due date
                    CASE DAYNAME(RPDDJ)
                        WHEN 'Fri' THEN RPDDJ + 7
                        WHEN 'Sat' THEN RPDDJ + 6
                        WHEN 'Sun' THEN RPDDJ + 5
                        WHEN 'Mon' THEN RPDDJ + 4
                        WHEN 'Tue' THEN RPDDJ + 3
                        WHEN 'Wed' THEN RPDDJ + 2
                        WHEN 'Thu' THEN RPDDJ + 1
                    END AS first_friday_after_due
                    
                FROM WORLD_PRODUCTION.WORLD.F0411
                WHERE RPAAP > 0
                AND RPPST IN ('#','A')
                {world_voucher_clause}
            ),

            e1_data AS (
                SELECT 
                    RPDOC AS voucher,
                    RPDICJ AS reg_date,
                    RPDDJ AS due_date,
                    RPPST AS payment_status,
                    CURRENT_DATE() AS today,
                    
                    -- Calculate next Thursday from today
                    CASE DAYNAME(CURRENT_DATE())
                        WHEN 'Mon' THEN CURRENT_DATE() + 3
                        WHEN 'Tue' THEN CURRENT_DATE() + 2
                        WHEN 'Wed' THEN CURRENT_DATE() + 1
                        WHEN 'Thu' THEN CURRENT_DATE()
                        WHEN 'Fri' THEN CURRENT_DATE() + 6
                        WHEN 'Sat' THEN CURRENT_DATE() + 5
                        WHEN 'Sun' THEN CURRENT_DATE() + 4
                    END AS next_thursday,
                    
                    -- Calculate preliminary payment date based on business rules
                    CASE
                        -- Overdue: next Thursday + 7 + 1 (Friday)
                        WHEN CURRENT_DATE() >= RPDDJ THEN 
                            CASE DAYNAME(CURRENT_DATE())
                                WHEN 'Mon' THEN CURRENT_DATE() + 3 + 7 + 1
                                WHEN 'Tue' THEN CURRENT_DATE() + 2 + 7 + 1
                                WHEN 'Wed' THEN CURRENT_DATE() + 1 + 7 + 1
                                WHEN 'Thu' THEN CURRENT_DATE() + 7 + 1
                                WHEN 'Fri' THEN CURRENT_DATE() + 6 + 7 + 1
                                WHEN 'Sat' THEN CURRENT_DATE() + 5 + 7 + 1
                                WHEN 'Sun' THEN CURRENT_DATE() + 4 + 7 + 1
                            END
                        -- Late GL entry or due after Thursday cutoff: next Thursday + 7 + 1
                        WHEN DAYNAME(RPDICJ) IN ('Thu', 'Fri', 'Sat') OR DAYNAME(RPDDJ) IN ('Fri', 'Sat', 'Sun') THEN
                            CASE DAYNAME(CURRENT_DATE())
                                WHEN 'Mon' THEN CURRENT_DATE() + 3 + 7 + 1
                                WHEN 'Tue' THEN CURRENT_DATE() + 2 + 7 + 1
                                WHEN 'Wed' THEN CURRENT_DATE() + 1 + 7 + 1
                                WHEN 'Thu' THEN CURRENT_DATE() + 7 + 1
                                WHEN 'Fri' THEN CURRENT_DATE() + 6 + 7 + 1
                                WHEN 'Sat' THEN CURRENT_DATE() + 5 + 7 + 1
                                WHEN 'Sun' THEN CURRENT_DATE() + 4 + 7 + 1
                            END
                        -- Regular: next Thursday + 1 (Friday)
                        ELSE 
                            CASE DAYNAME(CURRENT_DATE())
                                WHEN 'Mon' THEN CURRENT_DATE() + 3 + 1
                                WHEN 'Tue' THEN CURRENT_DATE() + 2 + 1
                                WHEN 'Wed' THEN CURRENT_DATE() + 1 + 1
                                WHEN 'Thu' THEN CURRENT_DATE() + 1
                                WHEN 'Fri' THEN CURRENT_DATE() + 6 + 1
                                WHEN 'Sat' THEN CURRENT_DATE() + 5 + 1
                                WHEN 'Sun' THEN CURRENT_DATE() + 4 + 1
                            END
                    END AS preliminary_payment_date,
                    
                    -- Calculate first Friday after due date
                    CASE DAYNAME(RPDDJ)
                        WHEN 'Fri' THEN RPDDJ + 7
                        WHEN 'Sat' THEN RPDDJ + 6
                        WHEN 'Sun' THEN RPDDJ + 5
                        WHEN 'Mon' THEN RPDDJ + 4
                        WHEN 'Tue' THEN RPDDJ + 3
                        WHEN 'Wed' THEN RPDDJ + 2
                        WHEN 'Thu' THEN RPDDJ + 1
                    END AS first_friday_after_due
                    
                FROM E1_PRODUCTION.E1.F0411
                WHERE RPAAP > 0
                AND RPPST IN ('#','A')
                {e1_voucher_clause}
            )

            SELECT 
                voucher AS "Voucher",
                reg_date AS "Register Date",
                due_date AS "Due Date",
                
                -- Final Payment Date: Must be AFTER due date
                CASE 
                    WHEN preliminary_payment_date <= due_date THEN first_friday_after_due
                    ELSE preliminary_payment_date
                END AS "Payment Date"
                
            FROM world_data

            UNION ALL

            SELECT 
                voucher AS "Voucher",
                reg_date AS "Register Date",
                due_date AS "Due Date",
                
                -- Final Payment Date: Must be AFTER due date
                CASE 
                    WHEN preliminary_payment_date <= due_date THEN first_friday_after_due
                    ELSE preliminary_payment_date
                END AS "Payment Date"
                
            FROM e1_data;
        """

        final_query = base_query.format(
            world_voucher_clause = clause,
            e1_voucher_clause = clause
        )

        return final_query, params + params