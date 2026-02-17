# Payment Schedule Logic - SQL Documentation

## Overview

**Objective**: Calculate expected payment dates for invoices based on a weekly payment cycle.

**Business Rules**:
- Robot runs every **Wednesday** to process invoices
- **Thursday is the cutoff**: Due dates after Thursday are pushed to next cycle
- Payments execute every **Friday** (day after cutoff day)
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
- `RPAAP > 0`: Invoice has positive amount
- `RPPST <> '#'`: Exclude invoices "In payment process" (Invoice is not registered for this)

---

### 5. Payment Date Decision Logic

```sql
SELECT 
    voucher AS "Voucher",
    gl_date AS "Register Date",
    due_date AS "Due Date",
    
    CASE
        -- Overdue: Next Thursday + 7 days + 1 (Friday)
        WHEN is_overdue = 1 THEN next_thursday + 7 + 1
            
        -- Late GL entry OR due after Thursday: Push to next cycle + 1 (Friday)
        WHEN late_gl_entry = 1 OR due_after_thursday = 1 THEN next_thursday + 7 + 1
            
        -- Regular payment: Next Thursday + 1 (Friday)
        ELSE next_thursday + 1
    END AS "Payment Date"
    
FROM payment_logic
```

**Decision Tree**:

1. **WHEN is_overdue = 1 THEN next_thursday + 7 + 1**
   - Overdue invoices skip one cycle
   - Allows time for investigation and approval
   - Example: Today is Mon Feb 16 → Next Thu Feb 19 + 7 + 1 = **Fri Feb 27**

2. **WHEN late_gl_entry = 1 OR due_after_thursday = 1 THEN next_thursday + 7 + 1**
   - Late GL entries missed current robot run
   - Due dates after Thursday cutoff cannot make current payment
   - Both scenarios push to next week's Friday
   - Example: GL on Thu Feb 5 → Next Thu Feb 12 + 7 + 1= **Fri Feb 20**

3. **ELSE next_thursday + 1**
   - Normal processing path
   - Invoice entered Sun-Wed, due Sun-Thu
   - Robot processes Wed → Pays Fri
   - Example: GL Mon Feb 2, Due Thu Feb 12 → **Fri Feb 19**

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
6. Payment Date = next_thursday + 1 = Feb 12 + 1 = Feb 13 (Friday) ✓

Timeline:
- Mon Feb 2: Invoice entered
- Wed Feb 11: Robot processes invoice
- Thu Feb 12: Internal processing
- Fri Feb 13: Payment date provided to vendor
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
5. Payment Date = next_thursday + 7 + 1 = Feb 12 + 7 + 1 = Feb 20 (Friday)

Timeline:
- Thu Feb 5: Invoice entered (too late for Wed Feb 4 robot)
- Wed Feb 11: Robot runs but invoice not eligible
- Wed Feb 18: Robot processes invoice
- Thu Feb 19: Internal processing
- Fri Feb 20: Payment date provided to vendor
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
6. Payment Date = next_thursday + 7 + 1 = Feb 12 + 7 + 1 = Feb 20 (Friday)

Timeline:
- Mon Feb 2: Invoice entered
- Wed Feb 11: Robot sees invoice but due date is Fri (after Thu cutoff)
- Wed Feb 18: Robot processes for next cycle
- Thu Feb 19: Internal processing
- Fri Feb 20: Payment date provided to vendor (before Fri due date)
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
4. Payment Date = next_thursday + 7 + 1 = Feb 19 + 7 + 1 = Feb 27 (Friday)

Timeline:
- Dec 19, 2025: Invoice entered
- Dec 31, 2025: Invoice due date passed
- Wed Feb 18, 2026: Robot processes overdue invoice
- Thu Feb 19: Internal processing (skipped this week for review)
- Wed Feb 25: Robot processes for payment
- Thu Feb 26: Internal processing
- Fri Feb 27: Payment date provided to vendor

Rationale:
- Invoice significantly overdue (47 days)
- Skip immediate Thursday for review/approval
- +7 days provides buffer for investigation
```

---