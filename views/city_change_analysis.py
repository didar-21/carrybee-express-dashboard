"""Page 5 - City Change Analysis: orders whose delivery city changed in transit.

Counts are of distinct orders: vw_order_facts has one row per order, and the City Change
attributes come from vw_city_change_events, which keeps one event per order."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components import charts
from components.data_tables import data_table, dt_col, hours_col
from components.filters import describe, filter_bar
from components.header import card, empty_state, findings, insight, page_header
from components.kpi_cards import hero_row, stat_strip
from components.page_data import require
from components.progress import kpi_meter, outcome_sla_panel
from config.database import safe_error
from services.order_service import order_logs
from utils.calculations import ORDER_STATUSES, kpis
from utils.formatting import fmt_hours, fmt_int, fmt_pct, pretty_reason
from utils.theme import status_colors, tokens

data = require("facts", "city_change")
facts, events = data["facts"], data["city_change"]

page_header("", "City changes",
            "Orders with a \"City Change processed\" log. Final status comes from the orders table.")
flt = filter_bar(facts, key="cc")
view = flt.apply(facts)
cc = view[view["has_city_change"]].merge(events, on="order_id", how="left", suffixes=("", "_ev"))
cc["city_change_reason"] = cc["city_change_reason"].map(pretty_reason)
st.caption(f"**{len(cc):,}** City Change orders in the current filter · {describe(flt, facts)}")
if cc.empty:
    empty_state("No City Change orders match the current filters.")
    st.stop()

k = kpis(cc)
sc = status_colors()
share = len(cc) / len(view) if len(view) else float("nan")
n = k["total_orders"]
t = tokens()
net = kpis(view)
hero_row([
    dict(label="Orders with a city change", frac=share, color=t["series"][6], key="cc_h1", tag="",
         meter=kpi_meter(n, len(view), t["series"][6], "cc_share", "City Change orders of all filtered orders"),
         detail=f"{fmt_int(n)} of {fmt_int(len(view))} orders",
         help_text="Distinct orders with a “City Change processed” log ÷ all orders in the filter."),
    dict(label="Delivered after the change", frac=k["success_rate"], color=t["delivered"], key="cc_h2", tag="Success",
         meter=kpi_meter(k["delivered"], n, "var(--cb-delivered)", "cc_del", "Delivered of City Change orders", 370),
         detail=f"{fmt_int(k['delivered'])} orders. All orders: {fmt_pct(net['success_rate'])}",
         help_text="Delivered ÷ City Change orders. Final status comes from the orders table."),
    dict(label="Late after the change", frac=k["sla_breach_rate"], color=t["breach"], key="cc_h3", tag="SLA",
         meter=kpi_meter(k["sla_breaches"], n, "var(--cb-breach)", "cc_sla", "City Change orders that breached their SLA", 440),
         detail=f"{fmt_int(k['sla_breaches'])} orders. All orders: {fmt_pct(net['sla_breach_rate'])}",
         help_text="SLA breaches ÷ City Change orders; the SLA uses the new delivery city."),
])
stat_strip([
    dict(label="City changes", value=fmt_int(n), help="Distinct City Change orders"),
    dict(label="Delivered", value=fmt_int(k["delivered"]), color=sc["Delivery"], help="After the change"),
    dict(label="Returned", value=fmt_int(k["returned"]), color=sc["Return"], help="After the change"),
    dict(label="Lost", value=fmt_int(k["lost"]), color=sc["Lost"], help="After the change"),
    dict(label="Late", value=fmt_int(k["sla_breaches"]), color=t["breach"], help="SLA breaches after the change"),
], key="cc")
_top = cc.groupby("city_change_reason")["order_id"].nunique().sort_values(ascending=False)
_f = []
if len(_top):
    _f.append(f"The most common reason is \"{_top.index[0]}\": {fmt_int(_top.iloc[0])} orders, "
              f"{fmt_pct(_top.iloc[0] / n)} of city changes.")
_d = k["success_rate"] - net["success_rate"]
_f.append(f"Success rate after a city change is {fmt_pct(k['success_rate'])}, against {fmt_pct(net['success_rate'])} "
          f"for all orders.")
_l = k["sla_breach_rate"] - net["sla_breach_rate"]
_f.append(f"Their late rate is {fmt_pct(k['sla_breach_rate'])}, {abs(_l) * 100:.1f} points "
          f"{'above' if _l >= 0 else 'below'} all orders.")
findings(_f, title="Notes")
st.write("")
with card("cc_mix", "Outcomes and late orders after a city change",
          "Route type uses the new delivery city"):
    outcome_sla_panel(cc, "cc", status_label="Final status of City Change orders")
st.write("")

reasons = cc.groupby("city_change_reason").agg(orders=("order_id", "nunique")).reset_index()
c1, c2 = st.columns(2, gap="medium")
with c1:
    with card("reasons", "Reasons", "Orders per reason"):
        charts.show(charts.hbar(reasons, "city_change_reason", "orders",
                                text=[f"{v} · {v / len(cc):.0%}" for v in reasons["orders"]],
                                hover="%{y}: %{x} orders"), "cc_reasons", height=300)
with c2:
    with card("status", "Final status by reason", ""):
        g = cc.pivot_table(index="city_change_reason", columns="order_status", values="order_id",
                           aggfunc="nunique", fill_value=0).reindex(columns=ORDER_STATUSES, fill_value=0)
        fig = go.Figure()
        for s in ORDER_STATUSES:
            fig.add_trace(go.Bar(x=g.index, y=g[s], name=charts.STATUS_LABEL[s],
                                 marker=dict(color=sc[s], cornerradius=3),
                                 hovertemplate="%{x}: %{y} " + charts.STATUS_LABEL[s].lower() + "<extra></extra>"))
        order = g.sum(axis=1).sort_values(ascending=False).index.tolist()
        fig.update_layout(barmode="group", yaxis_title="Orders", bargap=0.25,
                          xaxis=dict(categoryorder="array", categoryarray=order))
        charts.show(fig, "cc_status", height=300)

c1, c2 = st.columns([1.2, 1], gap="medium")
with c1:
    with card("aging", "Aging by final status", "One dot per order. Lines mark the 24 h and 48 h SLA."):
        charts.show(charts.aging_box(cc, "order_status", ORDER_STATUSES, sc, charts.STATUS_LABEL), "cc_aging",
                    height=420)
with c2:
    with card("compare", "Aging: city change vs other orders", "Hours from pickup to final status"):
        other = view[~view["has_city_change"]]
        comp = [("City Change", cc), ("No City Change", other)]
        rows = [(n, len(d), d["aging_hours"].mean(), d["aging_hours"].median(), d["sla_breached"].mean()) for n, d in comp]
        cmp_df = pd.DataFrame(rows, columns=["group", "orders", "mean_aging", "median_aging", "breach_rate"])
        data_table(cmp_df, key="cc_cmp", column_config={
            "group": "Group", "orders": "Orders", "mean_aging": hours_col("Mean aging (h)"),
            "median_aging": hours_col("Median aging (h)"),
            "breach_rate": st.column_config.NumberColumn("Late rate", format="percent")})
        if len(other):
            st.markdown(f"- City change orders take {fmt_hours(cc['aging_hours'].mean())} on average, against "
                        f"{fmt_hours(other['aging_hours'].mean())} for other orders.")
        flows = cc.groupby(["from_city", "to_city"]).size().sort_values(ascending=False)
        if len(flows):
            (a, b), n = flows.index[0], flows.iloc[0]
            st.markdown(f"- The most frequent change is {a} → {b} ({n} orders).")
        st.markdown(f"- {fmt_pct(cc['sla_breached'].mean())} of city change orders were late, against "
                    f"{fmt_pct(other['sla_breached'].mean() if len(other) else float('nan'))} of the rest.")

with card("table", "City Change orders", "One row per order (the first City Change log if there were several)"):
    tbl = cc[["order_id", "city_change_reason", "from_city", "to_city", "pickup_city", "order_status", "aging_hours",
              "sla_breached", "city_change_time", "order_delivery_date"]] \
        .sort_values("order_id")
    data_table(tbl, key="cc_table", export_name="city_change_orders", searchable=True, column_config={
        "order_id": st.column_config.NumberColumn("Order ID", format="%d"), "city_change_reason": "Reason",
        "from_city": "Original city", "to_city": "New city", "pickup_city": "Pickup city",
        "order_status": "Final status", "aging_hours": hours_col("Aging (h)"),
        "sla_hours": st.column_config.NumberColumn("SLA (h)"),
        "sla_breached": st.column_config.CheckboxColumn("Late"),
        "city_change_time": dt_col("Changed at"), "order_pickup_date": dt_col("Picked up"),
        "order_delivery_date": dt_col("Closed")})

st.write("")
ids = tbl["order_id"].tolist()
sel = st.selectbox("Order detail (type to search)", ids, key="cc_detail", format_func=lambda v: f"Order {v}")
try:
    logs = order_logs(int(sel))
    with card("logs", f"Order {sel}: log history", "Chronological; the City Change log is the Hold row naming both cities"):
        st.dataframe(logs[["log_creation_time", "current_status", "description", "city", "hours_since_created"]],
                     hide_index=True, width="stretch", key=f"cc_logs_{sel}", column_config={
                         "log_creation_time": dt_col("Created"), "current_status": "Status",
                         "description": st.column_config.TextColumn("Description", width="large"), "city": "City",
                         "hours_since_created": hours_col("+ hours")})
except Exception as exc:
    st.error(f"Could not load logs: {safe_error(exc)}")
