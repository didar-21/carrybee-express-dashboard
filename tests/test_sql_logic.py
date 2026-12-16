"""SQL tests. Need a PostgreSQL DATABASE_URL (skipped otherwise).

1. Edge cases: a throw-away schema is filled with hand-built rows whose answers are known,
   and the real query files in sql/ are run against it.
2. Parity: on the imported data, every assessment answer must equal an independent pandas
   computation made straight from the Excel files, and vw_order_facts must equal
   utils.calculations.add_order_metrics.
"""
import os
import uuid

import pandas as pd
import psycopg
import pytest

from config.settings import DB_DIR, SOURCE_FILES, database_url
from services.sql_service import load_questions
from utils import calculations as calc

URL = database_url()
pytestmark = pytest.mark.skipif(not URL, reason="DATABASE_URL not configured")
PG_URL = (URL or "").replace("postgresql+psycopg://", "postgresql://", 1)
QUESTIONS = {q.qid: q for q in load_questions()}


def run(conn, sql) -> pd.DataFrame:
    with conn.cursor() as cur:
        cur.execute(sql)
        return pd.DataFrame(cur.fetchall(), columns=[d.name for d in cur.description])


def part(qid, key):
    return next(p.sql for p in QUESTIONS[qid].parts if p.key == key)


# ------------------------------------------------------------------ fixture schema
REF = pd.Timestamp("2026-04-21 05:00:00")
H = pd.Timedelta(hours=1)
CC = "On hold - City Change processed. Delivery City: {a} -> {b}. Reason: {r}"


def fixture_rows():
    customers = [(1, "c1", "a1, z1, Dhaka"), (2, "c2", "a2, z2, Sylhet"), (3, "c3", "malformed")]
    riders = [(10, "r10", "Dhaka", "2026-01-01 09:00"), (11, "r11", "Dhaka", "2026-04-15 09:00"),
              (12, "r12", "Sylhet", "2026-01-01 09:00")]
    # (order_id, status, customer, rider, pickup_city, delivery_city, pickup, hours)
    o = [
        (101, "Delivery", 1, 10, "Dhaka", "Dhaka", REF - 24 * H, 24),             # exactly 24 h -> no breach; at REF (in window)
        (102, "Delivery", 1, 10, "Dhaka", "Dhaka", REF - 30 * H, 24 + 1 / 3600),  # 24 h + 1 s -> breach
        (103, "Return", 2, 11, "Dhaka", "Sylhet", REF - 77 * H, 50),              # outside city, 50 h -> breach
        (104, "Delivery", 2, 12, "Dhaka", "Sylhet", REF - 7 * 24 * H - 10 * H, 10),  # closes exactly at window start
        (105, "Delivery", 2, 12, "Sylhet", "Sylhet", REF - 5 * 24 * H, 10),
        (106, "Lost", 3, 10, "Dhaka", "Dhaka", REF - 11 * 24 * H, 30),            # same city 30 h -> breach
        (107, "Delivery", 1, 12, "Sylhet", "Sylhet", REF - 9 * 24 * H, 10),       # customer 1 (Dhaka) received in Sylhet
        (108, "Return", 1, 10, "Dhaka", "Dhaka", REF - 16 * 24 * H, 5),
    ]
    orders = [(i, s, c, r, pc, dc, p, p + pd.Timedelta(hours=h)) for i, s, c, r, pc, dc, p, h in o]
    logs, lid = [], 1
    for i, s, c, r, pc, dc, p, d in orders:
        events = [("Picked", "Order has been picked", pc, p)]
        if i == 103:   # two City Change logs on one order
            events += [("Hold", CC.format(a="Dhaka", b="Feni", r="border area"), pc, p + H),
                       ("Hold", CC.format(a="Feni", b="Sylhet", r="Customer Provided wrong address"), pc, p + 2 * H)]
        if i == 105:
            events += [("Hold", "On hold - Customer Unreachable", dc, p + H),
                       ("Hold", CC.format(a="Dhaka", b="Sylhet", r="unknown"), pc, p + 2 * H)]
        events.append((s, "final", dc, d))
        for st, desc, city, t in events:
            logs.append((lid, i, st, desc, city, t, t + pd.Timedelta(minutes=5)))
            lid += 1
    return customers, riders, orders, logs


@pytest.fixture(scope="module")
def fx():
    schema = f"test_cb_{uuid.uuid4().hex[:8]}"
    conn = psycopg.connect(PG_URL, autocommit=True)
    conn.execute(f"CREATE SCHEMA {schema}")
    conn.execute(f"SET search_path TO {schema}")
    conn.execute((DB_DIR / "schema.sql").read_text(encoding="utf-8"))
    c, r, o, lg = fixture_rows()
    with conn.cursor() as cur:
        cur.executemany("INSERT INTO customers VALUES (%s,%s,%s)", c)
        cur.executemany("INSERT INTO delivery_men VALUES (%s,%s,%s,%s)", r)
        cur.executemany("INSERT INTO orders VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                        [tuple(x.to_pydatetime() if isinstance(x, pd.Timestamp) else x for x in row) for row in o])
        cur.executemany("INSERT INTO order_logs VALUES (%s,%s,%s,%s,%s,%s,%s)",
                        [tuple(x.to_pydatetime() if isinstance(x, pd.Timestamp) else x for x in row) for row in lg])
    yield conn
    conn.execute(f"DROP SCHEMA {schema} CASCADE")
    conn.close()


def test_q1_success_rate_and_sla_boundaries(fx):
    a = run(fx, part("Q1", "q1a")).iloc[0]
    assert (a.total_orders, a.delivered_orders) == (8, 5)
    assert float(a.delivery_success_rate_pct) == 62.5
    c = run(fx, part("Q1", "q1c")).set_index("route_type")
    assert c.loc["All orders", "sla_breached"] == 3          # 102, 103, 106 (101 at exactly 24 h is compliant)
    assert c.loc["Outside City (48h)", "sla_breached"] == 1


def test_q1_daily_average_matches_python_rule(fx):
    orders = run(fx, "SELECT * FROM orders")
    expected = calc.daily_avg_return_ratio(calc.add_order_metrics(orders)) * 100
    got = float(run(fx, part("Q1", "q1b")).iloc[0].daily_avg_return_ratio_pct)
    assert got == pytest.approx(expected, abs=0.005)


def test_q2_window_is_exclusive_start_inclusive_end(fx):
    a = run(fx, part("Q2", "q2a")).iloc[0]
    assert a.customers_gt1_delivered == 1          # customer 1: 101 (at REF, included) + 102; 104 at start excluded
    assert a.customers_gt1_any_outcome == 2        # customer 2: 103 (Return) + 105
    assert run(fx, part("Q2", "q2b"))["customer_id"].tolist() == [1]


def test_q3_mismatch_and_malformed_addresses(fx):
    a = run(fx, part("Q3", "q3a")).iloc[0]
    assert (a.customers_mismatch_delivered, a.mismatched_delivered_orders) == (1, 1)
    assert run(fx, part("Q3", "q3b"))["order_id"].tolist() == [107]
    assert run(fx, part("Q3", "q3c"))["customer_id"].tolist() == [3]


def test_q4_ranks_delivered_orders_per_city(fx):
    q4 = run(fx, part("Q4", "q4"))
    assert q4[["delivery_city", "delivery_man_id", "delivered_order_count", "rank"]].values.tolist() == [
        ["Dhaka", 10, 2, 1], ["Sylhet", 12, 3, 1], ["Sylhet", 11, 0, 2]]


def test_q5_tenure_and_return_ratio(fx):
    q5 = run(fx, part("Q5", "q5"))
    assert q5["delivery_man_id"].tolist() == [10]            # r11 returns 100% but has 6 days' tenure
    row = q5.iloc[0]
    assert (row.total_orders, row.returned_orders, row.tenure_days) == (4, 1, 110)
    assert float(row.return_ratio) == 0.25


def test_q6_distinct_orders_reason_and_returned_count(fx):
    a = run(fx, part("Q6", "q6a")).set_index("order_id")
    assert a.index.tolist() == [103, 105]                    # two logs on 103 -> one row
    assert a.loc[103, "city_change_reason"] == "border area"  # first City Change log
    assert a.loc[105, "city_change_reason"] == "unknown"
    assert bool(a.loc[103, "sla_breached"]) is True
    b = run(fx, part("Q6", "q6b")).iloc[0]
    assert (b.city_change_orders, b.returned_orders, b.city_change_log_rows) == (2, 1, 3)


def test_views_one_row_per_order(fx):
    v = run(fx, "SELECT order_id, has_city_change, original_delivery_city FROM vw_order_facts ORDER BY order_id")
    assert len(v) == 8 and v["has_city_change"].sum() == 2


# ------------------------------------------------------------------ parity with real data
@pytest.fixture(scope="module")
def real():
    conn = psycopg.connect(PG_URL, autocommit=True)
    if run(conn, "SELECT to_regclass('public.orders') IS NOT NULL AS ok").iloc[0].ok is False:
        pytest.skip("data not imported")
    conn.execute("SET search_path TO public")
    xl = {n: pd.read_excel(p) for n, p in SOURCE_FILES.items()}
    yield conn, xl
    conn.close()


def test_parity_q1(real):
    conn, xl = real
    f = calc.add_order_metrics(xl["orders"])
    k = calc.kpis(f)
    assert float(run(conn, part("Q1", "q1a")).iloc[0].delivery_success_rate_pct) == round(k["success_rate"] * 100, 2)
    assert float(run(conn, part("Q1", "q1b")).iloc[0].daily_avg_return_ratio_pct) == round(k["daily_avg_return_ratio"] * 100, 2)
    c = run(conn, part("Q1", "q1c")).set_index("route_type")
    assert c.loc["All orders", "sla_breached"] == k["sla_breaches"]


def test_parity_q2_q3(real):
    conn, xl = real
    f = calc.add_order_metrics(xl["orders"])
    ref = f["order_delivery_date"].max()
    exp = calc.customers_with_multiple_orders(f, ref, 7)
    got = run(conn, part("Q2", "q2b"))
    assert got["customer_id"].tolist() == exp["customer_id"].tolist()
    assert got["delivered_orders_last_7_days"].tolist() == exp["order_count"].tolist()
    m = calc.city_mismatch(f, xl["customers"])
    assert run(conn, part("Q3", "q3a")).iloc[0].customers_mismatch_delivered == m["customer_id"].nunique()
    assert run(conn, part("Q3", "q3b"))["order_id"].tolist() == m["order_id"].tolist()


def test_parity_q4_q5(real):
    conn, xl = real
    f = calc.add_order_metrics(xl["orders"])
    exp = calc.top_n_per_city(f, xl["delivery_men"])
    got = run(conn, part("Q4", "q4"))
    assert got.groupby("delivery_city").size().tolist() == [3] * 12
    assert got[["delivery_city", "delivery_man_id", "delivered_order_count", "rank"]].values.tolist() == \
        exp[["delivery_city", "delivery_man_id", "delivered_order_count", "rank"]].values.tolist()
    rp = calc.rider_performance(f, xl["delivery_men"], f["order_delivery_date"].max())
    assert sorted(run(conn, part("Q5", "q5"))["delivery_man_id"]) == sorted(rp[rp["q5_flag"]]["delivery_man_id"])


def test_parity_q6(real):
    conn, xl = real
    cc = calc.city_change_orders(xl["order_logs"]).merge(xl["orders"], on="order_id")
    b = run(conn, part("Q6", "q6b")).iloc[0]
    assert b.city_change_orders == cc["order_id"].nunique()
    assert b.returned_orders == int((cc["order_status"] == "Return").sum())
    a = run(conn, part("Q6", "q6a")).set_index("order_id").sort_index()
    assert a["city_change_reason"].tolist() == cc.sort_values("order_id")["city_change_reason"].tolist()


def test_view_matches_python_metrics(real):
    conn, xl = real
    v = run(conn, "SELECT order_id, aging_hours, sla_hours, sla_breached, route_type FROM vw_order_facts "
                  "ORDER BY order_id").set_index("order_id")
    p = calc.add_order_metrics(xl["orders"]).set_index("order_id").sort_index()
    assert (v["sla_breached"].astype(bool) == p["sla_breached"]).all()
    assert (v["sla_hours"].astype(int) == p["sla_hours"]).all()
    assert (v["route_type"] == p["route_type"]).all()
    assert ((v["aging_hours"].astype(float) - p["aging_hours"]).abs() < 1e-3).all()
