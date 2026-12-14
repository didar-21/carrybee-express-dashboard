"""Page 6 - SQL Assessment: the six questions, run live against PostgreSQL.

Public visitors can read, copy and edit the SQL, but only the predefined queries run unless
ALLOW_CUSTOM_SQL=true. Custom SQL is then still limited to one SELECT, inside a READ ONLY
transaction with a statement timeout."""
import pandas as pd
import streamlit as st

from components.data_tables import csv_button
from components.header import card, insight, note, page_header
from components.progress import rate_rows_html, segmented_html
from config.database import safe_error
from config.settings import ALLOW_CUSTOM_SQL, CACHE_TTL_SECONDS
from services.sql_service import load_questions, run_part, validate_select


@st.cache_data(ttl=CACHE_TTL_SECONDS, show_spinner=False)
def _run_cached(sql: str) -> pd.DataFrame:
    return run_part(sql)


questions = load_questions()
page_header("Assessment", "SQL Assessment · Q1–Q6",
            "Every result below is produced now by running the query text shown against PostgreSQL. "
            "Nothing is hardcoded.", chip="Read-only · SELECT only")

# ---------------------------------------------------------------- run everything once
results: dict[str, dict[str, pd.DataFrame]] = {}
errors: dict[str, str] = {}
for q in questions:
    results[q.qid] = {}
    for p in q.parts:
        try:
            results[q.qid][p.key] = _run_cached(p.sql)
        except Exception as exc:
            errors[f"{q.qid}:{p.key}"] = safe_error(exc)


def _get(qid, key, col, row=0):
    try:
        return results[qid][key].iloc[row][col]
    except Exception:
        return None


summary = pd.DataFrame([
    ("Q1", "Overall delivery success rate", f"{_get('Q1', 'q1a', 'delivery_success_rate_pct')}%"),
    ("Q1", "Daily average return ratio", f"{_get('Q1', 'q1b', 'daily_avg_return_ratio_pct')}%"),
    ("Q1", "Orders that breached SLA",
     str(results["Q1"].get("q1c", pd.DataFrame()).query("route_type == 'All orders'")["sla_breached"].sum()
         if "q1c" in results["Q1"] else "–")),
    ("Q2", "Customers with > 1 delivered order in the last 7 days", str(_get("Q2", "q2a", "customers_gt1_delivered"))),
    ("Q3", "Customers with a delivery outside their registered city", str(_get("Q3", "q3a", "customers_mismatch_delivered"))),
    ("Q4", "Rider rows ranked in the top 3 per city", str(len(results["Q4"].get("q4", [])))),
    ("Q5", "Delivery men with tenure > 30 days and return ratio > 20%", str(len(results["Q5"].get("q5", [])))),
    ("Q6", "City Change orders / ultimately returned",
     f"{_get('Q6', 'q6b', 'city_change_orders')} / {_get('Q6', 'q6b', 'returned_orders')}"),
], columns=["Question", "Measure", "Answer"])
with card("summary", "Answers at a glance", "Pulled from the live query results below"):
    st.dataframe(summary, hide_index=True, width="stretch", key="sql_summary")
if errors:
    st.error("Some queries failed: " + "; ".join(f"{k} – {v}" for k, v in errors.items()))

st.write("")
def _glance(qid: str, res: dict[str, pd.DataFrame]) -> str:
    """Progress bars for the questions whose answers are real shares, read from the query results.
    Q2-Q5 return counts and lists, so they get none."""
    try:
        if qid == "Q1":
            a, b = res["q1a"].iloc[0], res["q1b"].iloc[0]
            allr = res["q1c"].query("route_type == 'All orders'").iloc[0]
            return rate_rows_html([
                dict(label="Delivery success rate (Q1A)", num=int(a["delivered_orders"]), den=int(a["total_orders"]),
                     color="var(--cb-delivered)"),
                dict(label="Daily average return ratio (Q1B)", frac=float(b["daily_avg_return_ratio_pct"]) / 100,
                     detail=f"mean of {int(b['days_with_orders'])} daily ratios", color="var(--cb-returned)"),
                dict(label="Orders that breached their SLA (Q1C)", num=int(allr["sla_breached"]),
                     den=int(allr["orders"]), color="var(--cb-breach)"),
            ], "var(--cb-breach)", "sq1", noun="", decimals=2)   # as the query results (no double rounding)
        if qid == "Q6":
            r = res["q6b"].iloc[0]
            return ('<div class="cb-panel-label">Final status of City Change orders (Q6B)</div>' + segmented_html(
                [dict(label="Delivered", count=int(r["delivered_orders"]), color="var(--cb-delivered)"),
                 dict(label="Returned", count=int(r["returned_orders"]), color="var(--cb-returned)"),
                 dict(label="Lost", count=int(r["lost_orders"]), color="var(--cb-lost)")],
                int(r["city_change_orders"]), key="sq6"))
    except (KeyError, IndexError, ValueError, TypeError):
        return ""
    return ""


SHORT = {"Q1": "Success & SLA", "Q2": "Repeat customers", "Q3": "City mismatch", "Q4": "Top 3 riders",
         "Q5": "Tenure & returns", "Q6": "City Change"}
tabs = st.tabs([f"{q.qid} · {SHORT.get(q.qid, q.title)}" for q in questions])
for q, tab in zip(questions, tabs):
    with tab:
        st.markdown(f"#### {q.qid}. {q.title}")
        st.markdown(f"**Question.** {q.question}")
        with st.expander("Assumptions and calculation notes", expanded=False):
            for a in q.assumptions:
                st.markdown(f"- {a}")
        res = results[q.qid]
        if q.interpret and len(res) == len(q.parts):
            st.markdown("**Interpretation**")
            for line in q.interpret(res):
                insight(line)
            glance = _glance(q.qid, res)
            if glance:
                st.write("")
                with card(f"{q.qid}_glance", "Result shares", "Drawn from the query results on this tab"):
                    st.markdown(glance, unsafe_allow_html=True)

        for p in q.parts:
            st.write("")
            with card(f"{q.qid}_{p.key}", f"{p.key.upper()} · {p.title}"):
                code_col, res_col = st.columns([1, 1.1], gap="medium")
                with code_col:
                    st.code(p.sql, language="sql", line_numbers=False, wrap_lines=True)
                    with st.expander("Edit this query", expanded=False):
                        edited = st.text_area("SQL", p.sql, height=260, key=f"sql_edit_{q.qid}_{p.key}",
                                              label_visibility="collapsed")
                        b1, b2 = st.columns(2)
                        run = b1.button("Run", key=f"sql_run_{q.qid}_{p.key}", icon=":material/play_arrow:",
                                        type="primary", width="stretch")
                        b2.download_button("Download .sql", edited.encode(), file_name=f"{q.qid.lower()}_{p.key}.sql",
                                           key=f"sql_dl_{q.qid}_{p.key}", width="stretch")
                        if not ALLOW_CUSTOM_SQL:
                            st.caption("This public deployment runs only the predefined query. Edits can be copied "
                                       "or downloaded and run elsewhere.")
                with res_col:
                    df = res.get(p.key)
                    custom_key = f"sql_custom_{q.qid}_{p.key}"
                    if run:
                        if ALLOW_CUSTOM_SQL and edited.strip() != p.sql.strip():
                            try:
                                validate_select(edited)
                                st.session_state[custom_key] = run_part(edited)
                            except ValueError as exc:
                                st.warning(str(exc))
                            except Exception as exc:
                                st.error(safe_error(exc))
                        else:
                            st.session_state.pop(custom_key, None)
                            _run_cached.clear()
                            try:
                                df = res[p.key] = _run_cached(p.sql)
                                st.toast(f"{q.qid} {p.key} re-executed", icon=":material/check:")
                            except Exception as exc:
                                st.error(safe_error(exc))
                    if custom_key in st.session_state:
                        df = st.session_state[custom_key]
                        st.caption("Result of your edited query")
                    if df is None:
                        st.error(errors.get(f"{q.qid}:{p.key}", "No result."))
                    else:
                        st.dataframe(df, hide_index=True, width="stretch", height=min(420, 38 + 35 * max(len(df), 1)),
                                     key=f"sql_res_{q.qid}_{p.key}")
                        c1, c2 = st.columns([2, 1], vertical_alignment="center")
                        c1.caption(f"{len(df):,} row(s)")
                        with c2:
                            csv_button(df, f"{q.qid}_{p.key}_result", key=f"sql_csv_{q.qid}_{p.key}")

st.write("")
note("Query files live in <code>sql/q1…q6*.sql</code>. Each statement runs on its own, inside a read-only "
     "transaction with a statement timeout. The dashboard pages use the same rules through the "
     "<code>vw_order_facts</code> view and <code>utils/calculations.py</code>; tests confirm the two agree.")
