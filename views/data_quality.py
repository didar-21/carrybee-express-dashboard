"""Page 7 - Data Quality / About: live integrity checks, methodology and definitions."""
import pandas as pd
import streamlit as st

from components.data_tables import data_table
from components.header import card, findings, note, page_header
from components.kpi_cards import hero_row, stat_strip
from components.progress import kpi_meter, segmented_html
from config.database import safe_error
from services import analytics_service as svc
from services import quality_service as q
from utils.formatting import fmt_dt, fmt_int
from utils.theme import tokens

page_header("Data & method", "Can these numbers be trusted?",
            "Live checks on the source tables, plus how every figure is defined.")

try:
    counts = svc.load_table_counts()
    checks = q.integrity_checks()
    missing = q.missing_values()
    dups = q.duplicates()
    last = svc.load_last_import()
except Exception as exc:
    st.error(f"Could not run the checks: {safe_error(exc)}")
    st.stop()

status = svc.connection_status()
fails = int((checks["result"] == "FAIL").sum())
notes = int((checks["result"] == "NOTE").sum())
passes = len(checks) - fails - notes
c = dict(zip(counts["table_name"], counts["rows"]))
t = tokens()
total_rows = sum(int(v or 0) for v in c.values())
n_missing = int(missing["missing"].sum()) if len(missing) else 0
n_dupkeys = int(dups["duplicate_primary_keys"].sum()) if "duplicate_primary_keys" in dups else 0
hero_row([
    dict(label="Integrity checks passed", value=f"{passes}/{len(checks)}", color=t["good_text"], key="dq_h1", tag="Checks",
         meter=kpi_meter(passes, len(checks), "var(--cb-good-text)", "dq_pass", "Integrity checks passed"),
         detail=f"<b>{fails}</b> failures · <b>{notes}</b> documented notes",
         help_text="Live checks from database/validation.sql; failing_rows = 0 is a pass."),
    dict(label="Rows loaded unchanged", value=fmt_int(total_rows), color=t["highlight"], key="dq_h2", tag="Source",
         detail="4 workbooks → 4 tables, loaded as-is",
         help_text="Total rows across customers, delivery_men, orders and order_logs."),
    dict(label="Missing cells", value=fmt_int(n_missing), color=t["returned"], key="dq_h3", tag="Gaps",
         detail=f"<b>{fmt_int(n_dupkeys)}</b> duplicate primary keys",
         help_text="NULL or blank cells across all tables; see the per-column breakdown below."),
])
stat_strip([
    dict(label="customers", value=fmt_int(c.get("customers")), help="rows"),
    dict(label="delivery_men", value=fmt_int(c.get("delivery_men")), help="rows"),
    dict(label="orders", value=fmt_int(c.get("orders")), help="rows"),
    dict(label="order_logs", value=fmt_int(c.get("order_logs")), help="rows (events, not orders)"),
], key="dq")
findings([
    f"**{passes} of {len(checks)}** integrity checks pass; " + (f"**{fails}** need attention." if fails else "none fail."),
    f"**{fmt_int(n_missing)}** missing cells and **{fmt_int(n_dupkeys)}** duplicate keys across the source tables.",
    "Every figure in the dashboard is computed live from these tables; nothing is hardcoded.",
], title="Trust at a glance")
st.write("")

c1, c2 = st.columns([1.5, 1], gap="medium")
with c1:
    with card("checks", "Health checks", "From database/validation.sql · zero failing rows = pass"):
        st.markdown(segmented_html([dict(label="Pass", count=passes, color="var(--cb-good-text)"),
                                    dict(label="Note", count=notes, color="var(--cb-warn-text)"),
                                    dict(label="Fail", count=fails, color="var(--cb-bad-text)")],
                                   len(checks), key="dq_seg", unit="checks"), unsafe_allow_html=True)
        data_table(checks[["n", "result", "check_name", "failing_rows", "severity"]], key="dq_checks",
                   export_name="integrity_checks", height=705, column_config={
                       "n": st.column_config.NumberColumn("#", width="small"), "result": "Result",
                       "check_name": st.column_config.TextColumn("Check", width="large"),
                       "failing_rows": "Failing rows", "severity": "Severity"})
with c2:
    with card("missing", "Gaps in the data", "Empty or NULL cells per table"):
        m = missing.groupby("table_name", sort=False)["missing"].sum().reset_index()
        data_table(m, key="dq_missing", column_config={"table_name": "Table", "missing": "Missing cells"})
        with st.expander("Per column"):
            st.dataframe(missing, hide_index=True, width="stretch", key="dq_missing_cols")
    with card("dups", "Repeats", "Duplicate keys, and rows identical apart from the key"):
        data_table(dups, key="dq_dups", column_config={
            "table_name": "Table", "duplicate_primary_keys": "Duplicate keys",
            "duplicate_rows_excluding_key": "Identical rows (excl. key)"})
    with card("conn", "Source and freshness"):
        rows = [("Status", "Connected" if status.get("ok") else "Unavailable"),
                ("Provider", status.get("provider", "–")), ("Database", str(status.get("database", "–"))),
                ("Server", status.get("version", "–")), ("SSL", status.get("ssl", "–")),
                ("Last import", fmt_dt(last.iloc[0]["imported_at"]) if len(last) else "–"),
                ("Dashboard cache refreshed", fmt_dt(svc.last_refresh()))]
        st.dataframe(pd.DataFrame(rows, columns=["Item", "Value"]), hide_index=True, width="stretch", key="dq_conn")
        st.caption("Credentials are never displayed. The app connects with DATABASE_URL from Streamlit Secrets.")

note("<b>Notes explained.</b> 22 orders were picked up before the assigned rider's joining_date (check 18). "
     "The data is used as recorded; it affects how tenure in Q5 should be read, not the counts.")

st.write("")
t1, t2, t3, t4 = st.tabs(["Methodology", "KPI definitions", "SLA & business rules", "Technology"])
with t1:
    st.markdown("""
1. **Audit** – the four Excel files were profiled in pandas (`python -m database.audit` → `docs/AUDIT_REPORT.md`):
   types, missing values, duplicates, keys, foreign keys, statuses, date order, address structure, City Change events.
2. **Load** – `python -m database.import_data` validates the files, then loads `customers → delivery_men → orders →
   order_logs` with COPY in **one transaction**, verifies row counts and foreign keys, and records a file hash so the
   same data is never imported twice.
3. **Model** – raw tables keep the source columns and values. Two views add derived fields:
   `vw_city_change_events` (one parsed City Change per order) and `vw_order_facts` (one row per order with aging,
   SLA and City Change flags).
4. **Analyse** – the six assessment queries (`sql/`) run on the raw tables; dashboard pages use `vw_order_facts`
   and the same rules in `utils/calculations.py`. Automated tests check both paths return identical numbers.
""")
with t2:
    st.markdown("""
| KPI | Definition |
|---|---|
| Total orders | Distinct `order_id` in `orders` (log rows are never counted as orders) |
| Delivered / Returned / Lost | Orders whose final `order_status` is Delivery / Return / Lost |
| Delivery success rate | Delivered ÷ all orders |
| Return rate | Returned ÷ all orders |
| Daily return ratio | Returns closed that day ÷ orders closed that day |
| Daily average return ratio | Mean of the daily ratios over days with ≥ 1 order |
| Aging hours | `order_delivery_date − order_pickup_date` |
| SLA breach | Aging > 24 h (same city) or > 48 h (outside city) |
| SLA breach rate | Breaches ÷ all orders |
| Rider return ratio | Rider's returned orders ÷ rider's assigned orders |
| Tenure | Latest `order_delivery_date` (as a date) − `joining_date`, in days |
| City Change orders | Distinct orders with a log whose description contains "City Change" |

Ratios with a zero denominator are shown as “–”, never as 0 %.
""")
with t3:
    st.markdown("""
* **Same city vs outside city** compares `pickup_city` with the final `delivery_city`. For City Change orders that is
  the new city (verified: the "to" city equals `orders.delivery_city` for every City Change order).
* **The SLA clock** starts at pickup (`order_pickup_date` = the *Picked* log for every order) and stops at the final
  outcome (`order_delivery_date` = the last log for every order).
* **Return and Lost orders are SLA-checked too.** Their final timestamp is the closure time; a slow return or loss is
  counted as a breach. The SQL page shows the split by status, so the delivered-only figure is also available.
* **Breach is strict**: closing at exactly 24 h 00 m 00 s is within SLA.
* **Reporting date** for filters and daily charts is the closure date (`order_delivery_date`).
* **"Last 7 days"** (Q2) is anchored to the latest `order_delivery_date` because the data is historical.
""")
with t4:
    st.markdown("""
| Layer | Technology |
|---|---|
| App | Python 3.12, Streamlit (multipage via `st.navigation`) |
| Data | pandas, NumPy |
| Charts | Plotly (Graph Objects), CVD-validated palette |
| Database | PostgreSQL on Neon, SQLAlchemy 2 + psycopg 3, read-only transactions |
| Import | openpyxl, psycopg COPY, single-transaction load |
| Tests | pytest (calculations, validators, SQL vs pandas parity) |
| Hosting | GitHub + Streamlit Community Cloud, secrets in Streamlit Secrets |
""")
