"""Page 4 - Order Analysis: searchable, filterable order list with a per-order log timeline."""
import html

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components import charts
from components.data_tables import csv_button, dt_col, hours_col
from components.header import card, empty_state, page_header
from components.kpi_cards import hero_row, stat_strip
from components.page_data import require
from components.progress import kpi_meter, outcome_sla_panel
from config.database import safe_error
from services.order_service import order_logs
from utils.calculations import ORDER_STATUSES, kpis
from utils.formatting import fmt_dt, fmt_hours, fmt_int, fmt_pct
from utils.theme import status_colors, tokens

data = require("facts")
facts = data["facts"]

page_header("", "Order lookup",
            "Filter by order, customer, rider or city, then select a row to read its logs.")


def _reset():
    for k in list(st.session_state):
        if k.startswith("oa_f_"):
            del st.session_state[k]


pmin, pmax = facts["order_pickup_date"].min().date(), facts["order_pickup_date"].max().date()
dmin, dmax = facts["order_delivery_date"].min().date(), facts["order_delivery_date"].max().date()
with st.container(key="card_filters"):
    r1 = st.columns([1, 1.4, 1.4, 1.2], gap="small")
    oid = r1[0].text_input("Order ID", key="oa_f_oid", placeholder="e.g. 4000123")
    cust_opts = (facts[["customer_id", "customer_name"]].drop_duplicates().sort_values("customer_id")
                 .apply(lambda r: f"{r.customer_id} · {r.customer_name}", axis=1).tolist())
    custs = r1[1].multiselect("Customer", cust_opts, key="oa_f_cust", placeholder="All customers")
    rider_opts = (facts[["delivery_man_id", "delivery_man_name"]].drop_duplicates().sort_values("delivery_man_id")
                  .apply(lambda r: f"{r.delivery_man_id} · {r.delivery_man_name}", axis=1).tolist())
    rids = r1[2].multiselect("Delivery man", rider_opts, key="oa_f_rider", placeholder="All delivery men")
    stats = r1[3].multiselect("Order status", ORDER_STATUSES, key="oa_f_status", placeholder="All statuses")
    r2 = st.columns([1.2, 1.2, 1.3, 1.3, 0.5], gap="small", vertical_alignment="bottom")
    cities = sorted(set(facts["pickup_city"]) | set(facts["delivery_city"]))
    pcs = r2[0].multiselect("Pickup city", cities, key="oa_f_pc", placeholder="All")
    dcs = r2[1].multiselect("Delivery city", cities, key="oa_f_dc", placeholder="All")
    prange = r2[2].date_input("Pickup date", (pmin, pmax), min_value=pmin, max_value=pmax, key="oa_f_pd",
                              format="DD/MM/YYYY")
    drange = r2[3].date_input("Delivery date", (dmin, dmax), min_value=dmin, max_value=dmax, key="oa_f_dd",
                              format="DD/MM/YYYY")
    r2[4].button("Reset", key="oa_reset", on_click=_reset, width="stretch")

f = facts
if oid.strip():
    digits = "".join(ch for ch in oid if ch.isdigit())
    f = f[f["order_id"].astype(str).str.contains(digits, regex=False)] if digits else f.iloc[0:0]
if custs:
    f = f[f["customer_id"].isin([int(c.split(" · ")[0]) for c in custs])]
if rids:
    f = f[f["delivery_man_id"].isin([int(r.split(" · ")[0]) for r in rids])]
if stats:
    f = f[f["order_status"].isin(stats)]
if pcs:
    f = f[f["pickup_city"].isin(pcs)]
if dcs:
    f = f[f["delivery_city"].isin(dcs)]
for col, rng in (("order_pickup_date", prange), ("order_delivery_date", drange)):
    if len(rng) == 2:
        f = f[(f[col].dt.normalize() >= pd.Timestamp(rng[0])) & (f[col].dt.normalize() <= pd.Timestamp(rng[1]))]

st.write("")
if f.empty:
    empty_state("No orders match these filters.")
    st.stop()
k = kpis(f)
n = k["total_orders"]
t = tokens()
hero_row([
    dict(label="Delivered", frac=k["success_rate"], color=t["delivered"], key="oa_h1", tag="Success",
         meter=kpi_meter(k["delivered"], n, "var(--cb-delivered)", "oa_succ", "Delivered of matching orders", 300),
         detail=f"{fmt_int(k['delivered'])} of {fmt_int(n)} matching orders",
         help_text="Delivered ÷ orders that match the search."),
    dict(label="Returned", frac=k["return_rate"], color=t["returned"], key="oa_h2", tag="Return",
         meter=kpi_meter(k["returned"], n, "var(--cb-returned)", "oa_ret", "Returned of matching orders", 370),
         detail=f"{fmt_int(k['returned'])} returned, {fmt_int(k['lost'])} lost",
         help_text="Returned ÷ orders that match the search."),
    dict(label="Late (SLA breach)", frac=k["sla_breach_rate"], color=t["breach"], key="oa_h3", tag="SLA",
         meter=kpi_meter(k["sla_breaches"], n, "var(--cb-breach)", "oa_sla", "Matching orders that breached their SLA", 440),
         detail=f"{fmt_int(k['sla_breaches'])} orders over their SLA",
         help_text="Aging above the SLA (24 h same city, 48 h outside city) ÷ matching orders."),
])
stat_strip([
    dict(label="Matching", value=fmt_int(n), help=f"of {len(facts):,} orders"),
    dict(label="Delivered", value=fmt_int(k["delivered"]), color=t["delivered"], help="order_status = Delivery"),
    dict(label="Returned", value=fmt_int(k["returned"]), color=t["returned"], help="order_status = Return"),
    dict(label="Lost", value=fmt_int(k["lost"]), color=t["lost"], help="order_status = Lost"),
    dict(label="City changed", value=fmt_int(int(f["has_city_change"].sum())), help="Orders with a City Change log"),
    dict(label="Avg aging", value=fmt_hours(k["avg_aging_hours"]), help="Pickup → final outcome, average"),
], key="oa")
st.write("")
with card("oa_mix", "Outcomes and late orders for the matches",
          "Split by route type"):
    outcome_sla_panel(f, "oa")
st.write("")

table = f.sort_values("order_delivery_date", ascending=False).assign(
    sla_status=lambda d: d["sla_breached"].map({True: "Late", False: "On time"}))[
    ["order_id", "order_status", "customer_name", "delivery_man_name", "pickup_city", "delivery_city",
     "order_pickup_date", "order_delivery_date", "aging_hours", "sla_hours", "sla_status", "has_city_change"]]
with card("orders", "Matching orders", "Select a row to see its logs"):
    event = st.dataframe(table, key="oa_table", hide_index=True, width="stretch", height=420,
                         on_select="rerun", selection_mode="single-row", column_config={
                             "order_id": st.column_config.NumberColumn("Order ID", format="%d"),
                             "order_status": "Final status", "customer_name": "Customer",
                             "delivery_man_name": "Delivery man", "pickup_city": "Pickup city",
                             "delivery_city": "Delivery city", "order_pickup_date": dt_col("Pickup time"),
                             "order_delivery_date": dt_col("Delivery time"), "aging_hours": hours_col("Aging hours"),
                             "sla_hours": st.column_config.NumberColumn("SLA (h)"), "sla_status": "SLA",
                             "has_city_change": st.column_config.CheckboxColumn("City changed")})
    c1, c2 = st.columns([3, 1], vertical_alignment="center")
    c1.caption(f"{len(table):,} orders")
    with c2:
        csv_button(table, "filtered_orders", key="oa_csv")

rows = event.selection.rows if event and event.selection else []
ids = table["order_id"].tolist()
default_id = ids[rows[0]] if rows else ids[0]
st.write("")
sel = st.selectbox("Order detail", ids, index=ids.index(default_id), key=f"oa_detail_{default_id}",
                   format_func=lambda v: f"Order {v}")
o = facts[facts["order_id"] == sel].iloc[0]
sc = status_colors()
late = "Late" if o.sla_breached else "On time"
cells = [("Status", f'<span class="cb-swatch" style="background:{sc[o.order_status]}"></span>{html.escape(o.order_status)}'),
         ("Customer", f"{html.escape(o.customer_name)} ({o.customer_id})"),
         ("Rider", f"{html.escape(o.delivery_man_name)} ({o.delivery_man_id})"),
         ("Route", f"{html.escape(o.pickup_city)} → {html.escape(o.delivery_city)}, {o.route_type.lower()}"),
         ("Picked up", fmt_dt(o.order_pickup_date)), ("Closed", fmt_dt(o.order_delivery_date)),
         ("Aging", f"<b>{o.aging_hours:.1f} h</b> of {o.sla_hours} h SLA, <b>{late}</b>")]
if o.has_city_change:
    cells.append(("City change", f"{html.escape(str(o.original_delivery_city))} → {html.escape(o.delivery_city)} "
                                 f"({html.escape(str(o.city_change_reason))})"))
st.markdown('<div class="cb-order"><div class="cb-order-id">Order ' + str(o.order_id) + '</div><dl>'
            + "".join(f"<div><dt>{k}</dt><dd>{v}</dd></div>" for k, v in cells) + '</dl></div>',
            unsafe_allow_html=True)
st.write("")
try:
    logs = order_logs(int(sel))
except Exception as exc:
    st.error(f"Could not load logs: {safe_error(exc)}")
    st.stop()

c1, c2 = st.columns([1.1, 1], gap="medium")
with c1:
    with card("timeline", "Log timeline", "Oldest first"):
        t = tokens()
        fig = go.Figure(go.Scatter(
            x=logs["log_creation_time"], y=list(range(len(logs)))[::-1], mode="lines+markers+text",
            text=logs["current_status"], textposition="middle right", textfont=dict(color=t["text"], size=12),
            cliponaxis=False,
            line=dict(color=t["axis"], width=2), marker=dict(size=11, color=t["series"][0],
                                                            line=dict(color=t["surface_solid"], width=2)),
            customdata=logs[["description", "city"]].values,
            hovertemplate="%{x|%d %b %Y %H:%M}<br>%{customdata[0]}<br>City: %{customdata[1]}<extra></extra>"))
        span = logs["log_creation_time"].max() - logs["log_creation_time"].min()
        fig.update_layout(yaxis=dict(visible=False), showlegend=False, margin=dict(l=8, r=16, t=8, b=8),
                          xaxis=dict(range=[logs["log_creation_time"].min() - span * 0.03,
                                            logs["log_creation_time"].max() + span * 0.35]))
        charts.show(fig, f"oa_tl_{sel}", height=max(260, 46 * len(logs)))
with c2:
    with card("logs", "Log rows"):
        st.dataframe(logs[["log_creation_time", "current_status", "description", "city", "hours_since_created"]],
                     hide_index=True, width="stretch", key=f"oa_logs_{sel}", column_config={
                         "log_creation_time": dt_col("Created"), "current_status": "Status",
                         "description": st.column_config.TextColumn("Description", width="large"), "city": "City",
                         "hours_since_created": hours_col("+ hours")})
        csv_button(logs, f"order_{sel}_logs", key="oa_logs_csv")
