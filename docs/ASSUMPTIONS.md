# Business rules, assumptions and data facts

Every rule below was checked against the data before it was used (`python -m database.audit`,
`database/validation.sql`). The rules are implemented once in SQL (`vw_order_facts`, `sql/q*.sql`)
and once in Python (`utils/calculations.py`); `tests/test_sql_logic.py` proves they agree.

## Verified data facts

| Fact | Evidence |
|---|---|
| 180 customers, 48 delivery men, 700 orders, 4,052 log rows | Row counts; no missing values, no duplicates, no orphan keys |
| Final statuses are exactly `Delivery` (473), `Return` (188), `Lost` (39) | `orders.order_status` |
| `order_pickup_date` equals the *Picked* log time | 700 / 700 orders |
| `order_delivery_date` equals the last log time, for every outcome | 700 / 700 orders |
| The last log status equals `order_status` | 700 / 700 orders |
| Every address has the form `area, zone, city` | 180 / 180; 0 malformed |
| City Change = Hold log "City Change processed. Delivery City: X -> Y. Reason: R" | 111 log rows on 111 distinct orders; the other 165 Hold logs are "Customer Unreachable" |
| `orders.delivery_city` is the final city (the `Y` above) | 111 / 111 City Change orders |
| 22 orders were picked up before the assigned rider's `joining_date` | Reported, data unchanged (see Q5) |
| Data window | Pickups 1 Mar – 17 Apr 2026; closures 2 Mar – 21 Apr 2026 05:16 |

## Assumptions (where the assessment is not explicit)

These are choices, not rules given by the assessment. Each is shown on the SQL Assessment page.

1. **Success = `Delivery` only.** Return and Lost are not successes. All orders are closed, so the denominator is all orders.
2. **Aging = `order_delivery_date − order_pickup_date`.** The SLA clock starts at pickup, when the carrier takes custody,
   and stops at the final outcome.
3. **SLA applies to every order, including Return and Lost.** Their final timestamp is the closure time; a slow return or
   loss is a breach. Delivered-only: 168 breaches; all outcomes: 282 (Q1d shows the split).
4. **Breach is strictly greater than the SLA.** Exactly 24 h 00 m 00 s is within SLA.
5. **Same city compares `pickup_city` with the final `delivery_city`.**
6. **Reporting date is `order_delivery_date`** (closure day) for date filters, daily charts and the daily return ratio.
7. **Daily return ratio** = returns closed that day ÷ orders closed that day. The **daily average** is the simple mean over
   the 51 days with at least one order (28.55 %); the pooled return rate is 26.86 %. Days without orders are not counted
   as 0 %.
8. **Q2 "last 7 days"** is anchored to the latest `order_delivery_date` (21 Apr 2026 05:16:38), because the data is
   historical. Window = (anchor − 7 days, anchor]: lower bound exclusive, upper inclusive. "Received" = delivered.
   Sensitivity: calendar-day window gives 22 instead of 23; any outcome gives 34.
9. **Q3 registered city** = third comma-separated part of `address`, trimmed. "Received" = delivered (66 customers);
   any outcome gives 85. Malformed addresses would be excluded and listed (there are none).
10. **Q4** uses `ROW_NUMBER()` to select up to three assigned riders per delivery city. Rank by delivered orders,
    then higher success rate, fewer SLA breaches, and lower rider ID (36 rows across 12 cities).
11. **Q5 tenure** = latest `order_delivery_date` as a date (21 Apr 2026) − `joining_date` as a date, in days.
    **Return ratio** = returned ÷ all assigned orders. Both thresholds are strict.
12. **Q6** identifies City Change by description text, keeps one row per order (`DISTINCT ON`, first event), takes the
    reason after "Reason:", the final status from `orders`, and aging/SLA as in Q1.
13. **Dashboard rankings** of riders exclude riders with fewer than 5 orders from "lowest performing" (small samples make
    ratios unstable); weekly trends omit weeks with fewer than 10 orders; the "highest daily return ratio" note uses days
    with at least 5 orders. The full tables still include everyone.

## Theme switching (implementation note)

The toolbar keeps the Dark/Light choice in the URL (`?theme=`). CSS variables and a Plotly template style the
dashboard. Native widgets and data grids use the colors defined in `.streamlit/config.toml`. The toolbar applies
Streamlit's native theme action in place, so switching themes preserves your filters and the current page.
