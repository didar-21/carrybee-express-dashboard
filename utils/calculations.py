"""Business rules and KPI calculations: the single Python source of truth.

The same rules are implemented in SQL (database/schema.sql view `vw_order_facts`
and sql/q*.sql). tests/test_sql_logic.py checks that both give identical results.

Rules (see docs/ASSUMPTIONS.md for the reasoning):
* Successful order      = order_status == 'Delivery'. Return and Lost are not successes.
* Aging hours           = order_delivery_date - order_pickup_date, in hours. The SLA clock
                          starts when the carrier takes custody (pickup) and stops when the
                          order reaches its final outcome (delivery, return or loss).
* SLA                   = 24 h when pickup_city == delivery_city, else 48 h. delivery_city is
                          the final city (after any City Change).
* SLA breach            = aging strictly greater than the SLA. Applied to every order, because
                          every order is closed (Return/Lost closures that took too long breach too).
* Reporting date        = order_delivery_date (the day the outcome happened).
* Daily return ratio    = returns closed that day / all orders closed that day;
                          the daily average is the mean over days that have at least one order.
"""
from __future__ import annotations

import re
from datetime import timedelta

import numpy as np
import pandas as pd

SAME_CITY_SLA_HOURS = 24
OUTSIDE_CITY_SLA_HOURS = 48
STATUS_DELIVERED, STATUS_RETURNED, STATUS_LOST = "Delivery", "Return", "Lost"
ORDER_STATUSES = [STATUS_DELIVERED, STATUS_RETURNED, STATUS_LOST]

CITY_CHANGE_PATTERN = re.compile(
    r"City Change processed\.\s*Delivery City:\s*(?P<from_city>.+?)\s*->\s*(?P<to_city>.+?)\.\s*"
    r"Reason:\s*(?P<reason>.+?)\s*$",
    re.IGNORECASE,
)


# ---------------------------------------------------------------- primitives
def safe_div(numerator: float, denominator: float) -> float:
    """Ratio that returns NaN (shown as "–") instead of raising on a zero denominator."""
    if denominator is None or denominator == 0 or pd.isna(denominator):
        return float("nan")
    return float(numerator) / float(denominator)


def sla_hours(pickup_city: str, delivery_city: str) -> int:
    return SAME_CITY_SLA_HOURS if pickup_city == delivery_city else OUTSIDE_CITY_SLA_HOURS


def aging_hours(pickup: pd.Timestamp, delivered: pd.Timestamp) -> float:
    return (pd.Timestamp(delivered) - pd.Timestamp(pickup)).total_seconds() / 3600.0


def is_sla_breached(aging: float, sla: float) -> bool:
    """Strictly greater: an order closed at exactly the SLA is compliant."""
    return bool(aging > sla)


def extract_city(address: str) -> str | None:
    """City from an 'area, zone, city' address. None when the address is malformed."""
    if address is None or (isinstance(address, float) and np.isnan(address)):
        return None
    parts = [p.strip() for p in str(address).split(",")]
    if len(parts) != 3 or not parts[2]:
        return None
    return parts[2]


def is_city_change(description: str) -> bool:
    """City Change events are identified by their description, not by the Hold status:
    'On hold - Customer Unreachable' is also a Hold but is not a City Change."""
    return bool(description) and "city change" in str(description).lower()


def parse_city_change(description: str) -> dict:
    """Return {'from_city', 'to_city', 'reason'} parsed from a City Change log description."""
    m = CITY_CHANGE_PATTERN.search(str(description or ""))
    if not m:
        return {"from_city": None, "to_city": None, "reason": None}
    return {k: v.strip() for k, v in m.groupdict().items()}


# ---------------------------------------------------------------- order facts
def add_order_metrics(orders: pd.DataFrame) -> pd.DataFrame:
    """Add derived order-level columns. Works on the raw orders table or the SQL view."""
    df = orders.copy()
    df["order_pickup_date"] = pd.to_datetime(df["order_pickup_date"])
    df["order_delivery_date"] = pd.to_datetime(df["order_delivery_date"])
    same = df["pickup_city"] == df["delivery_city"]
    df["route_type"] = np.where(same, "Same City", "Outside City")
    df["sla_hours"] = np.where(same, SAME_CITY_SLA_HOURS, OUTSIDE_CITY_SLA_HOURS)
    df["aging_hours"] = (df["order_delivery_date"] - df["order_pickup_date"]).dt.total_seconds() / 3600.0
    df["sla_breached"] = df["aging_hours"] > df["sla_hours"]
    df["closure_date"] = df["order_delivery_date"].dt.normalize()
    return df


def city_change_orders(logs: pd.DataFrame) -> pd.DataFrame:
    """One row per order that has a City Change log (first such log if there are several)."""
    cc = logs[logs["description"].map(is_city_change)].copy()
    cc = cc.sort_values(["order_id", "log_creation_time", "id"]).drop_duplicates("order_id")
    parsed = cc["description"].map(parse_city_change).apply(pd.Series)
    cc = pd.concat([cc.reset_index(drop=True), parsed.reset_index(drop=True)], axis=1)
    return cc.rename(columns={"reason": "city_change_reason", "log_creation_time": "city_change_time"})[
        ["order_id", "city_change_reason", "from_city", "to_city", "city_change_time"]
    ]


# ---------------------------------------------------------------- KPIs
def kpis(facts: pd.DataFrame) -> dict:
    """Headline KPIs for any (filtered) set of order facts. Counts distinct orders."""
    f = facts.drop_duplicates("order_id")
    total = len(f)
    delivered = int((f["order_status"] == STATUS_DELIVERED).sum())
    returned = int((f["order_status"] == STATUS_RETURNED).sum())
    lost = int((f["order_status"] == STATUS_LOST).sum())
    breaches = int(f["sla_breached"].sum()) if total else 0
    return {
        "total_orders": total,
        "delivered": delivered,
        "returned": returned,
        "lost": lost,
        "success_rate": safe_div(delivered, total),
        "return_rate": safe_div(returned, total),
        "lost_rate": safe_div(lost, total),
        "sla_breaches": breaches,
        "sla_breach_rate": safe_div(breaches, total),
        "avg_aging_hours": float(f["aging_hours"].mean()) if total else float("nan"),
        "daily_avg_return_ratio": daily_avg_return_ratio(f),
    }


def daily_summary(facts: pd.DataFrame) -> pd.DataFrame:
    """One row per closure day that has orders."""
    if facts.empty:
        return pd.DataFrame(columns=["closure_date", "orders", "delivered", "returned", "lost",
                                     "sla_breaches", "return_ratio", "success_rate"])
    g = facts.groupby("closure_date")
    d = pd.DataFrame({
        "orders": g.size(),
        "delivered": g["order_status"].apply(lambda s: (s == STATUS_DELIVERED).sum()),
        "returned": g["order_status"].apply(lambda s: (s == STATUS_RETURNED).sum()),
        "lost": g["order_status"].apply(lambda s: (s == STATUS_LOST).sum()),
        "sla_breaches": g["sla_breached"].sum(),
    }).reset_index()
    d["return_ratio"] = d["returned"] / d["orders"]
    d["success_rate"] = d["delivered"] / d["orders"]
    return d.sort_values("closure_date")


def daily_avg_return_ratio(facts: pd.DataFrame) -> float:
    d = daily_summary(facts)
    return float(d["return_ratio"].mean()) if len(d) else float("nan")


def group_performance(facts: pd.DataFrame, by: str | list[str]) -> pd.DataFrame:
    """Orders, outcomes, rates and SLA per group (city, rider, ...)."""
    by = [by] if isinstance(by, str) else by
    if facts.empty:
        return pd.DataFrame(columns=by + ["orders", "delivered", "returned", "lost", "sla_breaches",
                                          "avg_aging_hours", "success_rate", "return_rate", "sla_breach_rate"])
    g = facts.groupby(by)
    out = pd.DataFrame({
        "orders": g.size(),
        "delivered": g["order_status"].apply(lambda s: int((s == STATUS_DELIVERED).sum())),
        "returned": g["order_status"].apply(lambda s: int((s == STATUS_RETURNED).sum())),
        "lost": g["order_status"].apply(lambda s: int((s == STATUS_LOST).sum())),
        "sla_breaches": g["sla_breached"].sum().astype(int),
        "avg_aging_hours": g["aging_hours"].mean(),
    }).reset_index()
    out["success_rate"] = out["delivered"] / out["orders"]
    out["return_rate"] = out["returned"] / out["orders"]
    out["sla_breach_rate"] = out["sla_breaches"] / out["orders"]
    return out


# ---------------------------------------------------------------- delivery men
def tenure_days(joining_date: pd.Timestamp, reference_date: pd.Timestamp) -> int:
    """Whole calendar days from joining date to the reference date (dates, not times)."""
    return int((pd.Timestamp(reference_date).normalize() - pd.Timestamp(joining_date).normalize()).days)


def rider_performance(facts: pd.DataFrame, riders: pd.DataFrame, reference_date) -> pd.DataFrame:
    """Per delivery man. Riders with no orders keep zero counts and NaN ratios."""
    perf = group_performance(facts, "delivery_man_id")
    r = riders.rename(columns={"id": "delivery_man_id", "name": "delivery_man_name"})
    out = r.merge(perf, on="delivery_man_id", how="left")
    for c in ["orders", "delivered", "returned", "lost", "sla_breaches"]:
        out[c] = out[c].fillna(0).astype(int)
    out["tenure_days"] = out["joining_date"].map(lambda d: tenure_days(d, reference_date))
    out["return_ratio"] = [safe_div(a, b) for a, b in zip(out["returned"], out["orders"])]
    out["success_rate"] = [safe_div(a, b) for a, b in zip(out["delivered"], out["orders"])]
    out["q5_flag"] = (out["tenure_days"] > 30) & (out["return_ratio"] > 0.20)
    return out


def top_n_per_city(facts: pd.DataFrame, riders: pd.DataFrame, n: int = 3) -> pd.DataFrame:
    """Rank up to n assigned riders per delivery city, with deterministic tie-breaks."""
    c = group_performance(facts, ["delivery_city", "delivery_man_id"]).rename(
        columns={"delivered": "delivered_order_count"})
    c = c.sort_values(
        ["delivery_city", "delivered_order_count", "success_rate", "sla_breaches", "delivery_man_id"],
        ascending=[True, False, False, True, True])
    c["rank"] = c.groupby("delivery_city").cumcount() + 1
    c = c[c["rank"] <= n].merge(
        riders.rename(columns={"id": "delivery_man_id", "name": "delivery_man_name"})[["delivery_man_id", "delivery_man_name"]],
        on="delivery_man_id")
    return c.sort_values(["delivery_city", "rank", "delivery_man_id"]).reset_index(drop=True)[
        ["delivery_city", "delivery_man_id", "delivery_man_name", "delivered_order_count", "rank"]]


# ---------------------------------------------------------------- customers
def last_n_days_window(reference: pd.Timestamp, days: int = 7) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Rolling window ending at the reference timestamp: (reference - days, reference].
    Lower bound exclusive, upper bound inclusive. With reference = the latest
    order_delivery_date this covers exactly days x 24 hours of history."""
    ref = pd.Timestamp(reference)
    return ref - timedelta(days=days), ref


def customers_with_multiple_orders(facts: pd.DataFrame, reference, days: int = 7,
                                   delivered_only: bool = True) -> pd.DataFrame:
    start, end = last_n_days_window(reference, days)
    f = facts[(facts["order_delivery_date"] > start) & (facts["order_delivery_date"] <= end)]
    if delivered_only:
        f = f[f["order_status"] == STATUS_DELIVERED]
    c = f.groupby("customer_id").size().rename("order_count").reset_index()
    return c[c["order_count"] > 1].sort_values(["order_count", "customer_id"], ascending=[False, True])


def city_mismatch(facts: pd.DataFrame, customers: pd.DataFrame, delivered_only: bool = True) -> pd.DataFrame:
    cust = customers.rename(columns={"id": "customer_id", "name": "customer_name"}).copy()
    cust["registered_city"] = cust["address"].map(extract_city)
    f = facts if not delivered_only else facts[facts["order_status"] == STATUS_DELIVERED]
    m = f.merge(cust[["customer_id", "customer_name", "registered_city"]], on="customer_id")
    m = m[m["registered_city"].notna() & (m["delivery_city"] != m["registered_city"])]
    return m[["customer_id", "customer_name", "registered_city", "delivery_city", "order_id"]] \
        .sort_values(["customer_id", "order_id"]).reset_index(drop=True)
