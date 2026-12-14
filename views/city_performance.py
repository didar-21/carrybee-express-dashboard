"""Page 2 - City Performance: outcomes, rates and SLA by delivery city, with a city drill-down."""
import streamlit as st

from components import charts
from components.data_tables import data_table, pct_col
from components.filters import describe, filter_bar
from components.header import card, empty_state, findings, insight, note, page_header
from components.kpi_cards import hero_row, kpi_row, stat_strip
from components.page_data import require
from components.progress import kpi_meter, outcome_sla_panel
from services.city_service import city_performance
from services.rider_service import q5_flags, reference_date, rider_table
from utils.calculations import daily_summary, kpis
from utils.formatting import fmt_hours, fmt_int, fmt_pct
from utils.theme import tokens

data = require("facts", "riders")
facts, riders = data["facts"], data["riders"]

page_header("Cities", "Which cities deliver, and which struggle?",
            "Each parcel counts toward the city it was finally delivered to.")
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
t = tokens()
busiest = perf.sort_values("orders").iloc[-1]
weakest = perf.sort_values(["success_rate", "orders"], ascending=[True, False]).iloc[0]
hero_row([
    dict(label="Strongest city", frac=best["success_rate"], color=t["delivered"], key="cp_h1", tag=best["delivery_city"],
         meter=kpi_meter(int(best["delivered"]), int(best["orders"]), "var(--cb-delivered)", "cp_best",
                         f"{best['delivery_city']}: delivered orders", 300),
         detail=f"<b>{fmt_int(best['delivered'])}</b> of {fmt_int(best['orders'])} delivered · network {fmt_pct(overall['success_rate'])}",
         help_text="City with the highest delivery success rate (delivered ÷ orders closed in that delivery_city)."),
    dict(label="Most often late", frac=worst_sla["sla_breach_rate"], color=t["breach"], key="cp_h2",
         tag=worst_sla["delivery_city"],
         meter=kpi_meter(int(worst_sla["sla_breaches"]), int(worst_sla["orders"]), "var(--cb-breach)", "cp_worst",
                         f"{worst_sla['delivery_city']}: orders that breached their SLA", 370),
         detail=f"<b>{fmt_int(worst_sla['sla_breaches'])}</b> late parcels · network {fmt_pct(overall['sla_breach_rate'])}",
         help_text="City with the highest SLA breach rate (aging above 24 h same city / 48 h outside)."),
    dict(label="Gap: strongest vs weakest", value=f"{(best['success_rate'] - weakest['success_rate']) * 100:.1f} pts",
         color=t["returned"], key="cp_h3", tag="Spread",
         detail=f"<b>{weakest['delivery_city']}</b> is weakest at {fmt_pct(weakest['success_rate'])}",
         help_text="Difference in delivery success rate between the best and the weakest delivery city, in percentage points."),
])
stat_strip([
    dict(label="Cities", value=fmt_int(len(perf)), help="Distinct delivery_city values"),
    dict(label="Parcels", value=fmt_int(overall["total_orders"]), help="Orders closed in the selected period"),
    dict(label="Busiest", value=str(busiest["delivery_city"]), help=f"{fmt_int(busiest['orders'])} orders"),
    dict(label="Network success", value=fmt_pct(overall["success_rate"]), color=t["delivered"], help="Delivered ÷ all orders"),
    dict(label="Network late", value=fmt_pct(overall["sla_breach_rate"]), color=t["breach"], help="SLA breaches ÷ all orders"),
], key="cp")
above = perf[perf["sla_breach_rate"] > overall["sla_breach_rate"]]
findings([
    f"**{busiest['delivery_city']}** carries the most parcels: **{fmt_pct(busiest['orders'] / overall['total_orders'])}** "
    f"of the network ({fmt_int(busiest['orders'])} orders).",
    f"Delivery success runs from **{fmt_pct(weakest['success_rate'])}** in {weakest['delivery_city']} to "
    f"**{fmt_pct(best['success_rate'])}** in {best['delivery_city']}.",
    f"**{len(above)} of {len(perf)}** cities run late more often than the network ({fmt_pct(overall['sla_breach_rate'])}).",
], title="What stands out")
st.write("")

if "cp_city" not in st.session_state:
    st.session_state["cp_city"] = perf.sort_values("orders").iloc[-1]["delivery_city"]

c1, c2 = st.columns([1, 1.5], gap="medium")
with c1:
    with card("orders", "Parcels per city", "Click a bar to open that city below"):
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
    with card("outcomes", "How each city's parcels ended", "Busiest city first"):
        charts.show(charts.outcome_grouped(perf, "delivery_city"), "cp_outcomes", height=430)

with card("rates", "Success, returns and lateness side by side", "One shared percentage scale"):
    charts.show(charts.rate_compare(perf, "delivery_city", [("success_rate", "Success rate"),
                                                             ("return_rate", "Return rate"),
                                                             ("sla_breach_rate", "SLA breach rate")]),
                "cp_rates", height=340)

with card("rank", "City league table", "Best delivery success first · ties go to the busier city"):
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
