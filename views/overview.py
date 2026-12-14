"""Page 1 - Overview: headline KPIs, trends and recent orders for the filtered order set."""
import streamlit as st

from components import charts
from components.data_tables import data_table, dt_col, hours_col
from components.filters import describe, filter_bar, set_filter
from components.header import card, empty_state, findings, insight, page_header
from components.kpi_cards import hero_row, sparkline_svg, stat_strip
from components.page_data import require
from components.progress import kpi_meter, outcome_sla_panel
from services.city_service import route_matrix
from utils.calculations import daily_summary, group_performance, kpis
from utils.formatting import fmt_hours, fmt_int, fmt_pct
from utils.theme import status_colors, tokens

page_header("Network pulse", "Where did every parcel end up?",
            "Delivered, sent back or lost, and how many arrived later than promised.")
data = require("facts")
facts = data["facts"]
flt = filter_bar(facts, key="ov")
view = flt.apply(facts)
st.caption(f"Showing **{len(view):,}** of {len(facts):,} orders · {describe(flt, facts)}")
if view.empty:
    empty_state()
    st.stop()

k = kpis(view)
sc = status_colors()
t = tokens()
n = k["total_orders"]

# Weekly shares for the sparklines (same rule as the weekly chart: weeks with >= 10 orders).
wk = view.assign(week=view["closure_date"].dt.to_period("W-SUN").dt.start_time).groupby("week").agg(
    orders=("order_id", "size"), delivered=("order_status", lambda s: (s == "Delivery").sum()),
    returned=("order_status", lambda s: (s == "Return").sum()), breaches=("sla_breached", "sum"))
wk = wk[wk["orders"] >= 10]


def _spark(col: str, color: str, what: str) -> str:
    vals = (wk[col] / wk["orders"]).tolist()
    if len(vals) < 2:
        return ""
    return sparkline_svg(vals, color, f"Weekly {what}, {len(vals)} weeks: "
                                      f"{fmt_pct(min(vals))} to {fmt_pct(max(vals))}")


hero_row([
    dict(label="Reached the customer", frac=k["success_rate"], color=t["delivered"], key="h_success", tag="Success",
         detail=f"<b>{fmt_int(k['delivered'])}</b> of {fmt_int(n)} parcels handed over",
         meter=kpi_meter(k["delivered"], n, "var(--cb-delivered)", "m_success", "Delivered orders", 260),
         spark=_spark("delivered", t["delivered"], "delivery success rate"),
         help_text="Delivered orders ÷ all orders (order_status = Delivery). Higher is better."),
    dict(label="Sent back to merchant", frac=k["return_rate"], color=t["returned"], key="h_return", tag="Return",
         detail=f"<b>{fmt_int(k['returned'])}</b> came back · {fmt_pct(k['daily_avg_return_ratio'])} on a typical day",
         meter=kpi_meter(k["returned"], n, "var(--cb-returned)", "m_return", "Returned orders", 330),
         spark=_spark("returned", t["returned"], "return rate"),
         help_text="Returned orders ÷ all orders (order_status = Return). Daily average = mean of each "
                   "day's returns ÷ orders closed that day. Lower is better."),
    dict(label="Arrived late", frac=k["sla_breach_rate"], color=t["breach"], key="h_breach", tag="SLA",
         detail=f"<b>{fmt_int(k['sla_breaches'])}</b> parcels missed the 24 h / 48 h promise",
         meter=kpi_meter(k["sla_breaches"], n, "var(--cb-breach)", "m_breach", "Orders that breached their SLA", 400),
         spark=_spark("breaches", t["breach"], "SLA breach rate"),
         help_text="Orders whose aging exceeded the SLA (24 h same city, 48 h outside city) ÷ all orders, "
                   "every outcome included. Lower is better."),
])

stat_strip([
    dict(label="Parcels", value=fmt_int(n), help="Distinct orders closed in the selected period"),
    dict(label="Delivered", value=fmt_int(k["delivered"]), color=sc["Delivery"], help="order_status = Delivery"),
    dict(label="Returned", value=fmt_int(k["returned"]), color=sc["Return"], help="order_status = Return"),
    dict(label="Lost", value=fmt_int(k["lost"]), color=sc["Lost"],
         help=f"order_status = Lost · {fmt_pct(k['lost_rate'])} of orders"),
    dict(label="Late", value=fmt_int(k["sla_breaches"]), color=t["breach"],
         help="Aging > 24 h same city / 48 h outside city"),
    dict(label="Door to door", value=fmt_hours(k["avg_aging_hours"]),
         help="Mean hours from pickup to the final outcome"),
])


# Plain-language conclusions for the current filter; each line is skipped when the data can't support it.
def _findings() -> list[str]:
    out = []
    routes = group_performance(view, "route_type").set_index("route_type")
    if {"Same City", "Outside City"} <= set(routes.index) and routes["orders"].min() >= 10:
        same, out_c = routes.at["Same City", "sla_breach_rate"], routes.at["Outside City", "sla_breach_rate"]
        worse, better = ("Outside-city", "same-city") if out_c >= same else ("Same-city", "outside-city")
        hi, lo = max(same, out_c), min(same, out_c)
        if hi - lo >= 0.01:
            out.append(f"{worse} orders breach their SLA more often: **{fmt_pct(hi)}** vs {fmt_pct(lo)} for {better}.")
        else:
            out.append(f"About **{fmt_pct(k['sla_breach_rate'])}** of orders miss their SLA, at a similar rate "
                       f"for same-city ({fmt_pct(same)}) and outside-city ({fmt_pct(out_c)}) routes.")
    cities = group_performance(view, "delivery_city")
    cities = cities[cities["orders"] >= 20]
    if len(cities) >= 2:
        ranked = cities.sort_values(["return_rate", "orders"], ascending=[False, False])
        w = ranked.iloc[0]
        close = ranked[ranked["return_rate"] >= w["return_rate"] - 0.005].head(3)   # near-ties within 0.5 pt
        if len(close) > 1:
            names = ", ".join(close["delivery_city"].iloc[:-1]) + f" and {close['delivery_city'].iloc[-1]}"
            out.append(f"Returns are highest in **{names}**, each near **{fmt_pct(w['return_rate'])}** "
                       f"against {fmt_pct(k['return_rate'])} overall (cities with 20+ orders).")
        else:
            out.append(f"**{w['delivery_city']}** has the highest return rate: **{fmt_pct(w['return_rate'])}** "
                       f"({fmt_int(w['returned'])} of {fmt_int(w['orders'])}), against "
                       f"{fmt_pct(k['return_rate'])} overall.")
    if len(wk) >= 2:
        rate = wk["delivered"] / wk["orders"]
        lo_w, hi_w = rate.idxmin(), rate.idxmax()
        out.append(f"Weekly delivery success ranged from **{fmt_pct(rate.min())}** (week of {lo_w:%d %b}) "
                   f"to **{fmt_pct(rate.max())}** (week of {hi_w:%d %b}).")
    return out


findings(_findings(), title="What stands out")
st.write("")

# Parts of the whole: the final-status mix, and the SLA breach share for each route type.
with card("mix", "How the parcels ended, and who ran late",
          "Hover a bar for counts. Promise: 24 h inside a city, 48 h between cities."):
    outcome_sla_panel(view, "ov")
st.write("")

daily = daily_summary(view)
c1, c2 = st.columns([1, 1.6], gap="medium")
with c1:
    with card("status", "Final outcome", "Click a bar to focus the whole page on that outcome"):
        clicked = charts.show(charts.status_bars(view), "ov_status", height=250, clickable=True)
        # Act only on a new click: Plotly keeps its selection across reruns, and a stale
        # selection must not re-apply a filter the user has just reset.
        sel = clicked[:1]
        if sel != st.session_state.get("ov_status_last"):
            st.session_state["ov_status_last"] = sel
            if sel and list(flt.statuses) != sel:
                set_filter("statuses", sel)
                st.rerun()
with c2:
    with card("daily", "Parcels closed each day", "Counted on the day the outcome happened"):
        charts.show(charts.daily_orders(daily), "ov_daily", height=250)

c1, c2 = st.columns(2, gap="medium")
with c1:
    with card("outcomes", "Delivered and returned, day by day", "Split by outcome"):
        charts.show(charts.daily_outcomes(daily), "ov_outcomes", height=290)
with c2:
    with card("rr", "Share sent back each day", "Returns ÷ parcels closed that day · dashed line = typical day"):
        charts.show(charts.daily_return_ratio(daily, k["daily_avg_return_ratio"]), "ov_rr", height=290)

c1, c2 = st.columns([1.15, 1], gap="medium")
with c1:
    with card("routes", "Route map: from → to", "Parcels on every city pair · the diagonal stays inside one city"):
        charts.show(charts.route_heatmap(route_matrix(view)), "ov_routes", height=420)
with c2:
    with card("perf", "Week by week",
              "Success and late share per week · weeks under 10 parcels are left out"):
        charts.show(charts.weekly_performance(view), "ov_perf", height=420)
        busy = daily[daily["orders"] >= 5]
        best = busy.loc[busy["return_ratio"].idxmax()] if len(busy) else None
        if best is not None:
            insight(f"Highest daily return ratio (days with ≥ 5 orders): **{fmt_pct(best['return_ratio'])}** on "
                    f"{best['closure_date']:%d %b %Y} ({int(best['returned'])} of {int(best['orders'])} orders).")

with card("recent", "Latest closed parcels", "The 15 newest outcomes in this view"):
    recent = view.sort_values("order_delivery_date", ascending=False).head(15)
    table = recent[["order_id", "order_status", "customer_name", "delivery_man_name", "pickup_city", "delivery_city",
                    "order_pickup_date", "order_delivery_date", "aging_hours", "sla_hours", "sla_breached"]].copy()
    data_table(table, key="ov_recent", export_name="recent_orders", column_config={
        "order_id": st.column_config.NumberColumn("Order ID", format="%d"),
        "order_status": "Final status", "customer_name": "Customer", "delivery_man_name": "Delivery man",
        "pickup_city": "Pickup city", "delivery_city": "Delivery city",
        "order_pickup_date": dt_col("Picked up"), "order_delivery_date": dt_col("Closed"),
        "aging_hours": hours_col(), "sla_hours": st.column_config.NumberColumn("SLA (h)"),
        "sla_breached": st.column_config.CheckboxColumn("SLA breached")})
