"""Page 5 - City Change Analysis: orders whose delivery city changed in transit.

Counts are of distinct orders: vw_order_facts has one row per order, and the City Change
attributes come from vw_city_change_events, which keeps one event per order."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components import charts
from components.data_tables import data_table, dt_col, hours_col
from components.filters import describe, filter_bar
from components.header import card, empty_state, insight, page_header
from components.kpi_cards import kpi_row
from components.page_data import require
from components.progress import kpi_meter, outcome_sla_panel
from config.database import safe_error
from services.order_service import order_logs
from utils.calculations import ORDER_STATUSES, kpis
from utils.formatting import fmt_hours, fmt_int, fmt_pct
from utils.theme import status_colors

data = require("facts", "city_change")
facts, events = data["facts"], data["city_change"]

page_header("Exceptions", "City Change Analysis",
            "A City Change is a log whose description reads “City Change processed”. Hold logs for "
            "“Customer Unreachable” are not City Changes. Final status comes from the orders table.")
flt = filter_bar(facts, key="cc")
view = flt.apply(facts)
cc = view[view["has_city_change"]].merge(events, on="order_id", how="left", suffixes=("", "_ev"))
st.caption(f"**{len(cc):,}** City Change orders in the current filter · {describe(flt, facts)}")
if cc.empty:
    empty_state("No City Change orders match the current filters.")
    st.stop()

k = kpis(cc)
sc = status_colors()
share = len(cc) / len(view) if len(view) else float("nan")
n = k["total_orders"]
kpi_row([
    dict(label="City Change Orders", value=fmt_int(n), icon="swap",
         meter=kpi_meter(n, len(view), "var(--cb-highlight)", "cc_share", "City Change orders of all filtered orders"),
         foot=f"<b>{fmt_pct(share)}</b> of filtered orders (distinct)"),
    dict(label="Delivered after Change", value=fmt_int(k["delivered"]), icon="check", swatch=sc["Delivery"],
         meter=kpi_meter(k["delivered"], n, "var(--cb-delivered)", "cc_del", "Delivered of City Change orders", 370),
         foot=f"{fmt_pct(k['success_rate'])} · network {fmt_pct(kpis(view)['success_rate'])}"),
    dict(label="Returned after Change", value=fmt_int(k["returned"]), icon="undo", swatch=sc["Return"],
         meter=kpi_meter(k["returned"], n, "var(--cb-returned)", "cc_ret", "Returned of City Change orders", 440),
         foot=f"{fmt_pct(k['return_rate'])} · network {fmt_pct(kpis(view)['return_rate'])}"),
    dict(label="Lost after Change", value=fmt_int(k["lost"]), icon="lost", swatch=sc["Lost"],
         meter=kpi_meter(k["lost"], n, "var(--cb-lost)", "cc_lost", "Lost of City Change orders", 510),
         foot=f"{fmt_pct(k['lost_rate'])} of City Change orders"),
    dict(label="City Change SLA Breaches", value=fmt_int(k["sla_breaches"]), icon="alert",
         meter=kpi_meter(k["sla_breaches"], n, "var(--cb-breach)", "cc_sla", "City Change orders that breached their SLA", 580),
         foot=f"{fmt_pct(k['sla_breach_rate'])} · network {fmt_pct(kpis(view)['sla_breach_rate'])}"),
])
st.write("")
with card("cc_mix", "City Change orders: final status and SLA breaches",
          "Delivered vs Returned vs Lost after the change, and the SLA breach share by route (new delivery city)"):
    outcome_sla_panel(cc, "cc", status_label="Final status of City Change orders")
st.write("")

reasons = cc.groupby("city_change_reason").agg(orders=("order_id", "nunique")).reset_index()
c1, c2 = st.columns(2, gap="medium")
with c1:
    with card("reasons", "City Change reason distribution", "Distinct orders per reason (text after “Reason:”)"):
        charts.show(charts.hbar(reasons, "city_change_reason", "orders",
                                text=[f"{v} · {v / len(cc):.0%}" for v in reasons["orders"]],
                                hover="%{y}: %{x} orders"), "cc_reasons", height=300)
with c2:
    with card("status", "Final status by reason", "Outcome of City Change orders, grouped by reason"):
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
    with card("aging", "Aging hours by final status", "Each dot is an order; reference lines mark the two SLAs"):
        charts.show(charts.aging_box(cc, "order_status", ORDER_STATUSES, sc, charts.STATUS_LABEL), "cc_aging",
                    height=360)
with c2:
    with card("compare", "Aging: City Change vs other orders", "Same filters; pickup → final outcome"):
        other = view[~view["has_city_change"]]
        comp = [("City Change", cc), ("No City Change", other)]
        rows = [(n, len(d), d["aging_hours"].mean(), d["aging_hours"].median(), d["sla_breached"].mean()) for n, d in comp]
        cmp_df = pd.DataFrame(rows, columns=["group", "orders", "mean_aging", "median_aging", "breach_rate"])
        data_table(cmp_df, key="cc_cmp", column_config={
            "group": "Group", "orders": "Orders", "mean_aging": hours_col("Mean aging (h)"),
            "median_aging": hours_col("Median aging (h)"),
            "breach_rate": st.column_config.NumberColumn("SLA breach rate", format="percent")})
        if len(other):
            insight(f"City Change orders take **{fmt_hours(cc['aging_hours'].mean())}** on average versus "
                    f"{fmt_hours(other['aging_hours'].mean())} for other orders.")
        flows = cc.groupby(["from_city", "to_city"]).size().sort_values(ascending=False)
        if len(flows):
            (a, b), n = flows.index[0], flows.iloc[0]
            insight(f"Most frequent change: **{a} → {b}** ({n} orders).")

with card("table", "City Change orders", "One row per order (the first City Change log if there were several)"):
    tbl = cc[["order_id", "city_change_reason", "from_city", "to_city", "pickup_city", "order_status", "aging_hours",
              "sla_hours", "sla_breached", "city_change_time", "order_pickup_date", "order_delivery_date"]] \
        .sort_values("order_id")
    data_table(tbl, key="cc_table", export_name="city_change_orders", searchable=True, column_config={
        "order_id": st.column_config.NumberColumn("Order ID", format="%d"), "city_change_reason": "Reason",
        "from_city": "Original city", "to_city": "New city", "pickup_city": "Pickup city",
        "order_status": "Final status", "aging_hours": hours_col("Aging (h)"),
        "sla_hours": st.column_config.NumberColumn("SLA (h)"),
        "sla_breached": st.column_config.CheckboxColumn("SLA breached"),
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
