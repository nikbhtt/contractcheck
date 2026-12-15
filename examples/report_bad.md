# Data contract check: orders_daily

Contract v1.2, 40 rows, 28 checks: **failed** (9 errors, 1 warnings).

| Severity | Check | Column | Rows | Problem | Examples |
|---|---|---|---|---|---|
| error | column.unique | order_id | 2 | 2 row(s) share a value that should be unique | row 3: `ORD-100102`; row 4: `ORD-100102` |
| error | column.pattern | customer_email | 1 | 1 value(s) do not match /[^@\s]+@[^@\s]+\.[a-z]{2,}/ | row 6: `n***` |
| error | column.type | order_date | 1 | 1 value(s) are not a valid date | row 9: `2026-02-30` |
| error | column.allowed | status | 1 | 1 value(s) not in the allowed list | row 12: `returned` |
| error | column.type | quantity | 1 | 1 value(s) are not a valid integer | row 15: `2.5` |
| error | column.required | amount | 1 | 1 empty value(s) in required column | row 21: (empty) |
| error | column.range | amount | 1 | 1 value(s) outside [0, 100000] | row 18: `-120.00` |
| error | column.allowed | currency | 1 | 1 value(s) not in the allowed list | row 24: `GBP` |
| warn | column.range | discount_pct | 1 | 1 value(s) outside [0, 60] | row 25: `75` |
| error | dataset.primary_key | - | 2 | 2 duplicate and 0 empty key(s) on (order_id) | row 3: `ORD-100102`; row 4: `ORD-100102` |
