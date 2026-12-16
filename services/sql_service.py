"""The six SQL assessment questions: loading, guarded execution and interpretation.

Query text lives in sql/q*.sql. Each file holds one or more statements, each introduced
by a marker line:   -- @part: <key> | <title>
Results are never hardcoded: interpretations are built from the returned rows.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable

import pandas as pd

from config.database import read_sql
from config.settings import SQL_DIR

PART_MARKER = re.compile(r"^--\s*@part:\s*(?P<key>\w+)\s*\|\s*(?P<title>.+?)\s*$", re.M)


@dataclass
class QueryPart:
    key: str
    title: str
    sql: str


@dataclass
class Question:
    qid: str
    file: str
    title: str
    question: str
    assumptions: list[str]
    header: str = ""
    parts: list[QueryPart] = field(default_factory=list)
    interpret: Callable[[dict[str, pd.DataFrame]], list[str]] | None = None


def parse_sql_file(text: str) -> tuple[str, list[QueryPart]]:
    """Split a query file into its header comment and its named parts."""
    matches = list(PART_MARKER.finditer(text))
    header = text[: matches[0].start()].strip() if matches else text.strip()
    parts = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[m.end():end].strip()
        parts.append(QueryPart(m["key"], m["title"], body))
    return header, parts


# ------------------------------------------------------------------ guard
_FORBIDDEN = re.compile(
    r"\b(insert|update|delete|merge|drop|alter|create|truncate|grant|revoke|copy|vacuum|analyze|"
    r"call|do|execute|prepare|listen|notify|set|reset|lock|comment|security|refresh|cluster|reindex|"
    r"pg_sleep|pg_read_file|pg_read_binary_file|pg_ls_dir|lo_import|lo_export|dblink|pg_terminate_backend)\b",
    re.I)


def _strip_comments_and_literals(sql: str) -> str:
    sql = re.sub(r"--[^\n]*", " ", sql)
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.S)
    return re.sub(r"'(?:[^']|'')*'", "''", sql)


def validate_select(sql: str) -> str:
    """Accept exactly one read-only SELECT/WITH statement; raise ValueError otherwise.
    This is defence in depth: execution also runs inside a READ ONLY transaction
    with a statement timeout."""
    body = _strip_comments_and_literals(sql).strip().rstrip(";").strip()
    if not body:
        raise ValueError("The query is empty.")
    if ";" in body:
        raise ValueError("Only one statement can be run at a time.")
    if not re.match(r"^(select|with)\b", body, re.I):
        raise ValueError("Only SELECT queries (optionally starting with WITH) are allowed.")
    bad = _FORBIDDEN.search(body)
    if bad:
        raise ValueError(f"The keyword '{bad.group(0)}' is not allowed in this read-only view.")
    return sql.strip().rstrip(";")


def run_part(sql: str) -> pd.DataFrame:
    return read_sql(validate_select(sql))


# ------------------------------------------------------------------ interpretations
def _pct(v) -> str:
    return "–" if v is None or pd.isna(v) else f"{float(v):.2f}%"


def _i1(r):
    a, b, c, d = r.get("q1a"), r.get("q1b"), r.get("q1c"), r.get("q1d")
    out = []
    if a is not None and len(a):
        x = a.iloc[0]
        out.append(f"{x.delivered_orders:,} of {x.total_orders:,} orders were delivered: an overall delivery "
                   f"success rate of **{_pct(x.delivery_success_rate_pct)}**.")
    if b is not None and len(b):
        x = b.iloc[0]
        out.append(f"Across {x.days_with_orders} closure days ({x.first_day} to {x.last_day}) the daily average "
                   f"return ratio is **{_pct(x.daily_avg_return_ratio_pct)}**, versus a pooled return rate of "
                   f"{_pct(x.overall_return_rate_pct)}; the difference comes from low-volume days weighing as much "
                   "as busy ones in the daily average.")
    if c is not None and len(c):
        tot = c[c.route_type == "All orders"].iloc[0]
        rest = "; ".join(f"{r.route_type}: {r.sla_breached:,} of {r.orders:,}"
                         for r in c[c.route_type != "All orders"].itertuples())
        out.append(f"**{tot.sla_breached:,} orders breached their SLA** ({_pct(tot.sla_breach_rate_pct)} of all "
                   f"orders). {rest}.")
    if d is not None and len(d):
        dl = d[d.final_status == "Delivery"]
        if len(dl):
            out.append(f"Counting delivered orders only, {int(dl.iloc[0].sla_breached):,} breaches remain; the rest "
                       "are Return/Lost closures that took longer than the SLA.")
    return out


def _i2(r):
    a, b = r.get("q2a"), r.get("q2b")
    if a is None or not len(a):
        return []
    x = a.iloc[0]
    out = [f"In the 7 days ending {x.window_end_inclusive}, **{x.customers_gt1_delivered} distinct customers** "
           f"received more than one delivered order ({x.customers_gt1_any_outcome} if returned and lost orders "
           "also count)."]
    out.append(f"Sensitivity: with a calendar-day window (the last 7 dates inclusive) the count is "
               f"{x.calendar_window_gt1_delivered} delivered / {x.calendar_window_gt1_any_outcome} any outcome.")
    if b is not None and len(b):
        top = b.iloc[0]
        out.append(f"The most frequent recipient is customer {top.customer_id} ({top.customer_name}) with "
                   f"{top.delivered_orders_last_7_days} delivered orders in the window.")
    return out


def _i3(r):
    a, b, c = r.get("q3a"), r.get("q3b"), r.get("q3c")
    out = []
    if a is not None and len(a):
        x = a.iloc[0]
        out.append(f"**{x.customers_mismatch_delivered} distinct customers** received at least one delivered order "
                   f"in a city other than their registered city ({x.mismatched_delivered_orders} orders). Including "
                   f"returned and lost orders the count is {x.customers_mismatch_any_outcome}.")
    if b is not None and len(b):
        top = b.groupby("delivery_city").size().sort_values(ascending=False)
        out.append(f"The most common delivery city for these orders is {top.index[0]} ({top.iloc[0]} orders).")
    if c is not None:
        out.append("No malformed addresses were found." if c.empty else
                   f"{len(c)} malformed address(es) were excluded and are listed separately.")
    return out


def _i4(r):
    a = r.get("q4")
    if a is None or not len(a):
        return []
    cities = a.delivery_city.nunique()
    per_city = a.groupby("delivery_city").size()
    leader = a.sort_values("delivered_order_count", ascending=False).iloc[0]
    out = [f"{len(a)} rider rows across {cities} delivery cities. The highest single count is "
           f"{leader.delivery_man_name} (ID {leader.delivery_man_id}) with {leader.delivered_order_count} deliveries "
           f"in {leader.delivery_city}."]
    short = per_city[per_city < 3]
    if len(short):
        out.append(f"{', '.join(short.index)} have fewer than three assigned riders.")
    return out


def _i5(r):
    a = r.get("q5")
    if a is None:
        return []
    if a.empty:
        return ["No delivery man meets both conditions."]
    worst = a.iloc[0]
    return [f"**{len(a)} delivery men** have tenure above 30 days and a return ratio above 20%.",
            f"The highest return ratio is {worst.return_ratio:.2%} ({worst.delivery_man_name}, "
            f"{worst.working_area}: {worst.returned_orders} of {worst.total_orders} orders returned)."]


def _i6(r):
    a, b = r.get("q6a"), r.get("q6b")
    out = []
    if b is not None and len(b):
        x = b.iloc[0]
        out.append(f"**{x.city_change_orders} distinct orders** had a City Change ({x.city_change_log_rows} log rows). "
                   f"**{x.returned_orders} were ultimately returned**, {x.delivered_orders} delivered and "
                   f"{x.lost_orders} lost.")
    if a is not None and len(a):
        reasons = a.city_change_reason.value_counts()
        out.append(f"Most common reason: '{reasons.index[0]}' ({reasons.iloc[0]} orders). "
                   f"{int(a.sla_breached.sum())} of {len(a)} City Change orders breached the SLA "
                   f"(mean aging {a.aging_hours.astype(float).mean():.1f} h).")
    return out


QUESTIONS: list[Question] = [
    Question("Q1", "q1_delivery_sla.sql", "Delivery Success Rate and SLA Breach",
             "Find the overall delivery success rate, the daily average return ratio, and the number of orders "
             "that breached SLA (same city: 24 hours; outside city: 48 hours).",
             ["Delivery is the only successful final status; the denominator is all 700 closed orders.",
              "Orders are dated by `order_delivery_date` (their closure day). Daily return ratio = returns ÷ orders "
              "closed that day; the daily average is the simple mean across days with at least one order.",
              "Aging = `order_delivery_date − order_pickup_date`. Same city means `pickup_city = delivery_city` "
              "(final city).",
              "Breach = aging strictly greater than the SLA. The SLA is applied to Return and Lost orders too, "
              "treating their final timestamp as the closure time; Q1d shows the split by status."],
             interpret=_i1),
    Question("Q2", "q2_multiple_orders.sql", "Multiple Deliveries to the Same Customer",
             "Find the number of distinct customers who received more than one order in the last seven days.",
             ["Reference = the latest `order_delivery_date` in the data (the data is historical).",
              "Window = (reference − 7 days, reference]: lower bound exclusive, upper bound inclusive.",
              "\"Received\" = delivered (`order_status = 'Delivery'`); the any-outcome count is shown too.",
              "A calendar-day variant is reported as a sensitivity check."],
             interpret=_i2),
    Question("Q3", "q3_city_mismatch.sql", "Registered City vs. Delivery City Mismatch",
             "Find the number of distinct customers who received at least one order in a delivery city different "
             "from their registered address city.",
             ["Registered city = third comma-separated part of `address` (`area, zone, city`), trimmed.",
              "Malformed addresses are excluded from the comparison and listed separately.",
              "\"Received\" = delivered; the any-outcome count is shown too."],
             interpret=_i3),
    Question("Q4", "q4_top_delivery_men.sql", "Top 3 Delivery Men per Delivery City",
             "Find the top three delivery men in each delivery city based on delivered order count.",
             ["Delivered order count = orders with `order_status = 'Delivery'` in that `delivery_city`.",
              "Ties go to higher delivery success, then fewer SLA breaches, then lower rider ID."],
             interpret=_i4),
    Question("Q5", "q5_rider_tenure_return.sql", "Delivery Men with Tenure > 30 Days and Return Ratio > 20%",
             "Identify delivery men whose tenure is greater than 30 days and whose return ratio is greater than 20%.",
             ["Tenure = max `order_delivery_date` (as a date) − `joining_date`, in whole days.",
              "Return ratio denominator = all orders assigned to the rider (Delivery + Return + Lost).",
              "Both thresholds are strict (> 30 days, > 20%).",
              "Data note: 22 orders were picked up before their rider's `joining_date`; the data is used unchanged."],
             interpret=_i5),
    Question("Q6", "q6_city_change.sql", "City Change Cases from Order Logs",
             "Identify orders where a City Change occurred, with reason, final status, aging and SLA breach, and "
             "count how many City Change orders were ultimately returned.",
             ["City Change = log description containing \"City Change\"; a Hold status alone is not used.",
              "Reason = text after \"Reason:\" in the description.",
              "One row per order (`DISTINCT ON`), so several City Change logs cannot inflate counts.",
              "Final status from `orders`; aging and SLA as in Q1, using the final delivery city."],
             interpret=_i6),
]


def load_questions() -> list[Question]:
    for q in QUESTIONS:
        q.header, q.parts = parse_sql_file((SQL_DIR / q.file).read_text(encoding="utf-8"))
    return QUESTIONS


def run_question(q: Question) -> dict[str, pd.DataFrame]:
    return {p.key: run_part(p.sql) for p in q.parts}
