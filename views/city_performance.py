"""Page 2 - City Performance: outcomes, rates and SLA by delivery city, with a city drill-down."""
import streamlit as st

from components import charts
from components.data_tables import data_table, pct_col
from components.filters import describe, filter_bar
from components.header import card, empty_state, insight, note, page_header
from components.kpi_cards import kpi_row
from components.page_data import require
from components.progress import kpi_meter, outcome_sla_panel
from services.city_service import city_performance
from services.rider_service import q5_flags, reference_date, rider_table
from utils.calculations import daily_summary, kpis
from utils.formatting import fmt_hours, fmt_int, fmt_pct

data = require("facts", "riders")
facts, riders = data["facts"], data["riders"]

page_header("Network", "City Performance",
            "Every metric is grouped by the order's final delivery_city. Rates use all orders closed in the city "
            "as the denominator.")
flt = filter_bar(facts, show_status=False, show_city=False, key="cp")
view = flt.apply(facts)
st.caption(f"Showing **{len(view):,}** of {len(facts):,} orders · {describe(flt, facts)}")
if view.empty:
    empty_state()
    st.stop()

perf = city_performance(view)
overall = kpis(view)
best = perf.iloc[0]
worst_sla = perf.sort_values("sla_breach_rate", ascending=False).iloc[0]
kpi_row([
    dict(label="Delivery Cities", value=fmt_int(len(perf)), icon="city", foot="Distinct delivery_city values"),
    dict(label="Orders", value=fmt_int(overall["total_orders"]), icon="box",
         foot=f"Busiest: <b>{perf.sort_values('orders').iloc[-1]['delivery_city']}</b>"),
    dict(label="Highest Success Rate", value=fmt_pct(best["success_rate"]), icon="check",
         meter=kpi_meter(int(best["delivered"]), int(best["orders"]), "var(--cb-delivered)", "cp_best",
                         f"{best['delivery_city']}: delivered orders", 300),
         foot=f"<b>{best['delivery_city']}</b> · network {fmt_pct(overall['success_rate'])}"),
    dict(label="Highest SLA Breach Rate", value=fmt_pct(worst_sla["sla_breach_rate"]), icon="alert",
         meter=kpi_meter(int(worst_sla["sla_breaches"]), int(worst_sla["orders"]), "var(--cb-breach)", "cp_worst",
                         f"{worst_sla['delivery_city']}: orders that breached their SLA", 370),
         foot=f"<b>{worst_sla['delivery_city']}</b> · network {fmt_pct(overall['sla_breach_rate'])}"),
])
st.write("")

if "cp_city" not in st.session_state:
    st.session_state["cp_city"] = perf.sort_values("orders").iloc[-1]["delivery_city"]

c1, c2 = st.columns([1, 1.5], gap="medium")
with c1:
    with card("orders", "Total orders by city", "Click a bar to open that city's detail below"):
        clicked = charts.show(
            charts.hbar(perf, "delivery_city", "orders", text=[f"{v:,}" for v in perf["orders"]],
                        hover="%{y}: %{x:,} orders", highlight={st.session_state["cp_city"]}),
            "cp_orders", height=430, clickable=True)
        sel_click = clicked[:1]
        if sel_click != st.session_state.get("cp_click_last"):     # act on new clicks only
            st.session_state["cp_click_last"] = sel_click
            if sel_click and sel_click[0] != st.session_state["cp_city"]:
                st.session_state["cp_city"] = sel_click[0]
                st.session_state["cp_city_select"] = sel_click[0]   # selectbox is created later in the run
                st.rerun()
with c2:
    with card("outcomes", "Delivered, returned and lost by city", "Grouped by outcome; sorted by total orders"):
        charts.show(charts.outcome_grouped(perf, "delivery_city"), "cp_outcomes", height=430)

with card("rates", "City-wise success, return and SLA breach rates", "All three rates share one percentage axis"):
    charts.show(charts.rate_compare(perf, "delivery_city", [("success_rate", "Success rate"),
                                                             ("return_rate", "Return rate"),
                                                             ("sla_breach_rate", "SLA breach rate")]),
                "cp_rates", height=340)

with card("rank", "City performance ranking", "Ranked by delivery success rate (ties: more orders first)"):
    table = perf[["rank", "delivery_city", "orders", "delivered", "returned", "lost", "success_rate",
                  "return_rate", "sla_breaches", "sla_breach_rate", "avg_aging_hours"]]
    data_table(table, key="cp_table", export_name="city_performance", column_config={
        "rank": st.column_config.NumberColumn("Rank", width="small"), "delivery_city": "Delivery city",
        "orders": "Orders", "delivered": "Delivered", "returned": "Returned", "lost": "Lost",
        "success_rate": st.column_config.ProgressColumn("Success rate", format="percent", min_value=0, max_value=1),
        "return_rate": st.column_config.ProgressColumn("Return rate", format="percent", min_value=0, max_value=1),
        "sla_breaches": "SLA breaches",
        "sla_breach_rate": st.column_config.ProgressColumn("SLA breach rate", format="percent", min_value=0,
                                                           max_value=1, help="Breaches ÷ all orders in the city"),
        "avg_aging_hours": st.column_config.NumberColumn("Avg aging (h)", format="%.1f")})
    note("No geographic map is shown: the dataset has no coordinates, and placing cities by guessed "
         "positions would add precision the data does not have.")

# ---------------------------------------------------------------- drill-down
st.write("")
cities = perf.sort_values("delivery_city")["delivery_city"].tolist()
if st.session_state.get("cp_city_select") not in cities:
    st.session_state["cp_city_select"] = st.session_state["cp_city"] if st.session_state["cp_city"] in cities else cities[0]
sel = st.selectbox("City detail", cities, key="cp_city_select")
if sel != st.session_state["cp_city"]:
    st.session_state["cp_city"] = sel
city_view = view[view["delivery_city"] == sel]
ck = kpis(city_view)
kpi_row([
    dict(label=f"{sel} · Orders", value=fmt_int(ck["total_orders"]), icon="box",
         foot=f"{(city_view['route_type'] == 'Same City').sum()} same-city · "
              f"{(city_view['route_type'] == 'Outside City').sum()} outside"),
    dict(label="Success Rate", value=fmt_pct(ck["success_rate"]), icon="check",
         meter=kpi_meter(ck["delivered"], ck["total_orders"], "var(--cb-delivered)", "cpc_s", f"{sel}: delivered orders"),
         foot=f"{ck['delivered']} delivered · network {fmt_pct(overall['success_rate'])}"),
    dict(label="Return Rate", value=fmt_pct(ck["return_rate"]), icon="undo",
         meter=kpi_meter(ck["returned"], ck["total_orders"], "var(--cb-returned)", "cpc_r", f"{sel}: returned orders", 370),
         foot=f"{ck['returned']} returned · {ck['lost']} lost"),
    dict(label="SLA Breach Rate", value=fmt_pct(ck["sla_breach_rate"]), icon="clock",
         meter=kpi_meter(ck["sla_breaches"], ck["total_orders"], "var(--cb-breach)", "cpc_b",
                         f"{sel}: orders that breached their SLA", 440),
         foot=f"{ck['sla_breaches']} breaches · avg aging {fmt_hours(ck['avg_aging_hours'])}"),
], key="cp_city")
st.write("")
with card("city_mix", f"{sel}: outcome mix and SLA breaches",
          "Shares of this city's orders. A breach is aging above the SLA; lower is better."):
    outcome_sla_panel(city_view, "cp_city")
st.write("")
c1, c2 = st.columns([1.4, 1], gap="medium")
with c1:
    with card("city_daily", f"{sel}: daily delivered vs returned"):
        charts.show(charts.daily_outcomes(daily_summary(city_view)), "cp_city_daily", height=300)
with c2:
    with card("city_riders", f"{sel}: delivery men", "Assigned orders in this city and the current date range"):
        rt = rider_table(city_view, riders, reference_date(facts))
        rt["q5_flag"] = rt["delivery_man_id"].map(q5_flags(facts, riders))
        rt = rt[rt["orders"] > 0][["delivery_man_name", "orders", "delivered", "return_ratio", "q5_flag"]]
        data_table(rt, key="cp_city_riders", column_config={
            "delivery_man_name": "Delivery man", "orders": "Orders", "delivered": "Delivered",
            "return_ratio": pct_col("Return ratio"),
            "q5_flag": st.column_config.CheckboxColumn("Q5 flag", help="Tenure > 30 days and return ratio > 20%")})
src = city_view.groupby("pickup_city").size().sort_values(ascending=False)
if len(src):
    insight(f"Most {sel} orders were picked up in **{src.index[0]}** ({src.iloc[0]} of {len(city_view)}). "
            f"Its success rate is **{fmt_pct(ck['success_rate'])}** against a network rate of "
            f"{fmt_pct(overall['success_rate'])}.")
