# Payment Schedule Logic - SQL Documentation

## Overview

**Objective**: Calculate expected payment dates for invoices that are always AFTER the due date.

**Business Rules**:
- Robot runs every **Wednesday** to process invoices
- Internal processing on **Thursday** (cutoff day)
- Payment date provided to vendors: **Friday**
- **CRITICAL**: Payment date must ALWAYS be AFTER the due date

---

## SQL Structure

### 1. Common Table Expression (CTE) - Data Preparation

```sql
WITH world_data AS (
    SELECT 
        RPDOC AS voucher,
        RPDICJ AS reg_date,
        RPDDJ AS due_date,
        RPPST AS payment_status,
        CURRENT_DATE() AS today,
```

**Purpose**: Extract key fields from F0411 table.

**Fields**:
- `voucher`: Invoice number (RPDOC)
- `reg_date`: Invoice registration/GL date (RPDICJ)
- `due_date`: Net payment due date (RPDDJ)
- `today`: Current date for calculations

---

### 2. Next Thursday Calculation

```sql
        CASE DAYNAME(CURRENT_DATE())
            WHEN 'Mon' THEN CURRENT_DATE() + 3
            WHEN 'Tue' THEN CURRENT_DATE() + 2
            WHEN 'Wed' THEN CURRENT_DATE() + 1
            WHEN 'Thu' THEN CURRENT_DATE()
            WHEN 'Fri' THEN CURRENT_DATE() + 6
            WHEN 'Sat' THEN CURRENT_DATE() + 5
            WHEN 'Sun' THEN CURRENT_DATE() + 4
        END AS next_thursday,
```

**Logic**: Calculates the next Thursday from today.

**Examples**:
- Monday Feb 16 → Add 3 days → Thursday Feb 19
- Wednesday Feb 18 → Add 1 day → Thursday Feb 19
- Friday Feb 20 → Add 6 days → Thursday Feb 26

---

### 3. Preliminary Payment Date Calculation

```sql
        CASE
            -- Overdue: next Thursday + 7 + 1 (Friday)
            WHEN CURRENT_DATE() >= RPDDJ THEN 
                CASE DAYNAME(CURRENT_DATE())
                    WHEN 'Mon' THEN CURRENT_DATE() + 3 + 7 + 1
                    ...
                END
            -- Late GL entry or due after Thursday cutoff
            WHEN DAYNAME(RPDICJ) IN ('Thu', 'Fri', 'Sat') OR DAYNAME(RPDDJ) IN ('Fri', 'Sat', 'Sun') THEN
                CASE DAYNAME(CURRENT_DATE())
                    WHEN 'Mon' THEN CURRENT_DATE() + 3 + 7 + 1
                    ...
                END
            -- Regular: next Thursday + 1 (Friday)
            ELSE 
                CASE DAYNAME(CURRENT_DATE())
                    WHEN 'Mon' THEN CURRENT_DATE() + 3 + 1
                    ...
                END
        END AS preliminary_payment_date,
```

**Three Scenarios**:

1. **Overdue** (Current ≥ Due): Next Thursday + 7 + 1 = Following Friday
2. **Late GL or After Cutoff**: 
   - GL on Thu/Fri/Sat (misses Wednesday robot)
   - Due on Fri/Sat/Sun (after Thursday cutoff)
   - Result: Next Thursday + 7 + 1 = Following Friday
3. **Regular**: Next Thursday + 1 = This Friday

---

### 4. First Friday After Due Date

```sql
        CASE DAYNAME(RPDDJ)
            WHEN 'Fri' THEN RPDDJ + 7
            WHEN 'Sat' THEN RPDDJ + 6
            WHEN 'Sun' THEN RPDDJ + 5
            WHEN 'Mon' THEN RPDDJ + 4
            WHEN 'Tue' THEN RPDDJ + 3
            WHEN 'Wed' THEN RPDDJ + 2
            WHEN 'Thu' THEN RPDDJ + 1
        END AS first_friday_after_due
```

**Purpose**: Calculate the first Friday that comes AFTER the due date.

**Examples**:
- Due: Saturday 3/21 → Next Friday: 3/21 + 6 = Friday 3/27
- Due: Wednesday 3/11 → Next Friday: 3/11 + 2 = Friday 3/13
- Due: Friday 2/21 → Next Friday: 2/21 + 7 = Friday 2/28

---

### 5. Data Source and Filter

```sql
    FROM WORLD_PRODUCTION.WORLD.F0411
    WHERE RPAAP > 0 
      AND RPPST <> '#'
      {world_voucher_clause}
),
```

**Filter Conditions**:
- `RPAAP > 0`: Invoice has outstanding balance
- `RPPST <> '#'`: Exclude invoices "In payment process"

---

### 6. Final Payment Date Decision

```sql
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
```

**Critical Rule**: 
- If preliminary payment ≤ due date → Use first Friday AFTER due date
- Otherwise → Use preliminary payment date

**Example**:
- Preliminary: Feb 27
- Due: Mar 21
- Feb 27 ≤ Mar 21? YES
- Final Payment: First Friday after Mar 21 = **Mar 27**

---

### 7. UNION ALL - Dual Source Tables

```sql
UNION ALL

SELECT 
    voucher AS "Voucher",
    reg_date AS "Register Date",
    due_date AS "Due Date",
    
    CASE 
        WHEN preliminary_payment_date <= due_date THEN first_friday_after_due
        ELSE preliminary_payment_date
    END AS "Payment Date"
    
FROM e1_data;
```

**Purpose**: Combines results from:
- `WORLD_PRODUCTION.WORLD.F0411`
- `E1_PRODUCTION.E1.F0411`

**UNION ALL**: Keeps all rows without deduplication (faster, assumes unique vouchers).

---

## Complete Workflow Examples

### Example 1: Regular Payment
```
Input:
- GL Date: Tuesday, January 27, 2026
- Due Date: Wednesday, March 11, 2026
- Today: Wednesday, February 18, 2026

SQL Execution:
1. next_thursday = Feb 18 + 1 = Feb 19
2. GL 1/27 is Mon (not late)
3. Due 3/11 is Wed (not after Thu cutoff)
4. preliminary_payment_date = Feb 19 + 1 = Feb 20 (Friday)
5. first_friday_after_due (from 3/11 Wed) = 3/11 + 2 = Mar 13
6. Is Feb 20 <= Mar 11? YES
7. Payment Date = Mar 13 (Friday)

Timeline:
- Jan 27: Invoice entered
- Feb 18-19: Would normally process but due date not reached
- Wed Mar 11: Robot processes (due date reached)
- Thu Mar 12: Internal processing
- Fri Mar 13: Payment date provided to vendor (2 days after due)
```

### Example 2: Due After Thursday Cutoff
```
Input:
- GL Date: Monday, January 27, 2026
- Due Date: Saturday, March 21, 2026
- Today: Wednesday, February 18, 2026

SQL Execution:
1. next_thursday = Feb 19
2. GL 1/27 is Mon (not late)
3. Due 3/21 is Sat (after Thu cutoff) ← TRIGGERED
4. preliminary_payment_date = Feb 19 + 7 + 1 = Feb 27 (Friday)
5. first_friday_after_due (from 3/21 Sat) = 3/21 + 6 = Mar 27
6. Is Feb 27 <= Mar 21? YES
7. Payment Date = Mar 27 (Friday)

Timeline:
- Jan 27: Invoice entered
- Feb 18: Robot sees invoice but due date hasn't passed
- Wed Mar 25: Robot processes after due date
- Thu Mar 26: Internal processing
- Fri Mar 27: Payment date provided to vendor (6 days after due)
```

### Example 3: Late GL Entry
```
Input:
- GL Date: Thursday, January 8, 2026
- Due Date: Saturday, February 21, 2026
- Today: Wednesday, February 18, 2026

SQL Execution:
1. next_thursday = Feb 19
2. GL 1/8 is Thu (late entry) ← TRIGGERED
3. Due 2/21 is Sat (after Thu cutoff) ← TRIGGERED
4. preliminary_payment_date = Feb 19 + 7 + 1 = Feb 27 (Friday)
5. first_friday_after_due (from 2/21 Sat) = 2/21 + 6 = Feb 27
6. Is Feb 27 <= Feb 21? NO
7. Payment Date = Feb 27 (Friday)

Timeline:
- Thu Jan 8: Invoice entered (misses Wed Jan 7 robot)
- Jan-Feb: Multiple robot runs but due date not passed
- Wed Feb 25: Robot processes after due date
- Thu Feb 26: Internal processing
- Fri Feb 27: Payment date provided to vendor (6 days after due)
```

### Example 4: Due Before Thursday
```
Input:
- GL Date: Monday, January 12, 2026
- Due Date: Saturday, February 28, 2026
- Today: Wednesday, February 18, 2026

SQL Execution:
1. next_thursday = Feb 19
2. GL 1/12 is Mon (not late)
3. Due 2/28 is Sat (after Thu cutoff) ← TRIGGERED
4. preliminary_payment_date = Feb 19 + 7 + 1 = Feb 27 (Friday)
5. first_friday_after_due (from 2/28 Sat) = 2/28 + 6 = Mar 6
6. Is Feb 27 <= Feb 28? YES
7. Payment Date = Mar 6 (Friday)

Timeline:
- Jan 12: Invoice entered
- Wed Mar 4: Robot processes after due date
- Thu Mar 5: Internal processing
- Fri Mar 6: Payment date provided to vendor (6 days after due)
```