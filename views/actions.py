"""Page - Action list: what the data says to look at first, with the numbers behind each item.

Every item is computed from the filtered orders (date and city filters). The Q5 rider rule is
evaluated on the full dataset, as in sql/q5, so filters never change who is on that list.
"Excess" figures compare a group with the network average for the same orders; they are a way
to rank where to look, not a forecast."""
import pandas as pd
import streamlit as st

from components.data_tables import data_table
from components.filters import describe, filter_bar
from components.header import card, empty_state, findings, note, page_header
from components.kpi_cards import hero_row, stat_strip
from components.page_data import require
from components.progress import kpi_meter
from services.rider_service import q5_flags, reference_date, rider_table
from utils.calculations import group_performance, kpis
from utils.formatting import fmt_int, fmt_pct, pretty_reason
from utils.theme import tokens

MIN_CITY, MIN_ROUTE, MIN_RIDER = 20, 10, 5

data = require("facts", "riders", "city_change")
facts, riders, events = data["facts"], data["riders"], data["city_change"]
ref = reference_date(facts)

page_header("", "Action list",
            "Where to look first, ranked by how many orders each item costs against the network average.")
flt = filter_bar(facts, show_status=False, key="ac")
view = flt.apply(facts)
st.caption(f"Showing **{len(view):,}** of {len(facts):,} orders · {describe(flt, facts)}")
if view.empty:
    empty_state()
    st.stop()

k = kpis(view)
t = tokens()
net_ret, net_late = k["return_rate"], k["sla_breach_rate"]

# ---------------------------------------------------------------- riders
rt = rider_table(view, riders, ref)
rt["q5_flag"] = rt["delivery_man_id"].map(q5_flags(facts, riders)).fillna(False).astype(bool)
active = rt[rt["orders"] >= MIN_RIDER].copy()
active["excess_returns"] = active["returned"] - active["orders"] * net_ret
coach = active[active["q5_flag"] & (active["excess_returns"] >= 1)].sort_values("excess_returns", ascending=False)

# ---------------------------------------------------------------- cities
cities = group_performance(view, "delivery_city")
cities = cities[cities["orders"] >= MIN_CITY].copy()
cities["excess_late"] = cities["sla_breaches"] - cities["orders"] * net_late
cities["excess_returns"] = cities["returned"] - cities["orders"] * net_ret
review_cities = cities[(cities["excess_late"] > 0) | (cities["excess_returns"] > 0)].copy()
review_cities["excess_total"] = review_cities[["excess_late", "excess_returns"]].clip(lower=0).sum(axis=1)
review_cities = review_cities[review_cities["excess_total"] >= 2].sort_values("excess_total", ascending=False)

# ---------------------------------------------------------------- routes
v = view.assign(route=view["pickup_city"] + " → " + view["delivery_city"])
routes = group_performance(v, "route")
routes = routes[routes["orders"] >= MIN_ROUTE].copy()
routes["excess_late"] = routes["sla_breaches"] - routes["orders"] * net_late
slow_routes = routes[routes["excess_late"] >= 1].sort_values("excess_late", ascending=False)

# ---------------------------------------------------------------- city changes
cc = view[view["has_city_change"]].merge(events, on="order_id", how="left", suffixes=("", "_ev"))
cc["city_change_reason"] = cc["city_change_reason"].map(pretty_reason)
reasons = pd.DataFrame()
if len(cc):
    reasons = cc.groupby("city_change_reason").agg(
        orders=("order_id", "nunique"),
        returned=("order_status", lambda s: int((s == "Return").sum())),
        late=("sla_breached", "sum")).reset_index()
    reasons["return_rate"] = reasons["returned"] / reasons["orders"]
    reasons["late_rate"] = reasons["late"] / reasons["orders"]
    reasons = reasons.sort_values("orders", ascending=False)

# ---------------------------------------------------------------- headline
coach_excess = float(coach["excess_returns"].sum()) if len(coach) else 0.0
city_excess = float(review_cities["excess_late"].clip(lower=0).sum()) if len(review_cities) else 0.0
hero_row([
    dict(label="Riders to coach", value=fmt_int(len(coach)), color=t["returned"], key="ac_h1",
         meter=kpi_meter(len(coach), len(active), "var(--cb-returned)", "ac_coach", "Riders to coach, of riders with 5+ orders"),
         detail=f"About {coach_excess:.0f} returns above the network rate",
         help_text="Riders who meet Q5 (tenure over 30 days, return ratio over 20%, full dataset) and return more "
                   "orders in this view than the network return rate would predict."),
    dict(label="Cities to review", value=fmt_int(len(review_cities)), color=t["breach"], key="ac_h2",
         meter=kpi_meter(len(review_cities), len(cities), "var(--cb-breach)", "ac_cities", "Cities to review, of cities with 20+ orders"),
         detail=f"About {city_excess:.0f} late orders above the network rate",
         help_text="Cities with 20+ orders that have at least 2 more late or returned orders than the network rates predict."),
    dict(label="Routes running late", value=fmt_int(len(slow_routes)), color=t["series"][6], key="ac_h3",
         meter=kpi_meter(len(slow_routes), len(routes), t["series"][6], "ac_routes", "Late routes, of routes with 10+ orders"),
         detail=f"of {fmt_int(len(routes))} routes with {MIN_ROUTE}+ orders",
         help_text="Pickup to delivery city pairs with 10+ orders and more late orders than the network rate predicts."),
])
stat_strip([
    dict(label="Network return rate", value=fmt_pct(net_ret), color=t["returned"], help="Returned ÷ all orders in this view"),
    dict(label="Network late rate", value=fmt_pct(net_late), color=t["breach"], help="SLA breaches ÷ all orders in this view"),
    dict(label="Riders checked", value=fmt_int(len(active)), help=f"Riders with {MIN_RIDER}+ orders"),
    dict(label="Cities checked", value=fmt_int(len(cities)), help=f"Cities with {MIN_CITY}+ orders"),
    dict(label="City changes", value=fmt_int(cc["order_id"].nunique() if len(cc) else 0), help="Orders with a City Change log"),
], key="ac")

notes = []
if len(coach):
    top = coach.iloc[0]
    notes.append(f"Start with {top['delivery_man_name']} ({top['working_area']}): {fmt_int(top['returned'])} returns "
                 f"from {fmt_int(top['orders'])} orders, about {top['excess_returns']:.0f} more than the network rate.")
if len(review_cities):
    c = review_cities.iloc[0]
    notes.append(f"{c['delivery_city']} has the largest gap: {fmt_pct(c['sla_breach_rate'])} late and "
                 f"{fmt_pct(c['return_rate'])} returned, against {fmt_pct(net_late)} and {fmt_pct(net_ret)} overall.")
if len(reasons):
    r = reasons.iloc[0]
    notes.append(f"The most common city change reason is \"{r['city_change_reason']}\" ({fmt_int(r['orders'])} orders); "
                 f"{fmt_pct(r['late_rate'])} of those were late.")
findings(notes, title="Start here")
st.write("")

# ---------------------------------------------------------------- tables
c1, c2 = st.columns([1.15, 1], gap="medium")
with c1:
    with card("coach", "1. Riders to coach",
              "Q5 riders ordered by returns above the network rate. Tenure is counted to "
              f"{ref:%d %b %Y}."):
        if coach.empty:
            st.caption("No rider in this view meets both conditions.")
        else:
            tbl = coach[["delivery_man_name", "working_area", "tenure_days", "orders", "returned",
                         "return_ratio", "excess_returns"]].head(10)
            data_table(tbl, key="ac_coach_t", export_name="riders_to_coach", column_config={
                "delivery_man_name": "Rider", "working_area": "Area", "tenure_days": "Tenure (days)",
                "orders": "Orders", "returned": "Returned",
                "return_ratio": st.column_config.ProgressColumn("Return ratio", format="percent", min_value=0, max_value=1),
                "excess_returns": st.column_config.NumberColumn("Above network", format="%.1f",
                                                                help="Returned minus orders × network return rate")})
with c2:
    with card("cities", "2. Cities to review", "Late and returned orders above the network rate"):
        if review_cities.empty:
            st.caption("No city with 20+ orders is above the network rates.")
        else:
            tbl = review_cities[["delivery_city", "orders", "sla_breach_rate", "excess_late",
                                 "return_rate", "excess_returns"]].head(8)
            tbl = tbl.assign(sla_breach_rate=tbl["sla_breach_rate"] * 100, return_rate=tbl["return_rate"] * 100,
                             excess_late=tbl["excess_late"].where(tbl["excess_late"] > 0),
                             excess_returns=tbl["excess_returns"].where(tbl["excess_returns"] > 0))
            data_table(tbl, key="ac_city_t", export_name="cities_to_review", column_config={
                "delivery_city": "City", "orders": "Orders",
                "sla_breach_rate": st.column_config.NumberColumn("Late rate", format="%.1f%%"),
                "excess_late": st.column_config.NumberColumn("Late above all", format="%.1f", help="Blank: at or below the rate for all orders"),
                "return_rate": st.column_config.NumberColumn("Returned", format="%.1f%%"),
                "excess_returns": st.column_config.NumberColumn("Returns above all", format="%.1f", help="Blank: at or below the rate for all orders")})

c1, c2 = st.columns(2, gap="medium")
with c1:
    with card("routes", "3. Routes running late", f"City pairs with {MIN_ROUTE}+ orders, most late orders above the network rate first"):
        if slow_routes.empty:
            st.caption("No route is above the network late rate.")
        else:
            tbl = slow_routes[["route", "orders", "sla_breaches", "sla_breach_rate", "avg_aging_hours", "excess_late"]].head(8)
            tbl = tbl.assign(sla_breach_rate=tbl["sla_breach_rate"] * 100)
            data_table(tbl, key="ac_route_t", export_name="late_routes", column_config={
                "route": "Route", "orders": "Orders", "sla_breaches": "Late",
                "sla_breach_rate": st.column_config.NumberColumn("Late rate", format="%.1f%%"),
                "avg_aging_hours": st.column_config.NumberColumn("Avg aging (h)", format="%.1f"),
                "excess_late": st.column_config.NumberColumn("Above network", format="%.1f")})
with c2:
    with card("reasons", "4. City change reasons", "How orders with each reason ended"):
        if reasons.empty:
            st.caption("No city changes in this view.")
        else:
            rs = reasons[["city_change_reason", "orders", "return_rate", "late_rate"]]
            rs = rs.assign(return_rate=rs["return_rate"] * 100, late_rate=rs["late_rate"] * 100)
            data_table(rs, key="ac_reason_t",
                       export_name="city_change_reasons", column_config={
                           "city_change_reason": "Reason", "orders": "Orders",
                           "return_rate": st.column_config.NumberColumn("Returned", format="%.1f%%"),
                           "late_rate": st.column_config.NumberColumn("Late rate", format="%.1f%%")})

note("\"Above network\" is the group's count minus what the network rate for the same number of orders "
     "would give. It ranks where to look first; it is not a forecast or a target.")
