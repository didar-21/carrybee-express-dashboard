# KPI Validation Report

Generated 2026-12-16 23:27 by `python -m database.validate_kpis` against the configured database. *Expected* is computed in pandas directly from the four Excel files, without the database. *SQL* is the assessment query output. *Dashboard* is the code path the pages use (`vw_order_facts` + `utils/calculations.py`). "–" means that KPI is not a direct output of an assessment query.

| KPI | Expected (pandas on Excel) | Actual: SQL | Actual: dashboard | Status |
|---|---|---|---|---|
| Total orders | 700 | 700 | 700 | PASS |
| Delivered orders | 473 | 473 | 473 | PASS |
| Returned orders | 188 | – | 188 | PASS |
| Lost orders | 39 | – | 39 | PASS |
| Delivery success rate % | 67.57 | 67.57 | 67.57 | PASS |
| Daily average return ratio % | 28.55 | 28.55 | 28.55 | PASS |
| SLA breaches | 282 | 282 | 282 | PASS |
| Q2 customers > 1 delivered (7 days) | 23 | 23 | 23 | PASS |
| Q3 customers with city mismatch | 66 | 66 | 66 | PASS |
| Q4 top-3 rows | 36 | 36 | 36 | PASS |
| Q5 flagged delivery men | 32 | 32 | 32 | PASS |
| Q6 City Change orders | 111 | 111 | 111 | PASS |
| Q6 City Change orders returned | 26 | 26 | 26 | PASS |

**Result: 13/13 KPIs agree across all three paths.**
