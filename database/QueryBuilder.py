class QueryBuilder:
    @staticmethod
    def invoice_f0411_query(invoice_numbers=None, supplier_code=None, po_number=None):
        if invoice_numbers and isinstance(invoice_numbers, list):
            invoice_clause = "AND F0411.RPVINV IN (" + ", ".join(["%s"] * len(invoice_numbers)) + ")"
            invoice_params = invoice_numbers
        else:
            invoice_clause = "AND F0411.RPVINV LIKE %s"
            invoice_params = ['%' + (invoice_numbers or '') + '%']

        query = f"""
                SELECT 
                    F0411.RPCO AS "Company", 
                    F0411.RPVINV AS "Invoice Number", 
                    F0411.RPAN8 AS "Supplier Code",
                    COALESCE(SUPPLIER_NAME.ABALPH, 'Unknown') AS "Supplier Name",
                    COALESCE(COMPANY_NAME.ABALPH, 'Unknown') AS "Gildan's Company Name",
                    F0411.RPAAP AS "Open Amount",
                    F0411.RPAG AS "Gross Amount",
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

                -- Join to get business unit
                INNER JOIN PRODUCTION.REPORTING.DIM_BUSINESS_UNIT_WORLD AS BU
                    ON F0411.RPMCU = BU.NK_BUSINESS_UNIT  -- Matching business unit codes

                -- Existing joins for supplier and company names
                LEFT JOIN WORLD_PRODUCTION.WORLD.F0101 AS SUPPLIER_NAME 
                    ON F0411.RPAN8 = SUPPLIER_NAME.ABAN8

                LEFT JOIN WORLD_PRODUCTION.WORLD.F0101 AS COMPANY_NAME 
                    ON F0411.RPCO = LPAD(CAST(COMPANY_NAME.ABAN8 AS VARCHAR), 5, '0')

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

                -- Filters
                WHERE
                -- Filter only for Honduras (HN)
                BU.COUNTRY_CODE = 'HN'
                AND F0411.RPPO LIKE %s
                AND F0411.RPAN8 LIKE %s
                {invoice_clause}
                AND F0411.RPDDJ >= DATEADD(MONTH, -6, CURRENT_DATE())

                -- Sorting
                ORDER BY F0411.RPVINV, F0411.RPDDJ DESC;
        """
        
        params = [
            '%' + po_number + '%',
            '%' + (supplier_code or '') + '%'
        ] + invoice_params
        
        return query, params
    
    @staticmethod
    def invoice_f4311_query(po_number):
        query = """
            SELECT
                F4311.PDCO AS "Company",
                F4311.PDDCTO AS "PO Type",
                F4311.PDDOCO AS "PO Number",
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
            FROM world_production.world.F4311 AS F4311
            INNER JOIN PRODUCTION.REPORTING.DIM_BUSINESS_UNIT_WORLD AS BU
                ON F4311.PDMCU = BU.NK_BUSINESS_UNIT
            WHERE BU.COUNTRY_CODE = 'HN'
            AND F4311.PDDOCO LIKE %s;
        """
        params = ('%' + po_number + '%')

        return query, params
    
    @staticmethod
    def invoice_supplier_query(supplier_name, supp_po_number=None):
        query = """
            SELECT *
            FROM (
                -- First source: WORLD_PRODUCTION
                SELECT 
                    F0411.RPVINV AS "Invoice Number",
                    F0411.RPAN8 AS "Supplier Code",
                    COALESCE(SUPPLIER_NAME.ABALPH, 'Unknown') AS "Supplier Name",
                    COALESCE(COMPANY_NAME.ABALPH, 'Unknown') AS "Gildan's Company Name",
                    F0411.RPDDJ AS "Invoice Due Date",
                    CASE
                        WHEN F0411.RPPST = 'P' THEN 'Paid'
                        WHEN F0411.RPPST = 'A' THEN 'Approved for payment'
                        WHEN F0411.RPPST = '#' THEN 'In payment process'
                        ELSE 'Unknown status'
                    END AS "Invoice Status",
                    F0411.RPPO AS "PO Number"
                FROM WORLD_PRODUCTION.WORLD.F0411 AS F0411

                -- Join to DIM_BUSINESS_UNIT_WORLD to get country code
                INNER JOIN PRODUCTION.REPORTING.DIM_BUSINESS_UNIT_WORLD AS BU
                    ON F0411.RPMCU = BU.NK_BUSINESS_UNIT  -- Matching business unit codes
                LEFT JOIN WORLD_PRODUCTION.WORLD.F0101 AS SUPPLIER_NAME 
                    ON SUPPLIER_NAME.ABAN8 = F0411.RPAN8
                LEFT JOIN WORLD_PRODUCTION.WORLD.F0101 AS COMPANY_NAME 
                    ON LPAD(CAST(COMPANY_NAME.ABAN8 AS VARCHAR), 5, '0') = F0411.RPCO
                WHERE 
                    -- Filter only for Honduras (HN)
                    BU.COUNTRY_CODE = 'HN'
                    AND SUPPLIER_NAME.ABALPH ILIKE %s
                    AND F0411.RPDDJ >= DATEADD(MONTH, -6, CURRENT_DATE())
                    AND (%s = '' OR RPPO ILIKE %s)

                UNION

                -- Second source: E1_PRODUCTION
                SELECT 
                    F0411.RPVINV AS "Invoice Number",
                    F0411.RPAN8 AS "Supplier Code",
                    COALESCE(SUPPLIER_NAME.ABALPH, 'Unknown') AS "Supplier Name",
                    COALESCE(COMPANY_NAME.ABALPH, 'Unknown') AS "Gildan's Company Name",
                    F0411.RPDDJ AS "Invoice Due Date",
                    CASE
                        WHEN F0411.RPPST = 'P' THEN 'Paid'
                        WHEN F0411.RPPST = 'A' THEN 'Approved for payment'
                        WHEN F0411.RPPST = '#' THEN 'In payment process'
                        ELSE 'Unknown status'
                    END AS "Invoice Status",
                    F0411.RPPO AS "PO Number"
                FROM E1_PRODUCTION.E1.F0411 AS F0411

                -- Join to DIM_BUSINESS_UNIT_WORLD to get country code
                INNER JOIN PRODUCTION.REPORTING.DIM_BUSINESS_UNIT_WORLD AS BU
                    ON F0411.RPMCU = BU.NK_BUSINESS_UNIT  -- Matching business unit codes

                LEFT JOIN E1_PRODUCTION.E1.F0101 AS SUPPLIER_NAME 
                    ON SUPPLIER_NAME.ABAN8 = F0411.RPAN8
                LEFT JOIN E1_PRODUCTION.E1.F0101 AS COMPANY_NAME 
                    ON LPAD(CAST(COMPANY_NAME.ABAN8 AS VARCHAR), 5, '0') = F0411.RPCO
                WHERE 
                    -- Filter only for Honduras (HN)
                    BU.COUNTRY_CODE = 'HN'
                    AND SUPPLIER_NAME.ABALPH ILIKE %s
                    AND F0411.RPDDJ >= DATEADD(MONTH, -6, CURRENT_DATE())
                    AND (%s = '' OR RPPO ILIKE %s)
            ) AS combined_results

            -- Final sorting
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

        return query, params