# Duplicate Invoices Comeing from Both E1 and World

## Debugging and Conclusion

### 1. IDENTIFY ALL DUPLICATES ACROSS SYSTEMS

With the below query it is being identified that `00195` and `75000` contains the
most duplicate invoice numbers with and without `-R`.

```sql

WITH combined_invoices AS (
    -- Get all invoices from World
    SELECT 
        'WORLD' as source_system,
        RPCO as company_code,
        RPVINV as invoice_number,
        REPLACE(RPVINV, '-R', '') as invoice_base,
        RPAN8 as supplier_code,
        RPPST as payment_status_code,
        CASE
            WHEN RPPST = 'P' THEN 'Paid'
            WHEN RPPST = 'A' THEN 'Approved for payment'
            WHEN RPPST = '#' THEN 'In payment process'
            ELSE 'Unknown status'
        END AS payment_status,
        RPRMK as remark,
        RPAG as gross_amount,
        RPCRCD as currency_code,
        RPDDJ as due_date
    FROM WORLD_PRODUCTION.WORLD.F0411
    WHERE RPDDJ >= DATEADD(MONTH, -6, CURRENT_DATE())
    
    UNION ALL
    
    -- Get all invoices from E1
    SELECT 
        'E1' as source_system,
        RPCO as company_code,
        RPVINV as invoice_number,
        REPLACE(RPVINV, '-R', '') as invoice_base,
        RPAN8 as supplier_code,
        RPPST as payment_status_code,
        CASE
            WHEN RPPST = 'P' THEN 'Paid'
            WHEN RPPST = 'A' THEN 'Approved for payment'
            WHEN RPPST = '#' THEN 'In payment process'
            ELSE 'Unknown status'
        END AS payment_status,
        RPRMK as remark,
        RPAG as gross_amount,
        RPCRCD as currency_code,
        RPDDJ as due_date
    FROM E1_PRODUCTION.E1.F0411
    WHERE RPDDJ >= DATEADD(MONTH, -6, CURRENT_DATE())
)
SELECT 
    invoice_base,
    supplier_code,
    COUNT(*) as duplicate_count,
    LISTAGG(DISTINCT source_system, ', ') as systems_involved,
    LISTAGG(DISTINCT company_code, ', ') as company_codes,
    LISTAGG(DISTINCT invoice_number, ', ') as all_invoice_numbers,
    LISTAGG(DISTINCT payment_status, ', ') as payment_statuses,
    MAX(CASE WHEN invoice_number LIKE '%-R' THEN 'Yes' ELSE 'No' END) as has_R_suffix
FROM combined_invoices
GROUP BY invoice_base, supplier_code
HAVING COUNT(DISTINCT invoice_number) > 1
ORDER BY duplicate_count DESC, invoice_base;
ORDER BY duplicate_count DESC, invoice_base;
```

Example Output

| INVOICE_BASE | SUPPLIER_CODE | DUPLICATE_COUNT | SYSTEMS_INVOLVED | COMPANY_CODES | ALL_INVOICE_NUMBERS |PAYMENT_STATUSES | HAS_R_SUFFIX |
|----------|------|------|----------------|--------------|---------------------------|----------------------------|------|
| 1176492  | 53   | 30   | WORLD, E1       | 00195, 75000 | 1176492-R, 1176492        | Paid                       | Yes  |
| 1197507  | 53   | 30   | E1, WORLD        | 75000, 00195 | 1197507-R, 1197507        | Approved for payment, Paid | Yes  |
| 1162975  | 53   | 27   | E1, WORLD        | 00195, 75000 | 1162975-R, 1162975        | Paid                       | Yes  |
| 1182904  | 53   | 27   | E1, WORLD        | 00195, 75000 | 1182904-R, 1182904        | Paid                       | Yes  |
| 1189907  | 53   | 27   | WORLD, E1       | 75000, 00195 | 1189907, 1189907-R        | Paid                       | Yes  |

### 2. ANALYZE -R SUFFIX PATTERNS

-- Objective: Understand the relationship between -R invoices and regular invoices
-- Goal: Confirm -R invoices are tax withholding duplicates, it should show "RETENCION ISR" in remarks and be a percentage of main invoice.
-- Expected Result: Pairs of invoices showing -R pattern with RPRMK values

```sql
WITH invoice_pairs AS (
    SELECT 
        w1.RPVINV as main_invoice,
        w2.RPVINV as r_invoice,
        w1.RPAN8 as supplier_code,
        w1.RPCO as company_code,
        w1.RPAG as main_amount,
        w2.RPAG as r_amount,
        w1.RPRMK as main_remark,
        w2.RPRMK as r_remark,
        w1.RPPST as main_status,
        w2.RPPST as r_status
    FROM WORLD_PRODUCTION.WORLD.F0411 w1
    INNER JOIN WORLD_PRODUCTION.WORLD.F0411 w2
        ON w1.RPAN8 = w2.RPAN8
        AND w1.RPCO = w2.RPCO
        AND w2.RPVINV = CONCAT(w1.RPVINV, '-R')
    WHERE w1.RPDDJ >= DATEADD(MONTH, -6, CURRENT_DATE())
        AND NOT w1.RPVINV LIKE '%-R'
    
    UNION ALL
    
    SELECT 
        e1.RPVINV as main_invoice,
        e2.RPVINV as r_invoice,
        e1.RPAN8 as supplier_code,
        e1.RPCO as company_code,
        e1.RPAG as main_amount,
        e2.RPAG as r_amount,
        e1.RPRMK as main_remark,
        e2.RPRMK as r_remark,
        e1.RPPST as main_status,
        e2.RPPST as r_status
    FROM E1_PRODUCTION.E1.F0411 e1
    INNER JOIN E1_PRODUCTION.E1.F0411 e2
        ON e1.RPAN8 = e2.RPAN8
        AND e1.RPCO = e2.RPCO
        AND e2.RPVINV = CONCAT(e1.RPVINV, '-R')
    WHERE e1.RPDDJ >= DATEADD(MONTH, -6, CURRENT_DATE())
        AND NOT e1.RPVINV LIKE '%-R'
)
SELECT 
    main_invoice,
    r_invoice,
    supplier_code,
    company_code,
    main_amount,
    r_amount,
    ROUND((r_amount / NULLIF(main_amount, 0)) * 100, 2) as r_percentage_of_main,
    main_remark,
    r_remark,
    CASE 
        WHEN r_remark LIKE '%RETENCION%ISR%' THEN 'Tax Withholding'
        WHEN r_remark IS NULL THEN 'No Remark'
        ELSE 'Other: ' || r_remark
    END as r_remark_category
FROM invoice_pairs
-- WHERE r_remark_category LIKE 'Tax Withholding'
ORDER BY main_invoice;
```

#### Findings

- These -R invoices are NOT tax withholdings (which would be partial amounts like 10-30%). They're full credit memos/cancellations used to reverse entire invoices, possibly for corrections or cancellations.
- The `R_REMARK` column doesn't contain the tax withholding or `RETENCION ISR` when there are same same invoice number with `-R` in suffix.

### 3. VERIFY RPRMK FILTER EFFECTIVENESS

-- Objective: Test if RPRMK = 'RETENCION ISR' filter removes all -R duplicates
-- Goal: Validate William's first solution

The below query tests William's proposed filter solution: excluding records where RPRMK = 'RETENCION ISR' to remove tax withholding duplicates.

```sql
SELECT 
    'WORLD' as system,
    COUNT(*) as total_records,
    SUM(CASE WHEN RPVINV LIKE '%-R' THEN 1 ELSE 0 END) as r_suffix_count,
    SUM(CASE WHEN RPRMK = 'RETENCION ISR' THEN 1 ELSE 0 END) as retencion_isr_count,
    SUM(CASE WHEN RPVINV LIKE '%-R' AND RPRMK = 'RETENCION ISR' THEN 1 ELSE 0 END) as both_conditions,
    SUM(CASE WHEN RPVINV LIKE '%-R' AND (RPRMK != 'RETENCION ISR' OR RPRMK IS NULL) THEN 1 ELSE 0 END) as r_without_retencion,
    SUM(CASE WHEN RPVINV NOT LIKE '%-R' AND RPRMK = 'RETENCION ISR' THEN 1 ELSE 0 END) as retencion_without_r
FROM WORLD_PRODUCTION.WORLD.F0411
WHERE RPDDJ >= DATEADD(MONTH, -6, CURRENT_DATE())

UNION ALL

SELECT 
    'E1' as system,
    COUNT(*) as total_records,
    SUM(CASE WHEN RPVINV LIKE '%-R' THEN 1 ELSE 0 END) as r_suffix_count,
    SUM(CASE WHEN RPRMK = 'RETENCION ISR' THEN 1 ELSE 0 END) as retencion_isr_count,
    SUM(CASE WHEN RPVINV LIKE '%-R' AND RPRMK = 'RETENCION ISR' THEN 1 ELSE 0 END) as both_conditions,
    SUM(CASE WHEN RPVINV LIKE '%-R' AND (RPRMK != 'RETENCION ISR' OR RPRMK IS NULL) THEN 1 ELSE 0 END) as r_without_retencion,
    SUM(CASE WHEN RPVINV NOT LIKE '%-R' AND RPRMK = 'RETENCION ISR' THEN 1 ELSE 0 END) as retencion_without_r
FROM E1_PRODUCTION.E1.F0411
WHERE RPDDJ >= DATEADD(MONTH, -6, CURRENT_DATE());
```

#### Findings

| SYSTEM | TOTAL_RECORDS | R_SUFFIX_COUNT | RETENCION_ISR_COUNT | BOTH_CONDITIONS | R_WITHOUT_RETENCION | RETENCION_WITHOUT_R |
|---------|----------------|----------------|----------------------|------------------|----------------------|----------------------|
| WORLD  | 755573         | 6              | 17963                | 0                | 6                    | 17963                |
| E1     | 86090          | 10047          | 0                    | 0                | 10047                | 0                    |


**WORLD System**:

- 755,573 total records
- Only 6 -R invoices (0.0008% duplication)
- 17,963 records marked 'RETENCION ISR' but NONE have -R suffix
- Tax withholding uses different tracking method (remark field, not -R suffix)

**E1 System**:

- 86,090 total records
- 10,047 -R invoices (11.7% duplication rate)
- Zero 'RETENCION ISR' remarks - field not used for tax tracking
- All -R invoices lack tax withholding documentation

William's filter [Link](https://teams.microsoft.com/l/message/19:meeting_NDJiM2M4ZmMtNDUzOC00MTU1LWFhMzEtNmQ1ZWJmM2RiY2M0@thread.v2/1759853376447?context=%7B%22contextType%22%3A%22chat%22%7D) fails to remove the duplicates. The -R invoices don't have `RPRMK = 'RETENCION ISR'`

