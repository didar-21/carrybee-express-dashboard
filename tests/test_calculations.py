"""Unit tests for utils/calculations.py on small hand-built data with known answers."""
import math

import pandas as pd
import pytest

from utils import calculations as calc

T0 = pd.Timestamp("2026-04-01 08:00:00")


def order(oid, status, pickup_city="Dhaka", delivery_city="Dhaka", hours=10.0, customer=1, rider=10,
          pickup=T0):
    return dict(order_id=oid, order_status=status, customer_id=customer, delivery_man_id=rider,
                pickup_city=pickup_city, delivery_city=delivery_city, order_pickup_date=pickup,
                order_delivery_date=pickup + pd.Timedelta(hours=hours))


def facts(rows):
    return calc.add_order_metrics(pd.DataFrame(rows))


# ------------------------------------------------------------------ rates
def test_delivery_success_rate_and_return_rate():
    f = facts([order(1, "Delivery"), order(2, "Delivery"), order(3, "Return"), order(4, "Lost")])
    k = calc.kpis(f)
    assert k["total_orders"] == 4
    assert k["success_rate"] == pytest.approx(0.5)
    assert k["return_rate"] == pytest.approx(0.25)
    assert k["lost_rate"] == pytest.approx(0.25)


def test_kpis_count_distinct_orders_only():
    f = facts([order(1, "Delivery"), order(2, "Return")])
    doubled = pd.concat([f, f])          # e.g. a careless join with logs
    assert calc.kpis(doubled)["total_orders"] == 2


def test_zero_denominator_returns_nan_not_error():
    assert math.isnan(calc.safe_div(5, 0))
    assert math.isnan(calc.safe_div(0, None))
    empty = facts([order(1, "Delivery")]).iloc[0:0]
    k = calc.kpis(empty)
    assert k["total_orders"] == 0 and math.isnan(k["success_rate"]) and math.isnan(k["daily_avg_return_ratio"])


# ------------------------------------------------------------------ SLA
def test_same_city_sla_is_24h_and_outside_city_is_48h():
    assert calc.sla_hours("Dhaka", "Dhaka") == 24
    assert calc.sla_hours("Dhaka", "Sylhet") == 48


@pytest.mark.parametrize("hours,city_to,breached", [
    (23.99, "Dhaka", False), (24.0, "Dhaka", False), (24.0 + 1 / 3600, "Dhaka", True),
    (47.5, "Sylhet", False), (48.0, "Sylhet", False), (48.01, "Sylhet", True), (30.0, "Dhaka", True),
    (30.0, "Sylhet", False),
])
def test_sla_breach_is_strictly_greater(hours, city_to, breached):
    f = facts([order(1, "Delivery", "Dhaka", city_to, hours=hours)])
    assert bool(f.iloc[0]["sla_breached"]) is breached


def test_sla_applies_to_return_and_lost_closures():
    f = facts([order(1, "Return", hours=30), order(2, "Lost", hours=30), order(3, "Delivery", hours=5)])
    assert calc.kpis(f)["sla_breaches"] == 2


def test_aging_hours():
    assert calc.aging_hours(T0, T0 + pd.Timedelta(minutes=90)) == pytest.approx(1.5)


# ------------------------------------------------------------------ daily return ratio
def test_daily_average_return_ratio_is_mean_of_daily_ratios():
    # Day 1: 1 of 4 returned (25%), day 2: 1 of 1 returned (100%). Mean = 62.5%, pooled = 40%.
    rows = [order(i, "Delivery") for i in (1, 2, 3)] + [order(4, "Return")]
    rows.append(order(5, "Return", pickup=T0 + pd.Timedelta(days=1)))
    f = facts(rows)
    assert calc.daily_avg_return_ratio(f) == pytest.approx(0.625)
    assert calc.kpis(f)["return_rate"] == pytest.approx(0.4)


def test_daily_summary_uses_closure_date():
    f = facts([order(1, "Delivery", pickup=pd.Timestamp("2026-04-01 22:00"), hours=5)])
    d = calc.daily_summary(f)
    assert d.iloc[0]["closure_date"] == pd.Timestamp("2026-04-02")


# ------------------------------------------------------------------ customers
@pytest.mark.parametrize("address,city", [
    ("asdaa, aaa, Sylhet", "Sylhet"), ("a,b,  Dhaka  ", "Dhaka"), ("only, two", None), ("a, b, ", None),
    ("a, b, c, d", None), (None, None),
])
def test_extract_city(address, city):
    assert calc.extract_city(address) == city


def test_multiple_orders_window_bounds():
    ref = pd.Timestamp("2026-04-21 05:00:00")
    start = ref - pd.Timedelta(days=7)
    rows = [
        order(1, "Delivery", customer=1, pickup=start - pd.Timedelta(hours=1), hours=1),   # exactly at start: excluded
        order(2, "Delivery", customer=1, pickup=ref - pd.Timedelta(hours=2), hours=1),
        order(3, "Delivery", customer=2, pickup=start, hours=1),                            # just inside
        order(4, "Delivery", customer=2, pickup=ref - pd.Timedelta(hours=1), hours=1),     # exactly at ref: included
        order(5, "Delivery", customer=3, pickup=ref - pd.Timedelta(hours=5), hours=1),
        order(6, "Return", customer=3, pickup=ref - pd.Timedelta(hours=4), hours=1),
    ]
    f = facts(rows)
    got = calc.customers_with_multiple_orders(f, ref, 7)
    assert got["customer_id"].tolist() == [2]
    got_any = calc.customers_with_multiple_orders(f, ref, 7, delivered_only=False)
    assert sorted(got_any["customer_id"].tolist()) == [2, 3]


def test_city_mismatch_distinct_customers():
    customers = pd.DataFrame({"id": [1, 2, 3], "name": ["a", "b", "c"],
                              "address": ["x, y, Dhaka", "x, y, Sylhet", "broken"]})
    f = facts([order(1, "Delivery", delivery_city="Sylhet", customer=1),
               order(2, "Delivery", delivery_city="Feni", customer=1),
               order(3, "Delivery", delivery_city="Sylhet", customer=2),
               order(4, "Delivery", delivery_city="Dhaka", customer=3),
               order(5, "Return", delivery_city="Feni", customer=2)])
    m = calc.city_mismatch(f, customers)
    assert m["customer_id"].nunique() == 1 and len(m) == 2
    assert calc.city_mismatch(f, customers, delivered_only=False)["customer_id"].nunique() == 2


# ------------------------------------------------------------------ riders
def test_top_three_resolves_ties_by_success_breaches_and_id():
    riders = pd.DataFrame({"id": [1, 2, 3, 4, 5], "name": list("abcde")})
    rows = [
        order(1, "Delivery", rider=1),
        order(2, "Return", rider=1),
        order(3, "Delivery", rider=2, hours=30),
        order(4, "Delivery", rider=3),
        order(5, "Delivery", rider=4),
        order(6, "Lost", rider=5),
    ]
    top = calc.top_n_per_city(facts(rows), riders, 3)
    assert top["delivery_man_id"].tolist() == [3, 4, 2]
    assert top["rank"].tolist() == [1, 2, 3]
    assert top["delivered_order_count"].tolist() == [1, 1, 1]


def test_top_three_counts_delivered_only():
    riders = pd.DataFrame({"id": [1, 2], "name": ["a", "b"]})
    f = facts([order(1, "Return", rider=1), order(2, "Return", rider=1), order(3, "Delivery", rider=2)])
    top = calc.top_n_per_city(f, riders)
    assert top["delivery_man_id"].tolist() == [2, 1]
    assert top["delivered_order_count"].tolist() == [1, 0]


def test_tenure_days_uses_calendar_dates():
    assert calc.tenure_days(pd.Timestamp("2026-03-21 09:00"), pd.Timestamp("2026-04-21 05:16")) == 31
    assert calc.tenure_days(pd.Timestamp("2026-04-21 09:00"), pd.Timestamp("2026-04-21 05:16")) == 0


def test_rider_performance_return_ratio_and_q5_flag():
    riders = pd.DataFrame({"id": [1, 2, 3], "name": list("abc"), "working_area": ["Dhaka"] * 3,
                           "joining_date": pd.to_datetime(["2026-01-01", "2026-04-15", "2026-01-01"])})
    rows = [order(1, "Return", rider=1), order(2, "Delivery", rider=1), order(3, "Lost", rider=1),
            order(4, "Return", rider=2), order(5, "Delivery", rider=2)]
    p = calc.rider_performance(facts(rows), riders, pd.Timestamp("2026-04-21")).set_index("delivery_man_id")
    assert p.loc[1, "return_ratio"] == pytest.approx(1 / 3)          # denominator = all assigned orders
    assert bool(p.loc[1, "q5_flag"]) is True
    assert bool(p.loc[2, "q5_flag"]) is False                          # 50% returns but tenure 6 days
    assert p.loc[3, "orders"] == 0 and math.isnan(p.loc[3, "return_ratio"]) and not p.loc[3, "q5_flag"]


# ------------------------------------------------------------------ City Change
DESC = "On hold - City Change processed. Delivery City: Mymensingh -> Dhaka. Reason: Customer Requested Address Change"


def test_city_change_detection_is_by_description_not_hold_status():
    assert calc.is_city_change(DESC)
    assert not calc.is_city_change("On hold - Customer Unreachable")
    assert not calc.is_city_change(None)


def test_parse_city_change():
    assert calc.parse_city_change(DESC) == {"from_city": "Mymensingh", "to_city": "Dhaka",
                                            "reason": "Customer Requested Address Change"}
    assert calc.parse_city_change("garbage")["reason"] is None


def test_distinct_city_change_orders_with_duplicate_logs():
    logs = pd.DataFrame({
        "id": [1, 2, 3, 4], "order_id": [100, 100, 200, 300],
        "description": [DESC, DESC.replace("Dhaka", "Feni"), DESC, "On hold - Customer Unreachable"],
        "log_creation_time": [T0, T0 + pd.Timedelta(hours=1), T0, T0]})
    cc = calc.city_change_orders(logs)
    assert cc["order_id"].tolist() == [100, 200]
    assert cc.set_index("order_id").loc[100, "to_city"] == "Dhaka"     # first change kept
