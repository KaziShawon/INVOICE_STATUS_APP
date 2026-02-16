# Payment Schedule Logic - SQL Documentation

## Overview

**Objective**: Calculate expected payment dates for invoices based on a weekly payment cycle.

**Business Rules**:
- Robot runs every **Wednesday** to process invoices
- Payments execute every **Thursday** (day after robot run)
- **Thursday is the cutoff**: Due dates after Thursday are pushed to next cycle
- Late GL entries (Thu/Fri/Sat) miss current week's robot run

---

## SQL Structure

### 1. Common Table Expression (CTE) - Data Preparation

```sql
WITH payment_logic AS (
    SELECT 
        RPDOC AS voucher,
        RPDICJ AS gl_date,
        RPDDJ AS due_date,
        RPPST AS payment_status,
        CURRENT_DATE() AS today,
        DAYNAME(CURRENT_DATE()) AS today_name,
        DAYNAME(RPDICJ) AS gl_day_name,
        DAYNAME(RPDDJ) AS due_day_name,
```

**Purpose**: Extract and label key fields from F0411 table.

**Fields**:
- `voucher`: Invoice number (RPDOC)
- `gl_date`: Invoice registration date (RPDICJ)
- `due_date`: Net payment due date (RPDDJ)
- `today`: Current date for calculations
- `today_name`, `gl_day_name`, `due_day_name`: Day names for logic decisions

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
- Friday Feb 20 → Add 6 days → Thursday Feb 26
- Thursday Feb 19 → Add 0 days → Thursday Feb 19 (same day)

**Why DAYNAME?**: Avoids ambiguity with DAYOFWEEK numbering (which varies by database configuration).

---

### 3. Business Flags

```sql
        -- Check if invoice is overdue
        CASE WHEN CURRENT_DATE() >= RPDDJ THEN 1 ELSE 0 END AS is_overdue,
        
        -- Check if GL date is Thu/Fri/Sat (misses Wednesday robot)
        CASE WHEN DAYNAME(RPDICJ) IN ('Thu', 'Fri', 'Sat') THEN 1 ELSE 0 END AS late_gl_entry,
        
        -- Check if due date is Fri/Sat/Sun (after Thursday cutoff)
        CASE WHEN DAYNAME(RPDDJ) IN ('Fri', 'Sat', 'Sun') THEN 1 ELSE 0 END AS due_after_thursday
```

**is_overdue**: Flags invoices past their due date (require expedited processing).

**late_gl_entry**: Flags invoices entered Thu/Fri/Sat:
- Robot runs **Wednesday morning**
- Invoices entered Thursday or later miss that week's robot run
- Must wait for next Wednesday's robot

**due_after_thursday**: Flags invoices due Fri/Sat/Sun:
- Thursday is payment day AND cutoff day
- Invoices due after Thursday cannot be paid in current cycle
- Example: Due Friday Feb 13 cannot be paid Thursday Feb 12

---

### 4. Data Source and Filter

```sql
    FROM WORLD_PRODUCTION.WORLD.F0411
    WHERE RPAAP > 0 
      AND RPPST <> '#'
      {world_voucher_clause}
)
```

**Filter Conditions**:
- `RPAAP > 0`: Invoice has outstanding balance
- `RPPST <> '#'`: Exclude invoices "In payment process" (already being processed)

---

### 5. Payment Date Decision Logic

```sql
SELECT 
    voucher AS "Voucher",
    gl_date AS "Register Date",
    due_date AS "Due Date",
    
    CASE
        -- Overdue: Next Thursday + 7 days (skip one cycle for processing)
        WHEN is_overdue = 1 THEN next_thursday + 7
            
        -- Late GL entry OR due after Thursday: Push to next cycle
        WHEN late_gl_entry = 1 OR due_after_thursday = 1 THEN next_thursday + 7
            
        -- Regular payment: Next Thursday
        ELSE next_thursday
    END AS "Payment Date"
    
FROM payment_logic
```

**Decision Tree**:

1. **WHEN is_overdue = 1 THEN next_thursday + 7**
   - Overdue invoices skip one cycle
   - Allows time for investigation and approval
   - Example: Today is Mon Feb 16 → Next Thu Feb 19 + 7 = **Thu Feb 26**

2. **WHEN late_gl_entry = 1 OR due_after_thursday = 1 THEN next_thursday + 7**
   - Late GL entries missed current robot run
   - Due dates after Thursday cutoff cannot make current payment
   - Both scenarios push to next week's Thursday
   - Example: GL on Thu Feb 5 → Next Thu Feb 12 + 7 = **Thu Feb 19**

3. **ELSE next_thursday**
   - Normal processing path
   - Invoice entered Sun-Wed, due Sun-Thu
   - Robot processes Wed → Pays Thu
   - Example: GL Mon Feb 2, Due Thu Feb 12 → **Thu Feb 12**

---

## Complete Workflow Examples

### Example 1: Regular Payment
```
Input:
- GL Date: Monday, February 2, 2026
- Due Date: Thursday, February 12, 2026
- Today: Monday, February 9, 2026

SQL Execution:
1. today_name = 'Mon', gl_day_name = 'Mon', due_day_name = 'Thu'
2. next_thursday = Feb 9 + 3 = Feb 12
3. is_overdue = 0 (Feb 9 < Feb 12)
4. late_gl_entry = 0 ('Mon' NOT IN ('Thu','Fri','Sat'))
5. due_after_thursday = 0 ('Thu' NOT IN ('Fri','Sat','Sun'))
6. Payment Date = next_thursday = Feb 12 ✓

Timeline:
- Mon Feb 2: Invoice entered
- Wed Feb 11: Robot processes invoice
- Thu Feb 12: Payment executed
```

### Example 2: Late GL Entry
```
Input:
- GL Date: Thursday, February 5, 2026
- Due Date: Thursday, February 12, 2026
- Today: Friday, February 6, 2026

SQL Execution:
1. today_name = 'Fri', gl_day_name = 'Thu', due_day_name = 'Thu'
2. next_thursday = Feb 6 + 6 = Feb 12
3. is_overdue = 0
4. late_gl_entry = 1 ('Thu' IN ('Thu','Fri','Sat')) ← TRIGGERED
5. Payment Date = next_thursday + 7 = Feb 12 + 7 = Feb 19 ✓

Timeline:
- Thu Feb 5: Invoice entered (too late for Wed Feb 4 robot)
- Wed Feb 11: Robot runs but invoice not eligible yet
- Wed Feb 18: Robot processes invoice
- Thu Feb 19: Payment executed
```

### Example 3: Due After Cutoff
```
Input:
- GL Date: Monday, February 2, 2026
- Due Date: Friday, February 13, 2026
- Today: Monday, February 9, 2026

SQL Execution:
1. today_name = 'Mon', gl_day_name = 'Mon', due_day_name = 'Fri'
2. next_thursday = Feb 9 + 3 = Feb 12
3. is_overdue = 0
4. late_gl_entry = 0
5. due_after_thursday = 1 ('Fri' IN ('Fri','Sat','Sun')) ← TRIGGERED
6. Payment Date = next_thursday + 7 = Feb 12 + 7 = Feb 19 ✓

Timeline:
- Mon Feb 2: Invoice entered
- Wed Feb 11: Robot sees invoice but due date is Fri (after Thu cutoff)
- Thu Feb 12: Cannot pay (due date is later)
- Wed Feb 18: Robot processes for next cycle
- Thu Feb 19: Payment executed (before Fri due date)
```

### Example 4: Overdue Invoice
```
Input:
- GL Date: December 19, 2025
- Due Date: December 31, 2025
- Today: Monday, February 16, 2026

SQL Execution:
1. today_name = 'Mon'
2. next_thursday = Feb 16 + 3 = Feb 19
3. is_overdue = 1 (Feb 16 >= Dec 31) ← TRIGGERED
4. Payment Date = next_thursday + 7 = Feb 19 + 7 = Feb 26 ✓

Rationale:
- Invoice is significantly overdue (46+ days)
- Skip immediate Thursday to allow for review/approval
- Schedule for following Thursday
```

---

## UNION ALL - Dual Source Tables

```sql
UNION ALL

-- E1 Production
SELECT 
    voucher AS "Voucher",
    gl_date AS "Register Date", 
    due_date AS "Due Date",
    
    CASE
        WHEN is_overdue = 1 THEN next_thursday + 7
        WHEN late_gl_entry = 1 OR due_after_thursday = 1 THEN next_thursday + 7
        ELSE next_thursday
    END AS "Payment Date"
    
FROM (
    SELECT 
        RPDOC AS voucher,
        RPDICJ AS gl_date,
        RPDDJ AS due_date,
        ...
    FROM E1_PRODUCTION.E1.F0411
    WHERE RPAAP > 0 
      AND RPPST <> '#'
      {e1_voucher_clause}
) AS payment_logic;
```

**Purpose**: Combines results from two production databases:
- `WORLD_PRODUCTION.WORLD.F0411`
- `E1_PRODUCTION.E1.F0411`

**UNION ALL** (not UNION):
- Keeps all rows from both sources (no deduplication)
- Faster performance (no duplicate checking)
- Assumes vouchers are unique across systems

---

## Key Design Decisions

### Why DAYNAME instead of DAYOFWEEK?

**Problem**: DAYOFWEEK numbering varies:
- Default Snowflake: Sunday=1, Monday=2, ..., Saturday=7
- With WEEK_START=1: Monday=0, Tuesday=1, ..., Sunday=6
- Different databases use different systems

**Solution**: Use DAYNAME('2026-02-16') → 'Mon'
- Explicit day names eliminate ambiguity
- Code is self-documenting
- No parameter dependencies

### Why +7 days for overdue?

**Business Requirement**: Overdue invoices need additional processing time:
- Review why payment was missed
- Verify invoice validity
- Get approval from management
- One week provides buffer for these checks

### Why separate late_gl_entry and due_after_thursday?

**Different business scenarios**:
- **late_gl_entry**: Invoice created too late for current robot cycle (operational)
- **due_after_thursday**: Due date timing doesn't align with payment schedule (contractual)

Both result in +7 delay, but tracking separately enables reporting and analysis.

---

## Testing and Validation

**Verification Query**:
```sql
-- Test for today: Monday, February 16, 2026
SELECT 
    'Test Case' AS scenario,
    'Mon' AS today_name,
    CASE 'Mon'
        WHEN 'Mon' THEN CURRENT_DATE() + 3
    END AS calculated_thursday,
    '2026-02-19'::DATE AS expected_thursday,
    
    -- Overdue test
    '2026-02-19'::DATE + 7 AS calculated_overdue_payment,
    '2026-02-26'::DATE AS expected_overdue_payment;
```

**Expected Results**:
- Next Thursday: Feb 19, 2026
- Overdue Payment: Feb 26, 2026

---

## Performance Considerations

1. **CTE vs Subquery**: CTE improves readability; Snowflake optimizes both equally
2. **DAYNAME Function**: Minimal overhead; calculated once per row
3. **CASE Statements**: Short-circuit evaluation (stops at first match)
4. **Indexing Recommendations**: 
   - Index on `RPDDJ` (due_date filtering)
   - Index on `RPPST` (payment status filtering)
   - Composite index on `(RPAAP, RPPST)` for WHERE clause

---

## Maintenance Notes

**To change payment day from Thursday to another day**:
1. Update `next_thursday` calculation to target new day
2. Update `late_gl_entry` logic (robot day - 1)
3. Update `due_after_thursday` to new cutoff day

**To change robot day from Wednesday**:
1. Update `late_gl_entry` day list
2. Document new cycle in comments
3. Test all scenarios with new timing